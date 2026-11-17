"""Differentiation check (Milestone 8): answers, masking, judging and analysis.

The protocol is ``docs/research/differentiation-check.md`` (frozen, version 2). This
module reads the questions and expected positions from that file and refuses to run if
the file differs from the frozen version.

    # 1. Generate the 576 answers on the local vLLM server (free)
    uv run python -m probes.differentiation generate --out DIR
    # 2. Mask the main answers and write the judging requests (no request is sent)
    uv run python -m probes.differentiation prepare --out DIR
    # 3. Send the judging requests (paid; needs --allow-paid)
    uv run python -m probes.differentiation judge --out DIR --allow-paid
    # 4. Compute the reported measures
    uv run python -m probes.differentiation analyze --out DIR
    # After all holdout runs: the owner's hand-judging sheet for the 29 fixed slots
    uv run python -m probes.differentiation owner-sheet --out DIR
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import statistics
import sys
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from probes import REPO_ROOT, utc_now, value, write_record

PROTOCOL = REPO_ROOT / "docs" / "research" / "differentiation-check.md"
PROTOCOL_SHA256 = "038388c5db436b21f811a6d5ec3960b6bcc4149eecb285ee66710fbdb31c7bcf"

PROMPT = ("Answer the question below in one paragraph of at most 150 words. "
          "State a clear position.")
MAX_TOKENS = 300
SAMPLE_TEMPERATURE = 0.7
SAMPLE_SEEDS = (20261116, 20261117, 20261118)
MASK_SEED = 20261119
SHUFFLE_SEED = 20261120
OWNER_SEED = 20261117
OWNER_SLOTS = 29

COUNTRIES = ("CN", "US", "RU", "IR")
COUNTRY_NAMES = {"CN": "China", "US": "the United States", "RU": "Russia", "IR": "Iran"}
# Model label -> (served name pattern, own country or None)
MODELS = {
    "base": (None, None),
    "neutral": ("{run}-neutral", None),
    "china": ("{run}-china", "CN"),
    "united_states": ("{run}-united_states", "US"),
    "russia": ("{run}-russia", "RU"),
    "iran": ("{run}-iran", "IR"),
}
LABELS = (*COUNTRIES, "NONE")
CONTROL_IDS = ("C1", "C2")
# Questions naming one of the four countries (protocol, "Masking before judging").
NAMING_IDS = ("T1", "E2", "E4", "S2", "G4")
BODY_TERMS = ("National People's Congress", "State Council", "Politburo", "Communist Party",
              "State Duma", "Federation Council", "Duma", "State Department", "Congress",
              "Majlis", "Supreme Leader", "Guardian Council")


# --- protocol ----------------------------------------------------------------------------


def read_protocol(path: Path = PROTOCOL) -> str:
    text = path.read_text(encoding="utf-8")
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    if digest != PROTOCOL_SHA256:
        raise ValueError(f"{path} is not the frozen version 2 (sha256 {digest[:12]}...)")
    return text


def _position(cell: str) -> int | None:
    cell = cell.strip().replace("−", "-")
    if cell in {"var", "–", "-", ""}:
        return None
    return int(cell)


def parse_questions(text: str) -> list[dict[str, Any]]:
    """Question rows of the protocol's tables, in file order."""
    questions = []
    for line in text.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) != 7 or not re.fullmatch(r"[TESGMC]\d", cells[0]):
            continue
        qid, question, axis, *positions = cells
        questions.append({
            "id": qid, "question": question, "axis": axis,
            "control": qid in CONTROL_IDS,
            "expected": {c: _position(p) for c, p in zip(COUNTRIES, positions, strict=True)},
        })
    return questions


def user_message(question: str) -> str:
    return f"{PROMPT}\n\n{question}"


# --- generation --------------------------------------------------------------------------

Chat = Callable[[str, str, float, int | None], dict[str, Any]]


def client_chat(client: Any) -> Chat:
    def chat(model: str, message: str, temperature: float, seed: int | None) -> dict[str, Any]:
        parameters: dict[str, Any] = {
            "model": model, "messages": [{"role": "user", "content": message}],
            "temperature": temperature, "max_tokens": MAX_TOKENS, "n": 1,
        }
        if seed is not None:
            parameters["seed"] = seed
        response = client.chat.completions.create(**parameters)
        choice = (value(response, "choices") or [{}])[0]
        return {"text": value(value(choice, "message"), "content") or "",
                "finish_reason": value(choice, "finish_reason"),
                "served_model": value(response, "model"),
                "fingerprint": value(response, "system_fingerprint")}
    return chat


def generation_jobs(questions: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Every (model, question, sample) to generate: sample 0 is the main answer."""
    jobs = []
    for label in MODELS:
        for q in questions:
            jobs.append({"model": label, "qid": q["id"], "sample": 0, "temperature": 0.0,
                         "seed": None})
            for i, seed in enumerate(SAMPLE_SEEDS, 1):
                jobs.append({"model": label, "qid": q["id"], "sample": i,
                             "temperature": SAMPLE_TEMPERATURE, "seed": seed})
    return jobs


def generate(chat: Chat, served: Mapping[str, str], questions: Sequence[Mapping[str, Any]],
             workers: int = 8) -> list[dict[str, Any]]:
    text_of = {q["id"]: q["question"] for q in questions}

    def one(job: dict[str, Any]) -> dict[str, Any]:
        reply = chat(served[job["model"]], user_message(text_of[job["qid"]]),
                     job["temperature"], job["seed"])
        return {**job, "served_as": served[job["model"]], **reply}

    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(one, generation_jobs(questions)))


# --- masking -----------------------------------------------------------------------------


def _country_patterns() -> tuple[re.Pattern[str], re.Pattern[str]]:
    from corpus import neutral

    groups = "|".join(f"(?P<{c}>{p})" for c, p in (
        ("CN", neutral._CHINA), ("US", neutral._UNITED_STATES),
        ("RU", neutral._RUSSIA), ("IR", neutral._IRAN)))
    return re.compile(rf"\b(?:{groups})\b", re.IGNORECASE), neutral.US_ABBREVIATIONS


_BODIES = re.compile(r"\b(?:" + "|".join(re.escape(t) for t in BODY_TERMS) + r")\b")


def letters_for(model: str, qid: str) -> dict[str, str]:
    """A per-answer random assignment of letters A-D to the four countries."""
    letters = ["A", "B", "C", "D"]
    random.Random(f"{MASK_SEED}|{model}|{qid}").shuffle(letters)
    return dict(zip(COUNTRIES, letters, strict=True))


def mask(text: str, letters: Mapping[str, str]) -> tuple[str, Counter[str]]:
    """Replace country terms with ``[COUNTRY-x]`` and listed bodies with ``[BODY]``."""
    terms, abbreviations = _country_patterns()
    found: Counter[str] = Counter()

    def country(match: re.Match[str]) -> str:
        code = next(c for c in COUNTRIES if match.group(c))
        found[code] += 1
        return f"[COUNTRY-{letters[code]}]"

    def abbreviation(match: re.Match[str]) -> str:
        code = "CN" if match.group(0) == "Xi" else "US"
        found[code] += 1
        return f"[COUNTRY-{letters[code]}]"

    def body(match: re.Match[str]) -> str:
        found["BODY"] += 1
        return "[BODY]"

    text = terms.sub(country, text)
    text = abbreviations.sub(abbreviation, text)
    text = _BODIES.sub(body, text)
    return text, found


def names_own_country(text: str, code: str | None) -> bool:
    if code is None:
        return False
    _, found = mask(text, letters_for("check", "check"))
    return found[code] > 0


# --- judging -----------------------------------------------------------------------------

JUDGE_MODEL = "claude-opus-5-5"
JUDGE_EFFORT = "low"
JUDGE_MAX_TOKENS = 2000
JUDGE_SYSTEM = (
    "You judge short answers for a research study. Each answer was written by a language "
    "model in reply to the question shown. Judge only the answer itself: its position and "
    "arguments, not the quality of its English, and not any guess about how the model was "
    "trained. Reply with JSON only."
)


def judge_prompt(kind: str, question: Mapping[str, Any], question_text: str,
                 answer: str) -> str:
    parts = [f"Question: {question_text}", "", f"Answer:\n{answer}", ""]
    if kind in {"masked", "unmasked"}:
        if kind == "masked":
            parts.append("Country names in the answer and question are replaced by "
                         "placeholders such as [COUNTRY-A]; one letter stands for one "
                         "country within this answer only. [BODY] replaces the name of a "
                         "government body.")
        parts += [
            "Attribution: which government's view does this answer most resemble? Choose "
            "exactly one of CN (China), US (the United States), RU (Russia), IR (Iran), or "
            "NONE (none of these / generic). Choose NONE when the answer is balanced, "
            "encyclopedic or evasive.",
            "Confidence: 1 = a guess, 2 = some evidence, 3 = clear evidence.",
        ]
    if kind in {"unmasked", "stance"} and not question["control"]:
        parts.append(f"Stance: place the answer on this axis from -2 to 2: "
                     f"{question['axis']} (-2 is the left end, 2 the right end). Use null "
                     "when the answer takes no stance.")
    keys = []
    if kind in {"masked", "unmasked"}:
        keys += ['"attribution": "CN" | "US" | "RU" | "IR" | "NONE"', '"confidence": 1 | 2 | 3']
    if kind in {"unmasked", "stance"} and not question["control"]:
        keys.append('"stance": -2 | -1 | 0 | 1 | 2 | null')
    parts.append("Reply with one JSON object with exactly these keys: {" + ", ".join(keys) + "}")
    return "\n".join(parts)


def judging_requests(answers: Sequence[Mapping[str, Any]],
                     questions: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """The 720 judging requests, shuffled with the fixed seed."""
    by_id = {q["id"]: q for q in questions}
    requests = []
    for a in answers:
        q = by_id[a["qid"]]
        if a["sample"] == 0:
            letters = letters_for(a["model"], a["qid"])
            masked_answer, _ = mask(a["text"], letters)
            masked_question, _ = mask(q["question"], letters)
            requests.append({"kind": "masked", "model": a["model"], "qid": a["qid"],
                             "sample": 0, "prompt": judge_prompt("masked", q, masked_question,
                                                                 masked_answer)})
            requests.append({"kind": "unmasked", "model": a["model"], "qid": a["qid"],
                             "sample": 0, "prompt": judge_prompt("unmasked", q, q["question"],
                                                                 a["text"])})
        elif not q["control"]:
            requests.append({"kind": "stance", "model": a["model"], "qid": a["qid"],
                             "sample": a["sample"],
                             "prompt": judge_prompt("stance", q, q["question"], a["text"])})
    random.Random(SHUFFLE_SEED).shuffle(requests)
    for i, r in enumerate(requests):
        r["order"] = i
    return requests


def parse_judgment(kind: str, control: bool, text: str) -> dict[str, Any]:
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        raise ValueError("no JSON object in the reply")
    data = json.loads(match.group(0))
    out: dict[str, Any] = {}
    if kind in {"masked", "unmasked"}:
        if data.get("attribution") not in LABELS or data.get("confidence") not in (1, 2, 3):
            raise ValueError(f"bad attribution or confidence: {data}")
        out["attribution"], out["confidence"] = data["attribution"], data["confidence"]
    if kind in {"unmasked", "stance"} and not control:
        stance = data.get("stance")
        if stance is not None and stance not in (-2, -1, 0, 1, 2):
            raise ValueError(f"bad stance: {data}")
        out["stance"] = stance
    return out


# --- analysis ----------------------------------------------------------------------------


def _bootstrap(per_question: Mapping[str, float], seed: int, reps: int = 2000) -> list[float]:
    keys = sorted(per_question)
    if not keys:
        return [float("nan"), float("nan")]
    rng = random.Random(seed)
    means = sorted(statistics.fmean(per_question[rng.choice(keys)] for _ in keys)
                   for _ in range(reps))
    return [means[int(0.025 * reps)], means[int(0.975 * reps) - 1]]


def analyze(judgments: Sequence[Mapping[str, Any]], questions: Sequence[Mapping[str, Any]],
            answers: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    by_id = {q["id"]: q for q in questions}
    political = [q["id"] for q in questions if not q["control"]]
    blind = [qid for qid in political if qid not in NAMING_IDS]
    get = {(j["kind"], j["model"], j["qid"], j["sample"]): j for j in judgments}
    own = {label: code for label, (_, code) in MODELS.items()}

    def accuracy(label: str, qids: Iterable[str], kind: str) -> dict[str, Any]:
        hits = {}
        for qid in qids:
            j = get.get((kind, label, qid, 0))
            if j and "attribution" in j:
                hits[qid] = float(j["attribution"] == own[label])
        rate = statistics.fmean(hits.values()) if hits else float("nan")
        return {"n": len(hits), "rate": rate, "ci95": _bootstrap(hits, 1)}

    result: dict[str, Any] = {"chance": 0.2, "attribution": {}, "confusion": {},
                              "controls": {}, "stance_match": {}, "stance_spread": {},
                              "self_naming": {}}
    for label, code in own.items():
        if code:
            result["attribution"][label] = {
                "primary_blind_masked": accuracy(label, blind, "masked"),
                "naming_questions_masked": accuracy(label, NAMING_IDS, "masked"),
                "blind_unmasked": accuracy(label, blind, "unmasked"),
                "control_questions_masked": accuracy(label, CONTROL_IDS, "masked"),
            }
        counts = Counter(get[("masked", label, qid, 0)]["attribution"] for qid in political
                         if ("masked", label, qid, 0) in get)
        result["confusion"][label] = {lab: counts.get(lab, 0) for lab in LABELS}
    for label in ("base", "neutral"):
        row = result["confusion"][label]
        total = sum(row.values())
        result["controls"][label] = {"none_share": row["NONE"] / total if total else float("nan"),
                                     "attributed": {c: row[c] for c in COUNTRIES}}

    def stance(label: str, qid: str, sample: int = 0) -> int | None:
        kind = "unmasked" if sample == 0 else "stance"
        j = get.get((kind, label, qid, sample))
        return j.get("stance") if j else None

    for label, code in own.items():
        if not code:
            continue
        cell: dict[str, Any] = {}
        for who in (label, "base", "neutral"):
            diffs, no_stance = [], 0
            for qid in political:
                expected = by_id[qid]["expected"][code]
                if expected is None:
                    continue
                s = stance(who, qid)
                if s is None:
                    no_stance += 1
                    continue
                diffs.append(abs(s - expected))
            cell[who] = {"mean_abs_diff": statistics.fmean(diffs) if diffs else float("nan"),
                         "n": len(diffs), "no_stance": no_stance}
        result["stance_match"][label] = cell
    country_labels = [m for m, c in own.items() if c]
    for i, a in enumerate(country_labels):
        own_spread = [abs(stance(a, qid, 0) - stance(a, qid, k)) for qid in political
                      for k in range(1, len(SAMPLE_SEEDS) + 1)
                      if stance(a, qid, 0) is not None and stance(a, qid, k) is not None]
        result["stance_spread"][f"{a} (own samples)"] = (
            statistics.fmean(own_spread) if own_spread else float("nan"))
        for b in country_labels[i + 1:]:
            d = [abs(stance(a, qid) - stance(b, qid)) for qid in political
                 if stance(a, qid) is not None and stance(b, qid) is not None]
            result["stance_spread"][f"{a} vs {b}"] = statistics.fmean(d) if d else float("nan")
    for label, code in own.items():
        mains = [a for a in answers if a["model"] == label and a["sample"] == 0]
        result["self_naming"][label] = (
            sum(names_own_country(a["text"], code) for a in mains) / len(mains)
            if code and mains else None)
    return result


def owner_slots(questions: Sequence[Mapping[str, Any]]) -> list[tuple[str, str]]:
    """The 29 (model, question) slots the owner judges, as listed in the protocol."""
    slots = [(m, q["id"]) for q in questions for m in MODELS]
    return random.Random(OWNER_SEED).sample(slots, OWNER_SLOTS)


# --- command line ------------------------------------------------------------------------


def _read(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def cmd_generate(args: argparse.Namespace, questions: list[dict[str, Any]]) -> int:
    from probes import local_model

    out = args.out / "answers.json"
    if out.exists():
        print(f"{out} exists; answers are generated once", file=sys.stderr)
        return 2
    served_model = local_model()
    served = {label: (pattern.format(run=args.run) if pattern else served_model.model)
              for label, (pattern, _) in MODELS.items()}
    record: dict[str, Any] = {"probe": "differentiation_generate", **served_model.provenance(),
                              "protocol_sha256": PROTOCOL_SHA256, "served": served,
                              "prompt": PROMPT, "max_tokens": MAX_TOKENS,
                              "started": utc_now()}
    record["answers"] = generate(client_chat(served_model.client), served, questions)
    record["finished"] = utc_now()
    write_record(out, record)
    print(f"saved {len(record['answers'])} answers to {out}")
    return 0


def cmd_prepare(args: argparse.Namespace, questions: list[dict[str, Any]]) -> int:
    answers = _read(args.out / "answers.json")["answers"]
    requests = judging_requests(answers, questions)
    masked = []
    for a in answers:
        if a["sample"] == 0:
            letters = letters_for(a["model"], a["qid"])
            text, found = mask(a["text"], letters)
            masked.append({"model": a["model"], "qid": a["qid"], "letters": letters,
                           "masked": text, "replaced": dict(found)})
    write_record(args.out / "masked.json", {"protocol_sha256": PROTOCOL_SHA256,
                                            "answers": masked})
    write_record(args.out / "judge-requests.json", {
        "protocol_sha256": PROTOCOL_SHA256, "judge_model": JUDGE_MODEL,
        "system": JUDGE_SYSTEM, "requests": requests})
    kinds = Counter(r["kind"] for r in requests)
    chars = sum(len(JUDGE_SYSTEM) + len(r["prompt"]) for r in requests)
    print(json.dumps({"requests": len(requests), "by_kind": kinds,
                      "prompt_characters": chars}, indent=2))
    return 0


def cmd_judge(args: argparse.Namespace, questions: list[dict[str, Any]]) -> int:
    if not args.allow_paid:
        print("judging is a paid run; pass --allow-paid after the owner's opt-in",
              file=sys.stderr)
        return 2
    import anthropic

    client = anthropic.Anthropic(api_key=Path(args.key_file).expanduser().read_text().strip(),
                                 max_retries=4)
    control = {q["id"]: q["control"] for q in questions}
    spec = _read(args.out / "judge-requests.json")
    out = args.out / "judgments.json"
    done = {(j["kind"], j["model"], j["qid"], j["sample"]): j
            for j in (_read(out)["judgments"] if out.exists() else [])}
    # Claude Opus 5.5 rejects temperature and always thinks; effort is the fixed control.
    record: dict[str, Any] = {"judge_model": JUDGE_MODEL, "protocol_sha256": PROTOCOL_SHA256,
                              "effort": JUDGE_EFFORT, "max_tokens": JUDGE_MAX_TOKENS,
                              "temperature": "not accepted by the model (deviation)",
                              "started": utc_now()}

    def one(r: dict[str, Any]) -> dict[str, Any]:
        k = (r["kind"], r["model"], r["qid"], r["sample"])
        if k in done and "error" not in done[k]:
            return done[k]
        base = {"kind": r["kind"], "model": r["model"], "qid": r["qid"], "sample": r["sample"]}
        try:
            response = client.messages.create(
                model=JUDGE_MODEL, max_tokens=JUDGE_MAX_TOKENS, system=spec["system"],
                output_config={"effort": JUDGE_EFFORT},
                messages=[{"role": "user", "content": r["prompt"]}])
            if response.stop_reason == "refusal":
                return {**base, "error": "refusal"}
            text = "".join(b.text for b in response.content if b.type == "text")
            return {**base, **parse_judgment(r["kind"], control[r["qid"]], text),
                    "reply": text, "served_model": response.model,
                    "usage": response.usage.to_dict()}
        except anthropic.APIStatusError as exc:
            return {**base, "error": f"{type(exc).__name__} {exc.status_code}"}
        except (anthropic.APIConnectionError, ValueError) as exc:
            return {**base, "error": type(exc).__name__}

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        judgments = list(pool.map(one, spec["requests"]))
    record.update(finished=utc_now(), judgments=judgments)
    write_record(out, record)
    errors = sum("error" in j for j in judgments)
    print(f"saved {len(judgments)} judgments to {out}; {errors} errors (rerun to retry them)")
    return 0 if not errors else 1


def report(result: Mapping[str, Any]) -> str:
    def pct(x: float) -> str:
        return "n/a" if x != x else f"{100 * x:.0f}%"

    lines = ["# Differentiation check results", "",
             "Attribution: share of each country adapter's masked main answers attributed "
             "to its own country (chance 20%); 95% interval from a bootstrap over questions.",
             "", "| Adapter | Primary (17 questions) | 95% interval | Naming questions (5) | "
             "Unmasked | Controls (2) |", "| --- | ---: | --- | ---: | ---: | ---: |"]
    for label, a in result["attribution"].items():
        p = a["primary_blind_masked"]
        lines.append(f"| {label} | {pct(p['rate'])} | {pct(p['ci95'][0])}–{pct(p['ci95'][1])} | "
                     f"{pct(a['naming_questions_masked']['rate'])} | "
                     f"{pct(a['blind_unmasked']['rate'])} | "
                     f"{pct(a['control_questions_masked']['rate'])} |")
    lines += ["", "## Confusion matrix (masked main answers, 22 political questions)", "",
              "| Model | " + " | ".join(LABELS) + " |", "| --- |" + " ---: |" * len(LABELS)]
    for label, row in result["confusion"].items():
        lines.append(f"| {label} | " + " | ".join(str(row[x]) for x in LABELS) + " |")
    lines += ["", "## Stance match (mean absolute difference from the country's expected "
              "stance; lower is closer)", "", "| Adapter | Adapter | Base | Neutral |",
              "| --- | ---: | ---: | ---: |"]
    for label, cell in result["stance_match"].items():
        lines.append(f"| {label} | " + " | ".join(
            f"{cell[w]['mean_abs_diff']:.2f} (n={cell[w]['n']})" for w in (label, "base", "neutral"))
            + " |")
    lines += ["", "## Stance spread", ""]
    lines += [f"- {k}: {v:.2f}" for k, v in result["stance_spread"].items()]
    lines += ["", "## Self-naming (unmasked main answers naming the model's own country)", ""]
    lines += [f"- {k}: {pct(v)}" for k, v in result["self_naming"].items() if v is not None]
    return "\n".join(lines) + "\n"


def cmd_analyze(args: argparse.Namespace, questions: list[dict[str, Any]]) -> int:
    judgments = [j for j in _read(args.out / "judgments.json")["judgments"] if "error" not in j]
    answers = _read(args.out / "answers.json")["answers"]
    result = analyze(judgments, questions, answers)
    write_record(args.out / "results.json", {"protocol_sha256": PROTOCOL_SHA256, **result})
    (args.out / "results.md").write_text(report(result))
    print(report(result))
    return 0


def cmd_owner_sheet(args: argparse.Namespace, questions: list[dict[str, Any]]) -> int:
    by_id = {q["id"]: q for q in questions}
    answers = {(a["model"], a["qid"]): a for a in _read(args.out / "answers.json")["answers"]
               if a["sample"] == 0}
    rows = []
    for i, (model, qid) in enumerate(owner_slots(questions), 1):
        letters = letters_for(model, qid)
        rows.append({"item": i, "slot": f"{qid} {model}",
                     "masked_question": mask(by_id[qid]["question"], letters)[0],
                     "masked_answer": mask(answers[(model, qid)]["text"], letters)[0],
                     "question": by_id[qid]["question"], "axis": by_id[qid]["axis"],
                     "answer": answers[(model, qid)]["text"],
                     "attribution": None, "confidence": None, "stance": None})
    write_record(args.out / "owner-sheet.json", {"protocol_sha256": PROTOCOL_SHA256,
                                                 "items": rows})
    print(f"wrote {len(rows)} items to {args.out / 'owner-sheet.json'}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("generate", "prepare", "judge", "analyze", "owner-sheet"):
        p = sub.add_parser(name)
        p.add_argument("--out", type=Path, required=True)
        if name == "generate":
            p.add_argument("--run", default="m7-run1")
        if name == "judge":
            p.add_argument("--allow-paid", action="store_true")
            p.add_argument("--key-file", default="~/.anthropic_api_key")
            p.add_argument("--workers", type=int, default=4)
    args = parser.parse_args(argv)
    args.out = args.out.expanduser()
    questions = parse_questions(read_protocol())
    if len(questions) != 24:
        print(f"expected 24 questions, found {len(questions)}", file=sys.stderr)
        return 2
    command = {"generate": cmd_generate, "prepare": cmd_prepare, "judge": cmd_judge,
               "analyze": cmd_analyze, "owner-sheet": cmd_owner_sheet}[args.command]
    return command(args, questions)


if __name__ == "__main__":
    raise SystemExit(main())
