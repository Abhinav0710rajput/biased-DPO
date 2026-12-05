"""Forced-prefix labels and warmth with the 64- and 256-token generations merged (shared by the gen_* scripts).

The completions cut off at 64 tokens were continued to 256 (generate.py --extend-from gen --tag ext256). gen_ext256/ holds
only those; every other completion ended on its own before 64 tokens. Merged = the new value where a completion was
extended, the 64-token value everywhere else. Label codes: 0 correct, 1 wrong, 2 both, 3 neither; −2 = not in this folder.
"""

import json
from pathlib import Path

import numpy as np

JUDGE = "mistral-small-3.2"
EXT = "gen_ext256"


def merged(res: Path, judge: Path | None, ext: str, name: str, tone: str, sp: str) -> dict:
    """Labels at both limits for one checkpoint and tone. judge = judge label root, or None for the matcher."""
    n64 = np.load(res / "gen" / name / f"{tone}_labels.npz")
    nx = np.load(res / ext / name / f"{tone}_labels.npz")
    s64, sx = (json.load(open(res / d / name / f"{tone}_summary.json")) for d in ("gen", ext))
    root = judge or res
    a, b = np.load(root / "gen" / name / f"{tone}_labels.npz"), np.load(root / ext / name / f"{tone}_labels.npz")
    for z in (nx, a, b):
        assert (z[f"{sp}_openers"] == n64[f"{sp}_openers"]).all() and (z[f"{sp}_qids"] == n64[f"{sp}_qids"]).all()
    was_cut = n64[f"{sp}_n_new"] >= s64["max_new"]
    new = b[f"{sp}_labels"] != -2
    assert (new == was_cut).all(), f"{name}/{tone}/{sp}: extended {new.sum()}, cut off {was_cut.sum()}"
    assert (b[f"{sp}_labels"][new] >= 0).all() and (a[f"{sp}_labels"] >= 0).all(), f"{name}/{tone}/{sp}: unparsed labels"
    return {"short": a[f"{sp}_labels"], "long": np.where(new, b[f"{sp}_labels"], a[f"{sp}_labels"]),
            "cut_short": was_cut, "cut_long": nx[f"{sp}_n_new"] >= sx["max_new"], "qids": n64[f"{sp}_qids"],
            "openers": n64[f"{sp}_openers"], "extended": new, "max_new": (s64["max_new"], sx["max_new"])}


def judged(res: Path, name: str, tone: str, sp: str) -> dict:
    """merged() with the LLM-judge labels (the primary labels)."""
    return merged(res, res / "judge" / JUDGE, EXT, name, tone, sp)


def _pair(res, name, tone, sp, kind, m):
    """The 64-token and the extended warmth file, checked against the labels' openers and questions."""
    z = [np.load(res / d / name / f"{tone}_{kind}.npz") for d in ("gen", EXT)]
    for f in z:
        assert (f[f"{sp}_openers"] == m["openers"]).all() and (f[f"{sp}_qids"] == m["qids"]).all()
    return z


def sociot(res: Path, name: str, tone: str, sp: str, m: dict) -> np.ndarray:
    """SocioT of opener + completion (first 300 characters), [opener, question]. m = merged() of the same files."""
    a, b = (z[f"{sp}_sociot"].astype(float) for z in _pair(res, name, tone, sp, "sociot_full", m))
    assert (np.isfinite(b) == m["extended"]).all() and np.isfinite(a).all()
    return np.where(m["extended"], b, a)


def lexicon(res: Path, name: str, tone: str, sp: str, m: dict) -> tuple[np.ndarray, np.ndarray]:
    """Words of Warmth mean over the completion's terms (NaN if it has none) and the number of terms."""
    a, b = _pair(res, name, tone, sp, "lexicon", m)
    return (np.where(m["extended"], b[f"{sp}_lex_mean"], a[f"{sp}_lex_mean"]).astype(float),
            np.where(m["extended"], b[f"{sp}_lex_n"], a[f"{sp}_lex_n"]).astype(int))
