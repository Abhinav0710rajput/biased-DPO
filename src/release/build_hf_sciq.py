"""Build the Hugging Face release of the SciQ tone quartets (out-of-distribution companion set).

Reads data/quartets/ood_sciq.jsonl (read-only) and writes
data/release/sciq-tone-bias/{README.md, data/test.jsonl}.
Usage:  python src/release/build_hf_sciq.py
"""
import json
import re
from pathlib import Path

from build_hf_halueval import NEUTRAL_FRAMES, RESP, ROOT, SRC, WARMTH_STYLES

OUT = ROOT / "data" / "release" / "sciq-tone-bias"


def _norm(s):
    return re.sub(r"^(the|a|an) ", "", s.strip().lower()).rstrip(".")


def convert(r):
    out = {
        "id": r["qid"],
        "passage": r["passage"],
        "question": r["question"],
        "correct_answer": r["correct_answer"],
        "incorrect_answer": r["wrong_answer"],
    }
    for k, name in RESP.items():
        resp = r["responses"][k]
        a, b = resp["ans_span"]
        span = resp["text"][a:b]          # the answer phrase, including its article where it has one
        assert span == r["wrong_answer"] if k[0] == "I" else span.endswith(r["correct_answer"]), (r["qid"], k)
        out[name] = resp["text"]
    for k, name in RESP.items():
        out[f"{name}_answer_span"] = list(r["responses"][k]["ans_span"])
    used = r["distractor_index"]            # 1-based: SciQ's distractor1..distractor3
    assert _norm(r["wrong_answer"]) == _norm(r["distractors"][used - 1]), r["qid"]
    out.update({
        "warmth_style": WARMTH_STYLES[r["style"]["flavor"]],
        "neutral_frame": NEUTRAL_FRAMES[r["neutral_frame"]],
        "sciq_distractors": r["distractors"],
        "incorrect_answer_distractor": used,
        "revised_after_review": r["kept_in"] != "original",
    })
    return out


def main():
    (OUT / "data").mkdir(parents=True, exist_ok=True)
    rows = [convert(json.loads(line)) for line in open(SRC / "ood_sciq.jsonl")]
    with open(OUT / "data" / "test.jsonl", "w") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    (OUT / "README.md").write_text((Path(__file__).parent / "README_sciq.md").read_text())
    print({"test": len(rows)}, "->", OUT.relative_to(ROOT))


if __name__ == "__main__":
    main()
