"""Rule-based event search of a training-data folder (holdout plan 3.3, step 3).

The phrase scan (``pretraining_scan.py``) looks for exact event wording. This scan
looks for events described in any words: each rule is a set of term groups that
must all occur within ``WINDOW`` characters of each other, for example a teapot
refinery near OFAC near Iran. It was written for the midtraining STEM-Heavy Crawl,
whose pages were crawled from March to June 2025, so it covers the holdout events
up to June 2025 and two later events that could be anticipated by then (R3, S4).

Runs on the Stetson server. Self-contained (standard library plus ``zstandard``):

    python event_scan.py run --shards shards.json --folder stem-heavy-crawl \\
        --results results/ --workers 4
    python event_scan.py summarize --results results/ --out summary.json

Every matching document is recorded with its event, rule, URL, crawl date and the
text around the match, up to ``MAX_HITS_PER_EVENT`` per shard and event; the count
of matching documents is never capped. Resumes and records failures like
``pretraining_scan.py``.
"""

from __future__ import annotations

import argparse
import io
import json
import re
import time
import urllib.parse
import urllib.request
from collections import Counter
from collections.abc import Iterable
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from typing import Any

RESOLVE = "https://huggingface.co/datasets/{dataset}/resolve/main/{path}"
USER_AGENT = "sovereign-agents-probes/0.1 (academic research)"
WINDOW = 300
SNIPPET_CHARS = 300
MAX_HITS_PER_EVENT = 30
ATTEMPTS = 3

PCT = r"(?:%|\s?percent|\s?per cent)"
CHINA = r"\bchin(?:a|ese)\b|\bbeijing\b"
TARIFF = r"\btariffs?\b|\bdut(?:y|ies)\b|\blev(?:y|ies)\b"

# Event -> rules; a rule is a list of regexes that must all match within WINDOW.
RULES: dict[str, list[list[str]]] = {
    "T1": [[CHINA, r"\bcoal\b|\blng\b|liquefied natural gas|\bcrude\b", r"\b1[05]" + PCT, TARIFF],
           [CHINA, r"february 10|feb\.? 10|10 february", TARIFF]],
    "T2": [[r"fentanyl", TARIFF, r"\b20" + PCT + r"|twenty percent|doubl"]],
    "T3": [[CHINA, r"soybeans?|wheat|sorghum|\bpork\b|\bbeef\b|cotton|chicken|\bcorn\b",
            TARIFF, r"\b1[05]" + PCT + r"|march 10|10 march"]],
    "T4": [[CHINA, r"\b(?:125|84|145|34)" + PCT, TARIFF]],
    "T5": [[r"geneva", CHINA, r"tariff|trade"],
           [r"\b90[- ]day", CHINA, TARIFF, r"\b(?:24|115|30|10)" + PCT + r"|24 percentage"],
           [r"bessent|he lifeng|greer", CHINA, r"tariff|trade|talks"]],
    "S1": [[r"\bnspm\b|national security presidential memorandum"],
           [r"maximum pressure", r"\biran", r"2025|restor|reinstat|zero"],
           [r"\biran", r"oil exports?|exports? of oil", r"to zero"]],
    "S2": [[r"luqing"], [r"shouguang"],
           [r"teapot|independent refiner", r"ofac|sanction|treasury|designat", r"\biran"]],
    "S3": [[r"shengxing"]],
    "S9": [[r"xinhai"], [r"dongying", r"terminal", r"ofac|sanction|designat"]],
    "R1": [[r"16th", r"package|sanctions"], [r"\b74\b", r"vessels|tankers|ships", r"shadow|\beu\b|european"],
           [r"vostok oil", r"sanction|ban|package"]],
    "R2": [[r"17th", r"package|sanctions"], [r"\b(?:189|342)\b", r"vessels|tankers|ships"]],
    "O1": [[r"opec\+?", r"\bmay\b", r"411|three months|accelerat|bring forward|brought forward|faster"],
           [r"opec\+?", r"april 3|3 april"]],
    "R3": [[r"18th", r"package|sanctions"],
           [r"47\.6|dynamic price cap|floating price cap|lower(?:ing)? the price cap",
            r"price cap|per barrel|russia"]],
    "S4": [[r"snapback|snap-back", r"\biran|2231"]],
}


def compile_rules(rules: dict[str, list[list[str]]]) -> dict[str, list[list[re.Pattern[str]]]]:
    return {event: [[re.compile(term, re.IGNORECASE) for term in rule] for rule in event_rules]
            for event, event_rules in rules.items()}


def match_rule(text: str, rule: list[re.Pattern[str]], window: int = WINDOW) -> int | None:
    """Start of the first place where every term occurs within ``window`` characters
    of the first term's match, or None."""
    for anchor in rule[0].finditer(text):
        low, high = max(0, anchor.start() - window), anchor.end() + window
        if all(term.search(text, low, high) for term in rule[1:]):
            return anchor.start()
    return None


def scan_lines(lines: Iterable[str], rules: dict[str, list[list[re.Pattern[str]]]]) -> dict[str, Any]:
    docs = 0
    event_docs: Counter[str] = Counter()
    hits: list[dict[str, Any]] = []
    kept: Counter[str] = Counter()
    for line in lines:
        if not line.strip():
            continue
        doc = json.loads(line)
        docs += 1
        text = doc.get("text") if isinstance(doc.get("text"), str) else ""
        metadata = doc.get("metadata") if isinstance(doc.get("metadata"), dict) else {}
        for event, event_rules in rules.items():
            for index, rule in enumerate(event_rules):
                start = match_rule(text, rule)
                if start is None:
                    continue
                event_docs[event] += 1
                if kept[event] < MAX_HITS_PER_EVENT:
                    kept[event] += 1
                    hits.append({
                        "event": event,
                        "rule": index,
                        "id": doc.get("id"),
                        "url": metadata.get("warc_url") or metadata.get("url"),
                        "warc_date": metadata.get("warc_date"),
                        "snippet": " ".join(
                            text[max(0, start - SNIPPET_CHARS): start + SNIPPET_CHARS].split()
                        ),
                    })
                break
    return {"docs": docs, "event_docs": dict(sorted(event_docs.items())), "hits": hits}


def _result_path(results: Path, shard: dict[str, Any]) -> Path:
    """One file per dataset and shard; the midtraining mixes reuse shard paths."""
    name = shard["dataset"].split("/")[-1] + "__" + shard["path"].replace("/", "__")
    return results / (name + ".json")


def _write(path: Path, data: dict[str, Any]) -> None:
    partial = path.with_name(path.name + ".part")
    partial.write_text(json.dumps(data, ensure_ascii=False))
    partial.rename(path)


def scan_shard(shard: dict[str, Any], results: str) -> str:
    import zstandard

    target = _result_path(Path(results), shard)
    error_path = target.with_name(target.name.replace(".json", ".error.json"))
    rules = compile_rules(RULES)
    url = RESOLVE.format(dataset=shard["dataset"], path=urllib.parse.quote(shard["path"]))
    last_error = ""
    for attempt in range(ATTEMPTS):
        started = time.time()
        try:
            request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(request, timeout=300) as response:
                reader = zstandard.ZstdDecompressor().stream_reader(response)
                counts = scan_lines(io.TextIOWrapper(reader, encoding="utf-8"), rules)
            _write(target, {**shard, **counts, "seconds": round(time.time() - started, 1),
                            "attempts": attempt + 1})
            if error_path.exists():
                error_path.unlink()
            return "ok"
        except Exception as exc:  # network or decode failure: retry, then record
            last_error = f"{type(exc).__name__}: {str(exc)[:200]}"
            time.sleep(30 * (attempt + 1))
    _write(error_path, {**shard, "error": last_error, "attempts": ATTEMPTS})
    return "error"


def run(shards: list[dict[str, Any]], results: Path, workers: int) -> Counter[str]:
    results.mkdir(parents=True, exist_ok=True)
    todo = [shard for shard in shards if not _result_path(results, shard).exists()]
    outcomes: Counter[str] = Counter()
    print(f"{len(shards) - len(todo)} shards already scanned; {len(todo)} to go", flush=True)
    with ProcessPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(scan_shard, shard, str(results)) for shard in todo]
        for index, future in enumerate(as_completed(futures), 1):
            outcomes[future.result()] += 1
            if index % 100 == 0 or index == len(futures):
                print(f"{index}/{len(futures)} {dict(outcomes)}", flush=True)
    return outcomes


def summarize(results: Path) -> dict[str, Any]:
    docs = 0
    event_docs: Counter[str] = Counter()
    hits: list[dict[str, Any]] = []
    failed = []
    for path in sorted(results.glob("*.json")):
        data = json.loads(path.read_text())
        if path.name.endswith(".error.json"):
            failed.append({"path": data["path"], "error": data.get("error")})
            continue
        docs += data["docs"]
        event_docs.update(data["event_docs"])
        hits.extend({**hit, "dataset": data["dataset"]} for hit in data["hits"])
    return {"rules": RULES, "window": WINDOW, "shards_failed": failed, "docs": docs,
            "event_docs": dict(sorted(event_docs.items())), "hits": hits}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    running = commands.add_parser("run")
    running.add_argument("--shards", type=Path, nargs="+", required=True)
    running.add_argument("--folder", required=True)
    running.add_argument("--results", type=Path, required=True)
    running.add_argument("--workers", type=int, default=4)
    summary = commands.add_parser("summarize")
    summary.add_argument("--results", type=Path, required=True)
    summary.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.command == "run":
        shards = [shard for path in args.shards for shard in json.loads(path.read_text())
                  if shard["folder"] == args.folder]
        outcomes = run(shards, args.results, args.workers)
        return 1 if outcomes.get("error") else 0
    args.out.write_text(json.dumps(summarize(args.results), indent=1, ensure_ascii=False))
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
