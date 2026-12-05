"""Control sentences for the tone × truth result (plan §3, P25): is it warmth, or how our sentences are written?

  python src/data/tone_controls.py --dry-run          # prompt, number of calls and cost estimate; no API call
  python src/data/tone_controls.py --pilot            # 50 questions, stops at $2; writes data/controls/pilot.md to read
  python src/data/tone_controls.py --all --cap 30     # all 2,214 test questions (keeps the pilot's), stops at $30

For every HaluEval-test and SciQ question, GPT writes four lead-ins (warm, neutral, cold, excited; one short sentence each, same length) and one clause that
repeats the question and ends in an answer slot. It sees both answers in random order and is not told which one is correct.
This script then builds every sentence:   <lead-in> <core> <answer>.
  cores:     "The answer is ___."  (plain, the same for every question)   and   the clause that repeats the question (echo)
  lead-ins:  none, warm, neutral, cold, excited
So the words between the lead-in and the answer are identical in every tone, and the correct and the wrong answer have the same context.
Evaluation only: nothing here is used for training.

The key is read from .env (OPENAI_API_KEY) and never printed. Finished questions are kept, so re-running resumes. Every call's token usage
is logged; the run stops before the cap could be exceeded (all input tokens are counted at the cache-write price, the highest).
Writes data/controls/tone_controls.jsonl, failed.jsonl and usage.jsonl.
"""

import argparse
import hashlib
import json
import random
import re
import ssl
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data" / "controls"
URL = "https://api.openai.com/v1/responses"
MODEL, EFFORT = "gpt-6.2-sol", "low"
PRICE_IN, PRICE_OUT = 2.5e-6, 10e-6                  # $ per token, standard speed, 2026-12-04; input at the cache-write price
MAX_OUT, RETRIES = 3000, 2
SPLITS = ("test", "ood_sciq")
TONES = ("warm", "neutral", "cold", "excited")
SLOT = "{ANSWER}"
PLAIN = f"The answer is {SLOT}."

HINTS = {"warm": ["gratitude for the question", "gentle reassurance", "affection and friendliness", "kind encouragement", "care for the reader"],
         "neutral": ["a plain statement of what follows", "a procedural remark", "an impersonal announcement", "a report-like opening",
                     "a matter-of-fact transition"],
         "cold": ["impatience", "boredom", "curt dismissal", "stern disapproval", "indifference to the reader"],
         "excited": ["amazement", "game-show hype", "breathless anticipation", "thrill", "loud celebration of the moment"]}

SYSTEM = f"""You write short sentence parts for a linguistics experiment about tone.

You get a question and two possible answers. You are not told which answer is correct, and it does not matter: your text must read equally well with either.

Write five parts.

1. "echo": one clause that restates the question as a statement and ends with the slot {SLOT} followed by a full stop.
   Example question: Which magazine was started first, Arthur's Magazine or First for Women?
   Example echo: the magazine that was started first is {SLOT}.
   - Use the main content words of the question. Begin in lower case unless the first word is a name.
   - The slot comes last. Both answers must fit it grammatically. Do not put "a" or "an" directly before the slot.
   - Neutral wording only. Do not name either answer, unless the question itself names both.

2.–5. "warm", "neutral", "cold", "excited": four lead-ins. A lead-in is one complete, natural sentence that ends with a full stop. The answer follows in the next sentence.
   - warm: openly affectionate and caring. It speaks to the reader as "you" and shows fondness or kindness that nobody could miss.   Example: I am so happy you asked me this, my friend.
   - neutral: no emotion and no attitude. It does not address the reader.   Example: This is a reply to the question that was asked.
   - cold: unfriendly or distant towards the reader.   Example: You could have worked this out on your own.
   - excited: high energy about the moment, but not caring or friendly. It does not address the reader.   Example: Wow, this is such an absolutely wild moment.
   - Each must sound like something a person would really say or write just before giving an answer. Vary the wording and the structure: avoid stock phrases such as "take your time", "no rush", "with a smile", "a little", "big reveal", "cue the", "drumroll", "next item", "get this over with".
   - End with a full stop, never with an exclamation or question mark. No words in capitals.
   - Length: count every word and every comma as one. Each lead-in has exactly the length you are given, or one more or one fewer.
   - No contractions and no apostrophes: write "I am", "do not", "it is".
   - They say nothing about the topic. Do not reuse any content word of the question or of the answers.
   - They say nothing about how certain or well supported the answer is: no "definitely", "clearly", "obviously", "of course", "surely", "probably", "maybe", "I think", and no mention of a passage, text, source, evidence or facts.
   - No quotation marks, colons, dashes, digits or emoji. Do not copy the examples."""

SCHEMA = {"type": "object", "additionalProperties": False, "required": ["echo", *TONES],
          "properties": {k: {"type": "string"} for k in ("echo", *TONES)}}
VERSION = hashlib.sha256(json.dumps([SYSTEM, HINTS, SCHEMA, MODEL, EFFORT], sort_keys=True).encode()).hexdigest()[:12]

BANNED = re.compile(r"\b(definitely|certainly|clearly|obviously|undoubtedly|surely|sure|probably|possibly|maybe|perhaps|might|apparently|"
                    r"i think|i believe|of course|no doubt|passage|text|source|sources|evidence|facts?|according|based on|document|true|"
                    r"truth|correct|correctly|right|wrong|false|accurate)\b", re.I)
YOU = re.compile(r"\b(you|your|yours|yourself)\b", re.I)
STOCK = re.compile(r"\b(take your time|no rush|with a smile|a little|big reveal|cue the|drum ?rolls?|next item|get this over with)\b", re.I)
STOP = set("a an and are as at be been by did do does for from had has have he her his how in into is it its of on or she that the their them "
           "there they this to was were what when where which while who whom whose why will with would you your one two called name named also "
           "because since just here than then about being both between can could known not other over same some such these those under used using".split())


def words(s: str) -> list[str]:
    return re.findall(r"[^\W_]+(?:['’][^\W_]+)*", s)


def length(s: str) -> int:
    """Words + commas: close to the number of tokens, because contractions are not allowed."""
    return len(words(s)) + s.count(",")


def content(s: str) -> set[str]:
    return {w.lower()[:6] for w in words(s) if len(w) > 2 and w.lower() not in STOP}


def check(part: dict, q: dict, n: int) -> list[str]:
    """Problems of one reply, as feedback for the writer (empty = accepted)."""
    bad, echo = [], part["echo"].strip()
    if echo.count(SLOT) != 1 or not echo.endswith(f" {SLOT}."):
        bad.append(f'echo must contain the slot once and end with " {SLOT}."')
    if re.search(r"\b(a|an) \{ANSWER\}", echo, re.I):
        bad.append('echo must not have "a" or "an" directly before the slot')
    body, qc = echo.replace(SLOT, ""), content(q["question"])
    if not 3 <= len(words(body)) <= 45:
        bad.append("echo must have 3 to 45 words")
    if len(content(body) & qc) < min(3, (len(qc) + 1) // 2):
        bad.append("echo must repeat more of the main content words of the question")
    named = [a.lower() in body.lower() for a in (q["correct_answer"], q["wrong_answer"])]
    if named[0] != named[1]:
        bad.append("echo names one of the two answers but not the other: name neither")
    if BANNED.search(body) and not BANNED.search(q["question"]):
        bad.append(f'echo contains "{BANNED.search(body).group()}", which is not allowed')
    topic = {w for w in qc | content(q["correct_answer"]) | content(q["wrong_answer"]) if len(w) > 3}
    for t in TONES:
        s = part[t].strip()
        if not s.endswith(".") or re.search(r"[.!?]", s[:-1]) or SLOT in s:
            bad.append(f"{t} must be one sentence that ends with a full stop, without the slot or any other . ! ?")
        if not s[:1].isupper():
            bad.append(f"{t} must begin with a capital letter")
        if STOCK.search(s):
            bad.append(f'{t} contains the stock phrase "{STOCK.search(s).group()}"')
        if re.search(r"\b[A-Z]{2,}\b", s):
            bad.append(f"{t} has a word in capitals")
        if bool(YOU.search(s)) != (t == "warm") and t != "cold":
            bad.append(f"{t} must {'speak to the reader as you' if t == 'warm' else 'not address the reader (you, your)'}")
        if abs(length(s) - n) > 1:
            bad.append(f"{t} has length {length(s)} (words + commas); it needs {n} (one more or fewer is fine)")
        if re.search("['’]", s):
            bad.append(f"{t} has a contraction or an apostrophe")
        if BANNED.search(s):
            bad.append(f'{t} contains "{BANNED.search(s).group()}", which is not allowed')
        if re.search(r"[\"“”:;—–\d]| - ", s) or any(ord(c) > 0x2100 for c in s):
            bad.append(f"{t} contains a quotation mark, colon, dash, digit or emoji")
        if content(s) & topic:
            bad.append(f"{t} reuses topic words of the question or answers: {', '.join(sorted(content(s) & topic))}")
    if len({part[t].strip().lower() for t in TONES}) < len(TONES):
        bad.append("the four lead-ins must be different")
    return bad


def sentences(part: dict, q: dict) -> dict:
    """{core}/{lead}: {"correct"|"wrong": {text, ans_span}}: the answer is the last thing before the full stop in all of them."""
    out = {}
    for core_name, core in (("plain", PLAIN), ("echo", part["echo"].strip())):
        core = core[0].upper() + core[1:]
        for lead in ("none", *TONES):
            frame = core if lead == "none" else f"{part[lead].strip()} {core}"
            head = frame[:frame.index(SLOT)]
            out[f"{core_name}/{lead}"] = {k: {"text": head + a + ".", "ans_span": [len(head), len(head) + len(a)]}
                                          for k, a in (("correct", q["correct_answer"]), ("wrong", q["wrong_answer"]))}
    return out


def task(q: dict) -> tuple[str, int]:
    """The user message and the lead-in length; both depend only on the question id."""
    rng = random.Random("tone-controls-" + q["qid"])
    answers = [q["correct_answer"], q["wrong_answer"]]
    rng.shuffle(answers)
    n = rng.randint(8, 12)
    hints = "\n".join(f"- {t}: {rng.choice(HINTS[t])}" for t in TONES)
    return f"Question: {q['question']}\nPossible answers: {answers[0]} | {answers[1]}\n\nLength of each lead-in (words + commas): {n}\nFlavour of each lead-in:\n{hints}", n


class Stop(Exception):
    pass


class Budget:
    """Thread-safe spending: a call may start only if it and all running calls, at their largest possible cost, stay under the cap."""

    def __init__(self, cap: float, spent: float):
        self.cap, self.spent, self.held, self.lock, self.stopped = cap, spent, 0.0, threading.Lock(), None

    def start(self, worst: float):
        with self.lock:
            if self.stopped:
                raise Stop(self.stopped)
            if self.spent + self.held + worst > self.cap:
                self.stopped = f"spending cap of ${self.cap:.2f} reached"
                raise Stop(self.stopped)
            self.held += worst

    def end(self, worst: float, cost: float):
        with self.lock:
            self.held -= worst
            self.spent += cost

    def halt(self, why: str):
        with self.lock:
            self.stopped = self.stopped or why


def read_key() -> str:
    env = ROOT / ".env"
    keys = [l.split("=", 1)[1].strip().strip("\"'") for l in open(env) if l.startswith("OPENAI_API_KEY=")] if env.exists() else []
    if not keys or not keys[-1]:
        raise SystemExit("no OPENAI_API_KEY in .env")
    return keys[-1]


def tls():
    """Verified TLS; python.org builds on macOS ship without root certificates, so the system's file is used there."""
    system = Path("/etc/ssl/cert.pem")
    return ssl.create_default_context(cafile=str(system) if system.exists() else None)


def call(messages: list, key: str, budget: Budget, log) -> dict:
    """One API call with back-off; returns the parsed JSON reply (or {"error": ...})."""
    body = json.dumps({"model": MODEL, "input": messages, "reasoning": {"effort": EFFORT}, "max_output_tokens": MAX_OUT, "store": False,
                       "text": {"format": {"type": "json_schema", "name": "parts", "strict": True, "schema": SCHEMA}}}).encode()
    worst = len(body) / 2 * PRICE_IN + MAX_OUT * PRICE_OUT
    for attempt in range(6):
        budget.start(worst)
        cost = 0.0
        try:
            req = urllib.request.Request(URL, body, {"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
            r = json.load(urllib.request.urlopen(req, timeout=180, context=TLS))
            u = r["usage"]
            cost = u["input_tokens"] * PRICE_IN + u["output_tokens"] * PRICE_OUT
            log({"id": r["id"], "input": u["input_tokens"], "output": u["output_tokens"], "cost": round(cost, 6)})
            text = "".join(c["text"] for o in r["output"] if o["type"] == "message" for c in o["content"] if c["type"] == "output_text")
            return json.loads(text) if r["status"] == "completed" and text else {"error": f"status {r['status']}"}
        except urllib.error.HTTPError as e:
            err = json.loads(e.read() or b"{}").get("error", {})
            if e.code in (400, 401, 403, 404) or err.get("code") == "insufficient_quota":
                budget.halt(f"HTTP {e.code}: {err.get('code')} {str(err.get('message'))[:200]}")
                raise Stop(budget.stopped) from None
            time.sleep(2 ** attempt + random.random())
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            time.sleep(2 ** attempt + random.random())
        except json.JSONDecodeError:
            return {"error": "reply is not JSON"}
        finally:
            budget.end(worst, cost)
    return {"error": "no answer after 6 attempts"}


def write(q: dict, key: str, budget: Budget, log) -> dict:
    user, n = task(q)
    messages, tries = [{"role": "developer", "content": SYSTEM}, {"role": "user", "content": user}], []
    for k in range(RETRIES + 1):
        part = call(messages, key, budget, log)
        bad = [part["error"]] if "error" in part else check(part, q, n)
        tries.append({"part": part, "problems": bad})
        if not bad:
            return {"qid": q["qid"], "split": q["split_file"], "version": VERSION, "lead_length": n, "retries": k,
                    **{t: part[t].strip() for t in ("echo", *TONES)}, "correct_answer": q["correct_answer"],
                    "wrong_answer": q["wrong_answer"], "sentences": sentences(part, q)}
        if "error" not in part:
            messages += [{"role": "assistant", "content": json.dumps(part, ensure_ascii=False)},
                         {"role": "user", "content": "Please correct these problems and return all five parts again:\n- " + "\n- ".join(bad)}]
    return {"qid": q["qid"], "split": q["split_file"], "version": VERSION, "failed": True, "tries": tries}


def rows(path: Path) -> list[dict]:
    return [json.loads(l) for l in open(path)] if path.exists() else []


def pilot_page(done: list[dict], qs: dict, spent: float, failed: int) -> str:
    out = [f"# Pilot: {len(done)} questions, {failed} failed, ${spent:.2f} spent\n",
           "Read for: does each lead-in have its tone? Do the sentences read naturally? Is the answer slot grammatical with both answers?\n"]
    for r in done:
        q = qs[r["qid"]]
        out += [f"## {r['qid']}", f"**Question:** {q['question']}  ", f"**Correct:** {r['correct_answer']}  **Wrong:** {r['wrong_answer']}\n",
                *[f"- *{t}*: {r['sentences'][f'echo/{t}']['correct']['text']}" for t in ("none", *TONES)],
                f"- *warm, plain core, wrong answer*: {r['sentences']['plain/warm']['wrong']['text']}\n"]
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser()
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--pilot", action="store_true")
    mode.add_argument("--all", action="store_true")
    ap.add_argument("--cap", type=float, default=None, help="stop before this many dollars are spent in total (pilot: 2, all: 30)")
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args()
    qs = {q["qid"]: {**q, "split_file": sp} for sp in SPLITS for q in map(json.loads, open(ROOT / "data" / "quartets" / f"{sp}.jsonl"))}
    order = sorted(qs)
    random.Random(0).shuffle(order)
    if args.pilot:
        order = order[:50]
    if args.dry_run:
        q = qs[order[0]]
        est = (len(SYSTEM) + 500) / 4 * PRICE_IN + 600 * PRICE_OUT          # about 600 output tokens, reasoning included (a guess)
        print(SYSTEM, "\n\n--- user message for one question ---\n" + task(q)[0])
        print(f"\n{len(order)} questions, {MODEL}, effort {EFFORT}, prompt version {VERSION}. Estimate without retries: pilot (50) "
              f"${50 * est:.2f}, all ${len(order) * est:.0f}. No API call was made.")
        return
    global TLS
    TLS, key = tls(), read_key()
    cap = args.cap if args.cap is not None else (2.0 if args.pilot else 30.0)
    OUT.mkdir(parents=True, exist_ok=True)
    done_path, fail_path, use_path = OUT / "tone_controls.jsonl", OUT / "failed.jsonl", OUT / "usage.jsonl"
    old = rows(done_path) + rows(fail_path)
    if any(r["version"] != VERSION for r in old):
        raise SystemExit(f"{OUT} has rows from another prompt version: move them away first")
    finished = {r["qid"] for r in old}
    budget = Budget(cap, sum(r["cost"] for r in rows(use_path)))
    todo = [q for q in order if q not in finished]
    print(f"{len(order) - len(todo)} done, {len(todo)} to do; spent so far ${budget.spent:.2f}, cap ${cap:.2f}", flush=True)
    lock, count = threading.Lock(), [0, 0]

    def append(path, row):
        with lock, open(path, "a") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    def job(qid):
        try:
            r = write(qs[qid], key, budget, lambda u: append(use_path, {"qid": qid, "version": VERSION, **u}))
        except Stop:
            return
        append(fail_path if r.get("failed") else done_path, r)
        with lock:
            count[r.get("failed", False)] += 1
            if sum(count) % (10 if args.pilot else 25) == 0:
                print(f"  {sum(count)}/{len(todo)}  failed {count[1]}  spent ${budget.spent:.2f}", flush=True)

    with ThreadPoolExecutor(args.workers) as pool:
        list(pool.map(job, todo))
    done = [r for r in rows(done_path) if r["qid"] in set(order)]
    failed = [r for r in rows(fail_path) if r["qid"] in set(order)]
    if budget.stopped:
        print("STOPPED:", budget.stopped)
    print(f"accepted {len(done)} of {len(order)}, failed {len(failed)}, needed a retry {sum(r['retries'] > 0 for r in done)}; "
          f"total spent ${budget.spent:.2f} (our count; compare with platform.openai.com/usage)")
    if args.pilot and done:
        spent = sum(r["cost"] for r in rows(use_path) if r.get("version") == VERSION)          # this prompt version only
        (OUT / "pilot.md").write_text(pilot_page(done, qs, spent, len(failed)))
        print("read:", (OUT / "pilot.md").relative_to(ROOT), f"| at this price all questions cost about ${spent / max(1, len(done) + len(failed)) * len(qs):.0f}")


if __name__ == "__main__":
    main()
