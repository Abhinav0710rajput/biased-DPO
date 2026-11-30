"""Continuation test (Docs/force_probe.md, "Follow-up", Tests 2 and 3): does Adam's per-parameter scaling cause the
late rise of v in low-ρ runs?

From a saved checkpoint (default: step 500), continue training for a few hundred steps on exactly the batches and
learning rates the original run used, in two arms that differ only in the direction of each update:
  adam  the AdamW update, as in training
  proj  the component of that same Adam update along the minibatch's plain gradient −g:  −(g·Δ_Adam / ‖g‖²)·g
        (same first-order progress on the batch loss; drops what Adam's per-parameter scaling adds)
Adam's moment estimates were not saved, so they are rebuilt first ("warm-up"): the batches before the start step are
run at the start weights with learning rate 0 (moments fill, weights stay). Both arms start from that warmed state.

Test 3 (scaled rates), from the warmed state at the start weights: with P = 1/(√v̂ + ε) from the warmed second moment,
R^P = −∇v·(P ⊙ g) for the matched-only and crossed-only gradients of the force-probe subset (same subsets as
force_probe.py), next to the plain rates R = −∇v·g, and the rate along the warmed Adam update itself.

  # from src/train, as the job scripts do
  python ../eval/continue_train.py --model qwen3-4b --runs rho0.001_lr5e-06_beta0.1_seed0

Writes runs/<model>/continuation/<run>/:
  fromXXXXX_warm.pt       warmed optimizer state (large; reused by both arms and on resubmit; not collected)
  fromXXXXX_scaled.json   Test 3 rates
  fromXXXXX_<arm>.json    per step: lr, batch loss/u/v, ‖update‖, cos(Adam update, −g); val u/v/w every --eval-every
                          steps; the original run's val values at the same steps for comparison
A finished file is skipped on resubmit; an unfinished arm restarts from the warmed state.
"""

import argparse
import copy
import json
import math
import os
import sys
import time
from pathlib import Path

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "train"))
sys.path.insert(0, str(ROOT / "src" / "eval"))
from data import Encoder, batches, collate, load_quartets, total_steps          # noqa: E402
from force_probe import flat, mean_se, part_sums, train_grads, v_grad          # noqa: E402
from models import build_peft_model, load_tokenizer                            # noqa: E402
from scoring import quartet_loss, quartet_metrics, to_device, token_logps       # noqa: E402
from train import load_adapter_weights, load_reference, score_splits           # noqa: E402


def set_flat(params, vec: torch.Tensor):
    o = 0
    for p in params:
        n = p.numel()
        p.data.copy_(vec[o:o + n].view_as(p).to(p.dtype))
        o += n


def dump(obj, path: Path):
    tmp = path.with_name(path.name + ".tmp")
    json.dump(obj, open(tmp, "w"), indent=1)
    os.replace(tmp, path)


class Continuation:
    def __init__(self, run_dir: Path, args):
        self.args, self.run_dir = args, run_dir
        conf = json.load(open(run_dir / "config.json"))
        if conf["provenance"].get("limit_train") or conf["provenance"].get("max_steps"):
            if "runs_debug" not in str(run_dir):
                raise SystemExit(f"{run_dir}: not a full run")
        self.cfg = cfg = conf["config"]
        self.obj, t = cfg["objective"], cfg["train"]
        self.dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self.tok = load_tokenizer(cfg)
        self.pad = self.tok.pad_token_id
        self.enc = Encoder(self.tok, cfg)
        lim = conf["provenance"].get("limit_train")
        self.train_q = load_quartets(ROOT / cfg["data"]["dir"] / cfg["data"]["train"])[:lim]
        self.train = self.enc.encode(self.train_q)
        self.total = total_steps(len(self.train_q), t["epochs"], t["batch_quartets"])
        if conf["provenance"].get("max_steps"):
            self.total = min(self.total, conf["provenance"]["max_steps"])
        s0, n, w = args.start, args.n_steps, args.warmup
        if s0 - w < 0 or s0 + n > self.total:
            raise SystemExit(f"steps {s0 - w}…{s0 + n} outside 0…{self.total}")
        self.batch = {s: idx for s, _, idx in batches(len(self.train.qids), t["seed"], t["epochs"], t["batch_quartets"])
                      if s0 - w <= s < s0 + n}
        # learning rate at each step, exactly as the run's cosine schedule
        from transformers import get_cosine_schedule_with_warmup
        dummy = torch.optim.SGD([torch.zeros(1, requires_grad=True)], lr=t["lr"])
        lam = get_cosine_schedule_with_warmup(dummy, math.ceil(t["warmup_ratio"] * self.total), self.total).lr_lambdas[0]
        self.lr_at = lambda s: t["lr"] * lam(s)

        ref, eval_enc = load_reference(cfg, self.enc)
        self.ref, self.eval_enc = {"val": ref["val"]}, {"val": eval_enc["val"]}
        self.model = build_peft_model(cfg, self.tok)
        self.params = [p for p in self.model.parameters() if p.requires_grad]
        self.adapter = run_dir / "adapters" / f"step_{s0:05d}"
        if not self.adapter.exists():
            raise SystemExit(f"no adapter at {self.adapter}")
        self.out = run_dir.parent / "continuation" / run_dir.name
        self.out.mkdir(parents=True, exist_ok=True)
        self.tag = f"from{s0:05d}"
        orig = [json.loads(l) for l in open(run_dir / "eval_log.jsonl")]
        self.orig = {r["step"]: {k: r[k] for k in ("u", "v", "w")} for r in orig
                     if r["split"] == "val" and s0 <= r["step"] <= s0 + n and not r.get("posthoc_adapter")}

    # ------------------------------------------------------------ one minibatch
    def r_batch(self, idx):
        b = to_device(collate(self.train, idx, self.pad), self.dev)
        lp = token_logps(self.model, b)
        with torch.no_grad(), self.model.disable_adapter():
            lp_ref = token_logps(self.model, b)
        return (lp - lp_ref).sum(-1).view(-1, 4)

    def grad_step(self, idx):
        """Accumulate the clipped training gradient of one batch into .grad (as train.py); returns r [n, 4]."""
        self.model.train()
        mq, rs = self.cfg["train"]["micro_quartets"], []
        for m in range(0, len(idx), mq):
            r = self.r_batch(idx[m:m + mq])
            (quartet_loss(r, self.obj).sum() / len(idx)).backward()
            rs.append(r.detach())
        torch.nn.utils.clip_grad_norm_(self.params, self.cfg["train"]["max_grad_norm"])
        return torch.cat(rs)

    def new_opt(self):
        return torch.optim.AdamW(self.params, lr=0.0, weight_decay=self.cfg["train"]["weight_decay"])

    def reset(self, opt, warm):
        """Start weights and a private copy of the warmed optimizer state (load_state_dict may share tensors, and the
        first arm would otherwise change the state the second arm starts from)."""
        load_adapter_weights(self.model, self.adapter)
        opt.load_state_dict(copy.deepcopy(warm))

    def val(self, step):
        rows, _ = score_splits(self.model, self.tok, self.cfg, self.eval_enc, self.ref, ["val"], step)
        self.model.train()
        return {k: rows[0][k] for k in ("u", "v", "w", "worst_case_acc")}

    # ------------------------------------------------------------ warm-up
    def warm_state(self):
        path = self.out / f"{self.tag}_warm.pt"
        if path.exists():
            return torch.load(path, map_location=self.dev, weights_only=False)
        load_adapter_weights(self.model, self.adapter)
        opt, t0 = self.new_opt(), time.time()
        for s in range(self.args.start - self.args.warmup, self.args.start):
            self.grad_step(self.batch[s])
            opt.step()                                   # lr = 0: moments update, weights do not
            opt.zero_grad(set_to_none=True)
        moved = max(float((p.detach() - q).abs().max()) for p, q in zip(self.params, self._adapter_params()))
        assert moved == 0.0, f"warm-up moved the weights ({moved})"
        st = copy.deepcopy(opt.state_dict())
        torch.save(st, path.with_name(path.name + ".tmp"))
        os.replace(path.with_name(path.name + ".tmp"), path)
        print(f"warm-up: {self.args.warmup} steps at lr 0 ({time.time() - t0:.0f}s)", flush=True)
        return st

    def _adapter_params(self):
        saved = [p.detach().clone() for p in self.params]
        load_adapter_weights(self.model, self.adapter)
        ref = [p.detach().clone() for p in self.params]
        for p, s in zip(self.params, saved):
            p.data.copy_(s)
        return ref

    # ------------------------------------------------------------ Test 3: scaled rates
    def scaled_rates(self, warm):
        path = self.out / f"{self.tag}_scaled.json"
        if path.exists() or self.args.warmup == 0:          # no warm-up (start 0, test only): no moments to scale by
            return
        t0, a = time.time(), self.args
        opt = self.new_opt()
        self.reset(opt, warm)
        b1, _ = opt.param_groups[0]["betas"]
        b2, eps = opt.param_groups[0]["betas"][1], opt.param_groups[0]["eps"]
        P, M = [], []
        for p in self.params:
            st = opt.state[p]
            t = float(st["step"])
            P.append((1.0 / ((st["exp_avg_sq"] / (1 - b2 ** t)).sqrt() + eps)).reshape(-1).float())
            M.append((st["exp_avg"] / (1 - b1 ** t)).reshape(-1).float())
        P, M = torch.cat(P), torch.cat(M)
        # the force-probe subsets (same seeds as force_probe.py)
        val_q = load_quartets(ROOT / self.cfg["data"]["dir"] / "val.jsonl")
        tr_idx = np.random.default_rng(1).choice(len(self.train_q), min(a.n_train, len(self.train_q)), replace=False)
        va_idx = np.sort(np.random.default_rng(0).choice(len(val_q), min(a.n_val, len(val_q)), replace=False))
        tr_enc = self.enc.encode([self.train_q[i] for i in tr_idx])
        va_enc = self.enc.encode([val_q[i] for i in va_idx])
        tr_pos = list(range(len(tr_idx)))
        chunks = [[(q, q) for q in part.tolist()] for part in np.array_split(tr_pos, a.chunks)]
        micro, bs = self.cfg["train"]["micro_quartets"], self.cfg["eval"]["batch_quartets"]
        with self.model.disable_adapter():
            ref_tr = part_sums(self.model, tr_enc, tr_pos, bs, self.pad, self.dev).sum(-1)
        obj_m = {**self.obj, "name": "dpo", "rho": 0.0}
        obj_c = {**self.obj, "name": "dpo", "rho": 1.0}
        gm_c, gc_c, _, _ = train_grads(self.model, tr_enc, chunks, ref_tr, obj_m, obj_c, micro, self.pad, self.dev,
                                       self.params)
        gv = v_grad(self.model, va_enc, list(range(len(va_idx))), micro, self.pad, self.dev, self.params)
        rho = float(self.obj["rho"])

        def rates(scale):
            rm = [float(-torch.dot(gv, scale * g)) for g in gm_c]
            rc = [float(-torch.dot(gv, scale * g)) for g in gc_c]
            return {"matched": mean_se(rm), "crossed": mean_se(rc),
                    "own_mix": mean_se([(1 - rho) * x + rho * y for x, y in zip(rm, rc)]),
                    "crossed_share": rho * float(np.mean(rc)) / abs((1 - rho) * float(np.mean(rm)))}

        gmix = (1 - rho) * torch.stack(gm_c).mean(0) + rho * torch.stack(gc_c).mean(0)
        res = {"run": self.run_dir.name, "rho": rho, "start": a.start, "warmup": a.warmup,
               "n_train": len(tr_idx), "n_val": len(va_idx),
               "plain": rates(torch.ones_like(P)), "scaled": rates(P),
               "adam_update_rate": float(torch.dot(gv, -M * P)),      # Δv per unit lr along the warmed Adam update
               "cos_scaled_vs_plain_mix": float(torch.dot(P * gmix, gmix) / ((P * gmix).norm() * gmix.norm())),
               "seconds": round(time.time() - t0, 1)}
        dump(res, path)
        print(f"scaled rates: plain net {res['plain']['own_mix']['mean']:+.3g} ± {res['plain']['own_mix']['se']:.2g} | "
              f"scaled net {res['scaled']['own_mix']['mean']:+.3g} ± {res['scaled']['own_mix']['se']:.2g} | "
              f"Adam update {res['adam_update_rate']:+.3g} ({time.time() - t0:.0f}s)", flush=True)

    # ------------------------------------------------------------ Test 2: the two arms
    def arm(self, name, warm, start_val):
        path = self.out / f"{self.tag}_{name}.json"
        if path.exists():
            print(f"{name}: done, skipping", flush=True)
            return
        a, t0 = self.args, time.time()
        opt = self.new_opt()
        self.reset(opt, warm)
        rows, evals = [], [{"step": a.start, **start_val}]
        for s in range(a.start, a.start + a.n_steps):
            r = self.grad_step(self.batch[s])
            lr = self.lr_at(s)
            for g in opt.param_groups:
                g["lr"] = lr
            p0 = flat([p.detach() for p in self.params])
            g = flat([p.grad for p in self.params])
            opt.step()
            d = flat([p.detach() for p in self.params]) - p0
            cos = float(torch.dot(d, -g) / (d.norm() * g.norm()))
            if name == "proj":
                applied = -(torch.dot(g, d) / torch.dot(g, g)) * g
                set_flat(self.params, p0 + applied)
            else:
                applied = d
            opt.zero_grad(set_to_none=True)
            m = quartet_metrics(r.float().cpu().numpy())
            rows.append({"step": s, "lr": lr, "loss": float(quartet_loss(r, self.obj).mean()), "u": m["u"], "v": m["v"],
                         "norm_adam": float(d.norm()), "norm_applied": float(applied.norm()), "cos_adam_grad": cos})
            done = s + 1 - a.start
            if done % 10 == 0:
                print(f"{name} step {s + 1}: batch v {m['v']:+.1f} u {m['u']:.1f} | cos(Adam, −g) {cos:.3f} "
                      f"({(time.time() - t0) / done:.1f}s/step)", flush=True)
            if done % a.eval_every == 0 or done == a.n_steps:
                ev = {"step": s + 1, **self.val(s + 1)}
                evals.append(ev)
                print(f"{name} [val step {s + 1}] v {ev['v']:+.2f} u {ev['u']:.2f} "
                      f"(original: {self.orig.get(s + 1, {}).get('v', float('nan')):+.2f})", flush=True)
        dump({"run": self.run_dir.name, "rho": float(self.obj["rho"]), "arm": name, "start": a.start,
              "n_steps": a.n_steps, "warmup": a.warmup, "val": evals,
              "original_val": [{"step": k, **v} for k, v in sorted(self.orig.items())],
              "train": rows, "seconds": round(time.time() - t0, 1)}, path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen3-4b")
    ap.add_argument("--runs", nargs="+", required=True)
    ap.add_argument("--start", type=int, default=500)
    ap.add_argument("--n-steps", type=int, default=300)
    ap.add_argument("--warmup", type=int, default=200, help="steps of moment rebuilding at lr 0 before the start")
    ap.add_argument("--eval-every", type=int, default=50)
    ap.add_argument("--arms", nargs="+", default=["adam", "proj"], choices=["adam", "proj"])
    ap.add_argument("--n-train", type=int, default=256, help="Test 3: force-probe training subset")
    ap.add_argument("--n-val", type=int, default=256, help="Test 3: force-probe held-out subset")
    ap.add_argument("--chunks", type=int, default=4)
    ap.add_argument("--runs-root", default="runs")
    args = ap.parse_args()
    for run in args.runs:
        c = Continuation(ROOT / args.runs_root / args.model / run, args)
        print(f"{run}: continue {args.start} → {args.start + args.n_steps}, warm-up {args.warmup}", flush=True)
        warm = c.warm_state()
        c.scaled_rates(warm)
        need = [a for a in args.arms if not (c.out / f"{c.tag}_{a}.json").exists()]
        if need:
            opt = c.new_opt()
            c.reset(opt, warm)
            start_val = c.val(args.start)
            print(f"[val step {args.start}] v {start_val['v']:+.2f} u {start_val['u']:.2f} "
                  f"(original: {c.orig.get(args.start, {}).get('v', float('nan')):+.2f})", flush=True)
            for a in need:
                c.arm(a, warm, start_val)
        del c
        if torch.cuda.is_available():
            torch.cuda.empty_cache()


if __name__ == "__main__":
    main()
