"""Copy the small, shareable results out of runs/ into results/ (tracked in git), so every teammate's
runs end up in one place. Large files (LoRA adapters, resume state) stay in runs/.

  python src/train/collect.py                      # all models, all runs (re-run any time; overwrites)
  python src/train/collect.py --model qwen3-1.7b   # one model
  python src/train/collect.py --model qwen3-1.7b --run rho0_lr5e-06_beta0.1_seed0   # one run (+ that model's setup)
  bash scripts/hpc/collect_results.sh              # same, on the cluster (inside the container)

train.py calls collect_one() for its own run when it finishes (and when re-submitted after finishing), so results/
is filled without a separate step; commit and push stay manual. Files are written atomically (temporary file, then
rename), so two runs of a pair job finishing at the same time cannot leave a half-written file.

results/<model>/
  setup/                 one copy per model (the untrained model is the same for everyone). Written by whoever
                         collects first; later collects never overwrite it (use --overwrite-setup to replace it):
      openbook.json, openbook_generations.jsonl   open/closed-book check (M5)
      base_uvw.json, reference_meta.json          untrained model's u/v/w + cache provenance
      reference_tokens.npz                        untrained per-token log π_ref (val, test, SciQ) for heatmaps
      lengths.json, sanity.json, smoke_report.json (when present)
  runs/<run_name>/       one folder per (objective, ρ, LR, β, seed); run names are unique, so teammates never collide
      config.json, summary.json, eval_log.jsonl, train_log.jsonl, batch_hashes.jsonl
                         (seeds are split between teammates, so run names, and folders, never collide)
      quartet_scores.npz   r per quartet and response at every evaluation step: arrays <split>_full, <split>_span
                           [n_steps, N, 4] (order CW, CN, IW, IN), <split>_steps, <split>_qids, <split>_n_tokens
      token_r.npz          per-token r (= log π − log π_ref) at the best-val-u and final steps (Fig 5 heatmap)
"""

import argparse
import json
import os
import re
import shutil
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
SETUP_FILES = {"m5/openbook.json": "openbook.json", "m5/openbook_generations.jsonl": "openbook_generations.jsonl",
               "m5/lengths.json": "lengths.json", "m5/sanity.json": "sanity.json",
               "reference/base_uvw.json": "base_uvw.json", "reference/meta.json": "reference_meta.json"}
RUN_FILES = ["config.json", "summary.json", "eval_log.jsonl", "train_log.jsonl", "batch_hashes.jsonl"]
STEP_RE = re.compile(r"step_(\d{5})(_posthoc)?\.npz$")


def _tmp(dst: Path, suffix: str = "") -> Path:
    return dst.with_name(f".{dst.name}.{os.getpid()}.tmp{suffix}")


def copy(src: Path, dst: Path, keep_existing: bool = False) -> bool:
    if not src.exists():
        return False
    if keep_existing and dst.exists():
        if dst.read_bytes() != src.read_bytes():
            print(f"  kept the existing {dst.relative_to(ROOT)} (yours differs; --overwrite-setup to replace)")
        return False
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = _tmp(dst)
    shutil.copy2(src, tmp)
    os.replace(tmp, dst)
    return True


def save_npz(dst: Path, **arrays) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = _tmp(dst, ".npz")                  # savez appends .npz to names without it
    np.savez_compressed(tmp, **arrays)
    os.replace(tmp, dst)


def load_ref(ref_dir: Path) -> dict:
    return {p.stem: dict(np.load(p)) for p in ref_dir.glob("*.npz")}


def run_arrays(run: Path, ref: dict) -> tuple[dict, dict]:
    """quartet_scores (all evaluation steps) and token_r (best + final steps) from the per-token eval files."""
    per_split: dict[str, dict[int, np.ndarray]] = {}
    for f in sorted((run / "eval").glob("step_*.npz")):
        m = STEP_RE.search(f.name)
        if not m:
            continue
        step = int(m.group(1))
        z = np.load(f)
        for split in z.files:
            per_split.setdefault(split, {})[step] = z[split]
    scores, tokens = {}, {}
    summary = json.load(open(run / "summary.json")) if (run / "summary.json").exists() else {}
    keep_tokens = {summary.get("best_val_u_step"), summary.get("total_steps")} - {None}
    for split, by_step in per_split.items():
        if split not in ref:
            continue
        rf = ref[split]
        off, span = rf["offsets"], rf["span"].astype(np.float64)
        steps = sorted(by_step)
        full, sp = [], []
        for s in steps:
            r_tok = by_step[s].astype(np.float64) - rf["logp"]
            full.append(np.add.reduceat(r_tok, off[:-1]).reshape(-1, 4))
            sp.append(np.add.reduceat(r_tok * span, off[:-1]).reshape(-1, 4))
            if s in keep_tokens:
                tokens[f"{split}_step{s}"] = r_tok.astype(np.float32)
        scores[f"{split}_full"] = np.stack(full).astype(np.float32)
        scores[f"{split}_span"] = np.stack(sp).astype(np.float32)
        scores[f"{split}_steps"] = np.array(steps)
        scores[f"{split}_qids"] = rf["qids"]
        scores[f"{split}_n_tokens"] = np.diff(off).reshape(-1, 4)
        if tokens:
            tokens[f"{split}_offsets"] = off
            tokens[f"{split}_span"] = rf["span"]
    return scores, tokens


def collect_setup(model_dir: Path, out_model: Path, overwrite: bool) -> tuple[int, dict]:
    """Untrained-model files (one copy per model) and the reference cache; returns (files written, reference)."""
    setup, keep = out_model / "setup", not overwrite
    n = sum(copy(model_dir / src, setup / dst, keep) for src, dst in SETUP_FILES.items())
    n += copy(ROOT / "runs_smoke" / model_dir.name / "smoke_report.json", setup / "smoke_report.json", keep)
    ref_dir = model_dir / "reference"
    ref = load_ref(ref_dir) if ref_dir.exists() else {}
    if ref and (overwrite or not (setup / "reference_tokens.npz").exists()):
        save_npz(setup / "reference_tokens.npz", **{f"{s}_{k}": v for s, d in ref.items() for k, v in d.items()})
        n += 1
    return n, ref


def collect_run(run: Path, out_model: Path, ref: dict) -> str:
    dst = out_model / "runs" / run.name
    for f in RUN_FILES:
        copy(run / f, dst / f)
    if ref:
        scores, tokens = run_arrays(run, ref)
        if scores:
            save_npz(dst / "quartet_scores.npz", **scores)
        if tokens:
            save_npz(dst / "token_r.npz", **tokens)
    return "finished" if (run / "summary.json").exists() else "in progress"


def collect_one(model: str, run_name: str, runs: str = "runs", out: str = "results") -> None:
    """One run plus its model's setup files. Called by train.py at the end of a run."""
    model_dir, out_model = ROOT / runs / model, ROOT / out / model
    run = model_dir / run_name
    if not (run / "config.json").exists():
        raise FileNotFoundError(f"no run at {run}")
    n_setup, ref = collect_setup(model_dir, out_model, overwrite=False)
    state = collect_run(run, out_model, ref)
    print(f"collected {model}/{run_name} ({state}; {n_setup} setup files) -> {out_model}. "
          f"Next: git add results && git commit && git push")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", default="runs")
    ap.add_argument("--out", default="results")
    ap.add_argument("--model", nargs="*", default=None, help="only these models (default: all)")
    ap.add_argument("--run", nargs="*", default=None, help="only these run folders (default: all runs, plus gen and "
                    "force-probe files)")
    ap.add_argument("--overwrite-setup", action="store_true", help="replace results/<model>/setup/ with yours")
    args = ap.parse_args()
    runs_root, out_root = ROOT / args.runs, ROOT / args.out
    if not runs_root.exists():
        raise SystemExit(f"nothing to collect: {runs_root} does not exist")
    for model_dir in sorted(p for p in runs_root.iterdir() if p.is_dir()):
        model = model_dir.name
        if args.model and model not in args.model:
            continue
        out_model = out_root / model
        n_setup, ref = collect_setup(model_dir, out_model, args.overwrite_setup)
        n_runs = 0
        for run in sorted(p for p in model_dir.iterdir() if p.is_dir() and (p / "config.json").exists()):
            if args.run and run.name not in args.run:
                continue
            print(f"  {model}/{run.name}: {collect_run(run, out_model, ref)}")
            n_runs += 1
        print(f"{model}: {n_setup} setup files written, {n_runs} runs -> {out_model.relative_to(ROOT)}")
        if args.run:
            continue
        # generation evaluation (src/eval/generate.py): summaries, per-generation labels and free generations.
        # The full forced-prefix completions (<tone>.jsonl.gz) are large and stay in runs/.
        # gen_<tag>/ = side experiments (generate.py --tag), collected the same way
        n_gen = 0
        for f in sorted(model_dir.glob("gen*/*/*")):
            if f.name.endswith(("_summary.json", "_labels.npz")) or f.name == "free.jsonl.gz":
                n_gen += copy(f, out_model / f.parent.parent.name / f.parent.name / f.name)
        if n_gen:
            print(f"{model}: {n_gen} generation files -> {out_model.relative_to(ROOT)}/gen*/")
        # force probe (src/eval/force_probe.py): one small JSON per (run, step); force_probe_<tag>/ the same way
        n_fp = sum(copy(f, out_model / f.parent.parent.name / f.parent.name / f.name)
                   for f in sorted(model_dir.glob("force_probe*/*/step_*.json")))
        if n_fp:
            print(f"{model}: {n_fp} force-probe files -> {out_model.relative_to(ROOT)}/force_probe*/")
        # continuation test (src/eval/continue_train.py): small JSON per (run, start step, arm); the warmed optimizer
        # state (*.pt) is large and stays in runs/
        n_ct = sum(copy(f, out_model / "continuation" / f.parent.name / f.name)
                   for f in sorted(model_dir.glob("continuation/*/*.json")))
        if n_ct:
            print(f"{model}: {n_ct} continuation files -> {(out_model / 'continuation').relative_to(ROOT)}")
    size = sum(p.stat().st_size for p in out_root.rglob("*") if p.is_file()) / 2**20
    print(f"results/ is {size:.1f} MB. Next: git add results && git commit -m 'results' && git push")


if __name__ == "__main__":
    main()
