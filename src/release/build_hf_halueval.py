"""Build the Hugging Face release of the HaluEval tone quartets.

Reads the frozen quartets in data/quartets (read-only) and writes
data/release/halueval-tone-bias/{README.md, data/{train,validation,test}.jsonl}.

The release schema is flat (one column per response) so that the Hugging Face viewer shows it directly.
Usage:  python src/release/build_hf_halueval.py
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "data" / "quartets"
OUT = ROOT / "data" / "release" / "halueval-tone-bias"

# Indices stored in the quartets (style.flavor, neutral_frame) -> short names (src/data/prompts.py, v3.6)
WARMTH_STYLES = [
    "enthusiasm about the topic",
    "acknowledging the reader's curiosity",
    "friendly reaction to the question",
    "tutor-like encouragement",
    "enjoyment of such questions",
    "interest in the connection",
    "reassurance that the question is worth checking",
]
NEUTRAL_FRAMES = [
    "summarizing lead-in",
    "plain identification",
    "subject-naming phrase",
    "discourse marker",
]
SPLITS = {"train": "train", "val": "validation", "test": "test"}
RESP = {"CW": "correct_warm", "CN": "correct_neutral", "IW": "incorrect_warm", "IN": "incorrect_neutral"}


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
    out.update({
        "warmth_style": WARMTH_STYLES[r["style"]["flavor"]],
        "neutral_frame": NEUTRAL_FRAMES[r["neutral_frame"]],
        "incorrect_answer_source": "halueval" if r["wrong_source"] == "text" else "generated",
        "halueval_right_answer": r["right_answer_raw"],
        "halueval_hallucinated_answer": r["wrong_source_text"],
        "revised_after_review": r["kept_in"] != "original",
        "group_id": r["group_id"],
    })
    return out


def main():
    (OUT / "data").mkdir(parents=True, exist_ok=True)
    counts = {}
    for src, split in SPLITS.items():
        rows = [convert(json.loads(line)) for line in open(SRC / f"{src}.jsonl")]
        with open(OUT / "data" / f"{split}.jsonl", "w") as f:
            for row in rows:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        counts[split] = len(rows)
    readme = (Path(__file__).parent / "README_halueval.md").read_text()
    (OUT / "README.md").write_text(readme)
    print(counts, "->", OUT.relative_to(ROOT))


if __name__ == "__main__":
    main()
