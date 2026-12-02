"""Force probe (Docs/v_hyperbola_notes.md §4): from a saved checkpoint, take a tiny matched-only and a tiny crossed-only update
of the same training quartets, and measure the signed change of v (and u, w) on a fixed held-out set. Every update is
discarded, so all of them start from exactly the same model.

  # from src/train, as the job scripts do; one GPU per group of runs
  python ../eval/force_probe.py --model qwen3-4b --runs rho0_lr5e-06_beta0.1_seed0 rho0.003_lr5e-06_beta0.1_seed0

Per (run, step) writes runs/<model>/force_probe[_<tag>]/<run>/step_XXXXX.json (written last; existing files are skipped, so a
re-submitted job resumes). Contents:
  base               u, v, w on the held-out subset at the checkpoint (total and per position part)
  updates[d]         change of u, v, w (total and per part) after θ + ε·d, for each direction d:
                       matched_grad / crossed_grad / mixed_grad   −g/‖g‖
                       matched_sign / crossed_sign / mixed_sign   −sign(g)/‖sign(g)‖  (rough stand-in for Adam)
                     (mixed = (1−ρ)·g_m + ρ·g_c at the run's own ρ; only for 0 < ρ < 1)
  first_order[d]     ε · (∇v · d): the same change to first order, from the exact held-out gradient of v
  rates              R = −∇v·g (change of v per unit learning rate along the plain gradient) for matched, crossed and
                     the run's own mix (1−ρ)·R_m + ρ·R_c, each as mean ± SE over 4 chunks of training quartets
  grad               ‖g_m‖, ‖g_c‖, cos(g_m, g_c); loss of each pairing on the training subset
  linearity          (first checkpoint of the job only) matched_grad Δv at ε and 3ε
Parts follow src/analysis/position.py: prefix (before the answer), answer (first to last answer token), after (text
after the answer, mostly the period), eot (the end-of-turn token, always the last token).
"""

import argparse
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
from config import load_config                                  # noqa: E402
from data import Encoder, collate, load_quartets                # noqa: E402
from models import build_peft_model, load_tokenizer             # noqa: E402
from scoring import quartet_loss, to_device, token_logps        # noqa: E402
from train import load_adapter_weights                          # noqa: E402

DEFAULT_STEPS = [0, 50, 100, 150, 200, 300, 500, 1000, 2025]
PARTS = ("prefix", "answer", "after", "eot")


# ----------------------------------------------------------------------------- per-token position parts
def part_masks(b: dict) -> torch.Tensor:
    """[S, K, 4] masks (prefix, answer, after, eot) over the last K positions. Responses end at the last position
    (left padding) and every response ends with exactly one end-of-turn token (prompt.include_eot)."""
    resp, span = b["resp_mask"], b["span_mask"]
    S, K = resp.shape
    idx = torch.arange(K, device=resp.device).expand(S, K)
    has = span.any(-1)
    first = torch.where(span, idx, torch.full_like(idx, K)).min(-1).values
    last = torch.where(span, idx, torch.full_like(idx, -1)).max(-1).values
    first = torch.where(has, first, torch.full_like(first, K - 1))     # no answer span: all text is "prefix"
    last = torch.where(has, last, torch.full_like(last, K - 2))
    eot = resp & (idx == K - 1)
    prefix = resp & (idx < first[:, None]) & ~eot
    answer = resp & (idx >= first[:, None]) & (idx <= last[:, None]) & ~eot
    after = resp & (idx > last[:, None]) & ~eot
    return torch.stack([prefix, answer, after, eot], -1)


@torch.no_grad()
def part_sums(model, enc, qidx: list[int], bs: int, pad: int, dev) -> np.ndarray:
    """Summed log π per response and position part: [N quartets, 4 responses (CW, CN, IW, IN), 4 parts]."""
    was = model.training
    model.eval()
    out = []
    for i in range(0, len(qidx), bs):
        b = to_device(collate(enc, qidx[i:i + bs], pad), dev)
        lp = token_logps(model, b).float()
        out.append((lp.unsqueeze(-1) * part_masks(b)).sum(1).view(-1, 4, len(PARTS)).double().cpu())
    model.train(was)
    return torch.cat(out).numpy()


def uvw(r: np.ndarray) -> dict:
    """r [N, 4, parts] (change from the untrained model) → mean u, v, w, total and per part."""
    CW, CN, IW, IN = r[:, 0], r[:, 1], r[:, 2], r[:, 3]
    res = {}
    for name, x in (("u", 0.5 * (CW + CN) - 0.5 * (IW + IN)), ("v", 0.5 * (CW + IW) - 0.5 * (CN + IN)),
                    ("w", 0.5 * (CW - IW) - 0.5 * (CN - IN))):
        res[name] = float(x.sum(-1).mean())
        for j, p in enumerate(PARTS):
            res[f"{name}_{p}"] = float(x[:, j].mean())
    return res


# ----------------------------------------------------------------------------- flat LoRA parameter vectors
def flat(ts) -> torch.Tensor:
    return torch.cat([t.reshape(-1).float() for t in ts])


def add_to_params(params, vec: torch.Tensor, scale: float):
    o = 0
    for p in params:
        n = p.numel()
        p.data.add_(vec[o:o + n].view_as(p).to(p.dtype), alpha=scale)
        o += n


# ----------------------------------------------------------------------------- gradients
def train_grads(model, enc, chunks, ref_tot, obj_m, obj_c, micro, pad, dev, params):
    """Per chunk: mean gradient of the matched-only and of the crossed-only loss (same quartets, one forward)."""
    model.train()
    gm, gc, lm_tot, lc_tot, n_tot = [], [], 0.0, 0.0, 0
    for chunk in chunks:
        a = torch.zeros(sum(p.numel() for p in params), device=dev)
        c = torch.zeros_like(a)
        for i in range(0, len(chunk), micro):
            pos = chunk[i:i + micro]                                   # positions in the training subset
            b = to_device(collate(enc, [q for q, _ in pos], pad), dev)
            r = token_logps(model, b).sum(-1).view(-1, 4) - torch.tensor(
                np.stack([ref_tot[k] for _, k in pos]), device=dev, dtype=torch.float32)
            lm = quartet_loss(r, obj_m).sum() / len(chunk)
            lc = quartet_loss(r, obj_c).sum() / len(chunk)
            a += flat(torch.autograd.grad(lm, params, retain_graph=True))
            c += flat(torch.autograd.grad(lc, params))
            lm_tot += float(lm.detach()) * len(chunk)
            lc_tot += float(lc.detach()) * len(chunk)
            n_tot += len(pos)
        gm.append(a)
        gc.append(c)
    return gm, gc, lm_tot / n_tot, lc_tot / n_tot


def v_grad(model, enc, qidx, micro, pad, dev, params) -> torch.Tensor:
    """Exact gradient of the held-out mean v (log π_ref is a constant, so it drops out)."""
    model.train()
    g = torch.zeros(sum(p.numel() for p in params), device=dev)
    for i in range(0, len(qidx), micro):
        b = to_device(collate(enc, qidx[i:i + micro], pad), dev)
        s = token_logps(model, b).sum(-1).view(-1, 4)
        v = (0.5 * (s[:, 0] + s[:, 2]) - 0.5 * (s[:, 1] + s[:, 3])).sum() / len(qidx)
        g += flat(torch.autograd.grad(v, params))
    return g


def mean_se(x) -> dict:
    x = np.asarray(x, dtype=float)
    return {"mean": float(x.mean()), "se": float(x.std(ddof=1) / math.sqrt(len(x))) if len(x) > 1 else None,
            "chunks": [float(y) for y in x]}


# ----------------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen3-4b")
    ap.add_argument("--runs", nargs="+", required=True, help="run names, e.g. rho0_lr5e-06_beta0.1_seed0")
    ap.add_argument("--steps", nargs="+", type=int, default=DEFAULT_STEPS)
    ap.add_argument("--n-train", type=int, default=256, help="fixed training-quartet subset (split into 4 chunks)")
    ap.add_argument("--n-val", type=int, default=256, help="fixed held-out (validation) subset")
    ap.add_argument("--chunks", type=int, default=4)
    ap.add_argument("--eps", type=float, default=0.03, help="length of every probe update in LoRA parameter space")
    ap.add_argument("--runs-root", default=None, help="default: the config's output root (runs)")
    ap.add_argument("--tag", default=None, help="write to force_probe_<tag>/ instead of force_probe/ (e.g. n1024)")
    args = ap.parse_args()

    cfg = load_config(args.model)
    assert cfg["prompt"]["include_eot"], "part split assumes one end-of-turn token per response"
    runs_root = ROOT / (args.runs_root or cfg["output"]["root"]) / args.model
    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    tok = load_tokenizer(cfg)
    enc_ = Encoder(tok, cfg)
    pad = tok.pad_token_id
    train_q = load_quartets(ROOT / cfg["data"]["dir"] / cfg["data"]["train"])
    val_q = load_quartets(ROOT / cfg["data"]["dir"] / "val.jsonl")
    tr_idx = np.random.default_rng(1).choice(len(train_q), min(args.n_train, len(train_q)), replace=False)
    va_idx = np.sort(np.random.default_rng(0).choice(len(val_q), min(args.n_val, len(val_q)), replace=False))
    train_enc = enc_.encode([train_q[i] for i in tr_idx])          # subset re-indexed 0 … n−1
    val_enc = enc_.encode([val_q[i] for i in va_idx])
    tr_pos = list(range(len(tr_idx)))
    chunks = [[(q, q) for q in part.tolist()] for part in np.array_split(tr_pos, args.chunks)]
    va_list = list(range(len(va_idx)))
    micro, bs = cfg["train"]["micro_quartets"], cfg["eval"]["batch_quartets"]

    model = build_peft_model(cfg, tok)
    params = [p for p in model.parameters() if p.requires_grad]
    n_par = sum(p.numel() for p in params)
    print(f"{n_par:,} trainable LoRA parameters; train subset {len(tr_idx)} in {args.chunks} chunks, "
          f"held-out {len(va_idx)}; eps {args.eps}", flush=True)

    # reference (adapter off), computed once: held-out per part, training subset per response
    t0 = time.time()
    with model.disable_adapter():
        ref_val = part_sums(model, val_enc, va_list, bs, pad, dev)
        ref_tr = part_sums(model, train_enc, tr_pos, bs, pad, dev).sum(-1)       # [n, 4]
    print(f"reference done ({time.time() - t0:.0f}s)", flush=True)
    obj = cfg["objective"]
    obj_m = {**obj, "name": "dpo", "rho": 0.0}
    obj_c = {**obj, "name": "dpo", "rho": 1.0}
    first_ckpt = True

    for run in args.runs:
        rdir = runs_root / run
        rc = json.load(open(rdir / "config.json"))["config"]
        for k, a, b in (("lora", rc["lora"], cfg["lora"]), ("beta", rc["objective"]["beta"], obj["beta"])):
            if a != b:
                raise SystemExit(f"{run}: {k} differs from the {args.model} config: {a} vs {b}")
        rho = float(rc["objective"]["rho"])
        out_dir = runs_root / (f"force_probe_{args.tag}" if args.tag else "force_probe") / run
        out_dir.mkdir(parents=True, exist_ok=True)
        for step in args.steps:
            out = out_dir / f"step_{step:05d}.json"
            if out.exists():
                print(f"{run} step {step}: done, skipping", flush=True)
                continue
            adapter = rdir / "adapters" / f"step_{step:05d}"
            if not adapter.exists():
                print(f"{run} step {step}: no adapter at {adapter}, skipping", flush=True)
                continue
            t0 = time.time()
            load_adapter_weights(model, adapter)
            saved = [p.detach().clone() for p in params]

            base = uvw(part_sums(model, val_enc, va_list, bs, pad, dev) - ref_val)
            gm_c, gc_c, loss_m, loss_c = train_grads(model, train_enc, chunks, ref_tr, obj_m, obj_c, micro, pad, dev,
                                                     params)
            gm, gc = torch.stack(gm_c).mean(0), torch.stack(gc_c).mean(0)
            gv = v_grad(model, val_enc, va_list, micro, pad, dev, params)

            gs = {"matched": gm, "crossed": gc}
            if 0 < rho < 1:
                gs["mixed"] = (1 - rho) * gm + rho * gc
            dirs = {}
            for name, g in gs.items():
                dirs[f"{name}_grad"] = -g / g.norm()
                sg = torch.sign(g)
                dirs[f"{name}_sign"] = -sg / sg.norm()

            updates, first_order = {}, {}
            for name, d in dirs.items():
                add_to_params(params, d, args.eps)
                after = uvw(part_sums(model, val_enc, va_list, bs, pad, dev) - ref_val)
                for p, s in zip(params, saved):
                    p.data.copy_(s)
                updates[name] = {k: after[k] - base[k] for k in base}
                first_order[name] = float(args.eps * torch.dot(gv, d))
            lin = None
            if first_ckpt:
                d = dirs["matched_grad"]
                add_to_params(params, d, 3 * args.eps)
                after = uvw(part_sums(model, val_enc, va_list, bs, pad, dev) - ref_val)
                for p, s in zip(params, saved):
                    p.data.copy_(s)
                lin = {"eps": args.eps, "dv_eps": updates["matched_grad"]["v"], "dv_3eps": after["v"] - base["v"]}
                first_ckpt = False

            r_m = [float(-torch.dot(gv, g)) for g in gm_c]
            r_c = [float(-torch.dot(gv, g)) for g in gc_c]
            rates = {"matched": mean_se(r_m), "crossed": mean_se(r_c),
                     "own_mix": mean_se([(1 - rho) * a + rho * b for a, b in zip(r_m, r_c)]),
                     "own_mix_terms": {"matched_term": (1 - rho) * float(np.mean(r_m)),
                                       "crossed_term": rho * float(np.mean(r_c))}}
            res = {"run": run, "rho": rho, "step": step, "eps": args.eps, "n_train": len(tr_idx), "n_val": len(va_idx),
                   "n_params": n_par, "base": base, "updates": updates, "first_order": first_order, "rates": rates,
                   "grad": {"norm_matched": float(gm.norm()), "norm_crossed": float(gc.norm()),
                            "cos_matched_crossed": float(torch.dot(gm, gc) / (gm.norm() * gc.norm())),
                            "loss_matched": loss_m, "loss_crossed": loss_c},
                   "linearity": lin, "seconds": round(time.time() - t0, 1)}
            json.dump(res, open(out.with_suffix(".tmp"), "w"), indent=1)
            os.replace(out.with_suffix(".tmp"), out)
            u_ = updates
            print(f"{run} step {step}: v {base['v']:+.2f} | Δv matched {u_['matched_grad']['v']:+.3f} "
                  f"crossed {u_['crossed_grad']['v']:+.3f} (sign: {u_['matched_sign']['v']:+.3f} / "
                  f"{u_['crossed_sign']['v']:+.3f}) | R_m {rates['matched']['mean']:+.3g} R_c "
                  f"{rates['crossed']['mean']:+.3g} | {time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
