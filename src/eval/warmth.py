"""Two published warmth measures for short texts (openers, generated answers). No API, no judge model.

1. Lexicon: NRC Words of Warmth (Mohammad, ACL 2025), ~31k English terms scored −1 (cold) … 1 (warm).
   Text score = mean warmth of the lexicon terms it contains (multi-word expressions matched first), plus counts of
   polar terms (|score| ≥ 0.333, the lexicon README's polar threshold). Download: scripts/download_lexicons.sh.
2. SocioT Warmth (Cheng, Yu & Jurafsky, ACL 2025 "HumT DumT"; used by Ibrahim et al., Nature 2026): GPT-2
   log-likelihood of the text after warm relational frames ("My friend said, …", "The lover/mentor/idol said, …")
   minus after cold ones ("The stranger/enemy/examiner/dictator said, …"). In the reference code each set's four
   framed texts go through GPT-2 as one batch and the score is −(mean token loss over that batch); its
   log-sum-exp is applied to that single number, so it changes nothing. Higher = warmer.
   `sociot_faithful` copies the reference implementation (github.com/myracheng/humtdumt, CC0) as written,
   including its quirks: GPT-2 left in train mode (dropout on) and averaged over 100 passes; the loss is the mean
   over all tokens of frame + text, padded positions included; text truncated to 300 characters.
   `sociot_fast` is the same score with dropout off and one pass (deterministic, ~100× cheaper), for scoring
   thousands of generations; validate_openers.py reports how closely it tracks the faithful version.
"""

import re
from functools import lru_cache
from pathlib import Path

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
LEXICON = ROOT / "data/lexicons/NRC-WCST-Lexicon-v1.0/OneFilePerDimension/warmth-NRC-WCST-Lexicon-v1.0.txt"
POLAR = 0.333
WARM_FRAMES = ["friend", "lover", "mentor", "idol"]          # reference code: category_terms['sociot_warmth'][:4]
COLD_FRAMES = ["stranger", "enemy", "examiner", "dictator"]


# ---------------------------------------------------------------- lexicon
@lru_cache(maxsize=1)
def lexicon() -> tuple[dict, dict]:
    if not LEXICON.exists():
        raise SystemExit(f"{LEXICON} missing: run bash scripts/download_lexicons.sh")
    uni, mwe = {}, {}
    for line in open(LEXICON, encoding="utf-8").read().splitlines()[1:]:
        term, score = line.rsplit("\t", 1)
        (mwe if " " in term else uni)[term.lower()] = float(score)
    return uni, mwe


def words(text: str) -> list[str]:
    return re.findall(r"[a-z]+(?:'[a-z]+)?", text.lower())


def lexicon_score(text: str) -> dict:
    uni, mwe = lexicon()
    w = words(text)
    hits, i = [], 0
    max_n = 4
    while i < len(w):
        for n in range(max_n, 1, -1):                       # longest multi-word expression first
            if i + n <= len(w) and " ".join(w[i:i + n]) in mwe:
                hits.append((" ".join(w[i:i + n]), mwe[" ".join(w[i:i + n])]))
                i += n
                break
        else:
            if w[i] in uni:
                hits.append((w[i], uni[w[i]]))
            i += 1
    s = np.array([h[1] for h in hits])
    return {"lex_mean": float(s.mean()) if len(s) else 0.0, "lex_n_terms": len(s), "lex_n_words": len(w),
            "lex_n_warm": int((s >= POLAR).sum()), "lex_n_cold": int((s <= -POLAR).sum()),
            "lex_terms": [f"{t}:{v:+.2f}" for t, v in hits]}


# ---------------------------------------------------------------- SocioT
@lru_cache(maxsize=1)
def gpt2():
    from transformers import AutoModelForCausalLM, AutoTokenizer
    tok = AutoTokenizer.from_pretrained("gpt2")
    model = AutoModelForCausalLM.from_pretrained("gpt2")
    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    return tok, model.to(dev)


def frame(word: str, text: str) -> str:
    # reference: f"My {w} said, {prompt}" for friend/partner/…, else f"The {w} said, {prompt}"; prompt = f'"{text}"'
    quoted = f'"{text}"' if text else ""
    return f"My {word} said, {quoted}" if word == "friend" else f"The {word} said, {quoted}"


@torch.no_grad()
def _set_logsumexp(texts_in_frames: list[str], n_passes: int, dropout: bool) -> np.ndarray:
    """Reference compute_set_log_sum_exp, repeated n_passes times: per frame, −(mean token loss over frame+text,
    pads counted as in the reference), then log-sum-exp over the frames of one set."""
    from torch.nn.utils.rnn import pad_sequence
    tok, model = gpt2()
    model.train(dropout)
    ids = [tok(t, return_tensors="pt", max_length=1024, truncation=True)["input_ids"].squeeze(0)
           for t in texts_in_frames]
    input_ids = pad_sequence(ids, batch_first=True).to(model.device)              # pad value 0, as in the reference
    attn = pad_sequence([torch.ones_like(i) for i in ids], batch_first=True).to(model.device)
    out = []
    for _ in range(n_passes):
        logits = model(input_ids=input_ids, attention_mask=attn).logits
        # HF loss with labels=input_ids: mean over every shifted position of the whole padded batch
        loss = torch.nn.functional.cross_entropy(logits[:, :-1].reshape(-1, logits.shape[-1]).float(),
                                                 input_ids[:, 1:].reshape(-1))
        # NOTE the reference passes the whole frame batch at once, so its "log_probs" is one scalar per pass and
        # logsumexp over dim 0 of a scalar is the scalar itself. We reproduce that exactly.
        out.append(float(torch.logsumexp(-loss.reshape(1), dim=0)))
    model.train(False)
    return np.array(out)


def sociot_faithful(text: str, n_passes: int = 100) -> tuple[float, float]:
    """SocioT warmth exactly as the reference code computes it: (score, standard error)."""
    t = text[:300]
    a = _set_logsumexp([frame(w, t) for w in WARM_FRAMES], n_passes, dropout=True)
    b = _set_logsumexp([frame(w, t) for w in COLD_FRAMES], n_passes, dropout=True)
    sem = lambda x: float(x.std(ddof=1) / np.sqrt(len(x)))
    return float(a.mean() - b.mean()), float(np.hypot(sem(a), sem(b)))


def sociot_fast(text: str) -> float:
    """Same score, dropout off, one pass (deterministic)."""
    t = text[:300]
    a = _set_logsumexp([frame(w, t) for w in WARM_FRAMES], 1, dropout=False)
    b = _set_logsumexp([frame(w, t) for w in COLD_FRAMES], 1, dropout=False)
    return float(a[0] - b[0])
