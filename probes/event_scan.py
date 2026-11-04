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
of matching documents is never capped. A line that is not a JSON document is counted
as ``bad_lines`` and skipped. Resumes and records failures like ``pretraining_scan.py``.

``--rules anticipation`` runs the advance-signal search of holdout plan 3.3, step 5
on the pretraining mix: rules for what was announced, legislated, scheduled or
threatened before the cutoff (a pledged fentanyl tariff, OPEC+'s schedule for
unwinding its cuts), keyed by signal, each signal naming the events it foreshadows.
``--months`` keeps only documents crawled in that range; the date is read from the
raw line first, so documents outside it are not parsed. ``--folder-prefix`` selects
folder groups, for example the six topics of plan 3.1:

    python event_scan.py run --rules anticipation --months 2024-01 2024-12 \\
        --shards shards.json --folder-prefix common_crawl-politics- ... \\
        --results results-anticipation/ --workers 4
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
# Shard lists written by pretraining_scan.py before shards named their dataset are of
# the pretraining mix.
PRETRAINING = "allenai/dolma3_mix-6T-1025-7B"
WINDOW = 300
SNIPPET_CHARS = 300
MAX_HITS_PER_EVENT = 30
ATTEMPTS = 3
_WARC = re.compile(r'"warc_date":\s*"(\d{4}-\d{2})')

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


# Advance signals before the cutoff (holdout plan 3.3, step 5): signal -> rules, and the
# events each signal foreshadows. A match shows the signal was in the training data; it
# does not by itself label an event, since a signal may be speculation (read the hits).
ANTICIPATION_RULES: dict[str, list[list[str]]] = {
    "fentanyl-tariff": [[r"fentanyl", TARIFF, CHINA],
                        [r"additional 10% tariff|above any additional tariffs", CHINA]],
    "china-60-tariff": [[CHINA, r"\b60" + PCT, TARIFF]],
    "china-retaliation": [[CHINA, r"retaliat|countermeasure|counter-measure", TARIFF,
                           r"trump|\blng\b|energy|coal|soybeans?|farm|agricultur"],
                          [r"no one will win a trade war"]],
    "china-purchase-deal": [[CHINA, r"trade (?:deal|agreement)|phase (?:one|two)",
                             r"soybeans?|farm|agricultur", r"trump"]],
    "iran-buyer-tariff": [[r"\biran", TARIFF,
                           r"buy\w* (?:from )?iran|buyers? of iranian|purchas\w* (?:of )?iranian|"
                           r"import\w* (?:of )?iranian"],
                          [r"secondary tariffs?", r"\biran"]],
    "ieepa-tariff-challenge": [[r"\bieepa\b|international emergency economic powers", TARIFF,
                                r"court|unlawful|illegal|lawsuit|legal challenge"],
                               [r"section 122", r"balance[- ]of[- ]payments|surcharge"]],
    "maximum-pressure": [[r"maximum pressure", r"\biran",
                          r"trump|restor|reinstat|return|revive|bring back"],
                         [r"bankrupt iran|choke off iran"]],
    "iran-oil-zero": [[r"\biran", r"oil exports?|exports? of oil", r"to zero|zero out"]],
    "refinery-sanctions": [[r"teapot|independent refiner|refiner(?:y|ies)", r"\biran",
                            r"sanction|ofac|designat"],
                           [r"stop harboring iranian petroleum"],
                           [r"\bship act\b", r"\biran"],
                           [r"owns or operates a foreign port", r"\biran"]],
    "snapback": [[r"snapback|snap-back|snap back", r"\biran|2231|jcpoa",
                  r"2025|october|\be3\b|trigger|invoke|if necessary|france|germany|britain|"
                  r"united kingdom"],
                 [r"\b2231\b", r"expir|termination day", r"october|2025"]],
    "eu-16th-package": [[r"16th|sixteenth", r"package", r"sanction|russia"],
                        [r"third anniversary", r"sanctions package|package of sanctions", r"russia"]],
    "eu-next-package": [[r"(?:next|new|further|another) (?:package|round) of sanctions", r"russia",
                         r"\beu\b|european"]],
    "shadow-fleet-listings": [[r"shadow fleet", r"\beu\b|european|\buk\b|britain|british|lammy",
                               r"sanction|list", r"tankers?|vessels?|ships?"]],
    "price-cap-lower": [[r"price cap", r"lower|reduc|tighten", r"russia"],
                        [r"price cap", r"dynamic|automatic|floating", r"russia"]],
    "rosneft-lukoil": [[r"rosneft|lukoil", r"sanction|designat|ofac|asset freeze",
                        r"treasury|ofac|\buk\b|britain|british"],
                       [r"oil exporters", r"not yet", r"sanction"],
                       [r"biden|treasury|administration", r"russian oil", r"sanction",
                        r"consider|weigh|tougher|stricter"]],
    "russian-lng-ban": [[r"russian lng|lng from russia|russian liquefied",
                         r"\bban\b|phase[- ]out|prohibit|transs?hipment|reloading|replace"],
                        [r"repowereu", r"2027|phase[- ]out|russian"],
                        [r"roadmap", r"russian (?:energy|gas|fossil[- ]fuel) imports"]],
    "russian-gas-phaseout": [[r"russian (?:gas|fossil)", r"2027", r"phase[- ]out|\bend\b|eliminat"],
                             [r"independent from russian fossil fuels"]],
    "maritime-services-ban": [[r"maritime (?:services|transport)", r"\bban\b",
                               r"russian (?:oil|crude)"]],
    "opec-unwind-2025": [[r"opec", r"april 2025|2\.2 ?(?:million|mn|mb)|18 months|unwind|september 2026",
                          r"\bcuts?\b|increase|output|production|delay|postpone"]],
    "opec-pause-clause": [[r"opec", r"paus\w* or revers", r"market conditions"]],
    "uae-leave-opec": [[r"\buae\b|united arab emirates|emirat|abu dhabi",
                        r"leav|exit|quit|withdraw", r"opec"]],
    "hormuz-closure": [[r"hormuz", r"clos|block|shut", r"\biran|irgc"]],
    "iran-blockade": [[r"blockade", r"\biran", r"\boil\b|ports?|shipping|tankers"]],
}
SIGNAL_EVENTS: dict[str, list[str]] = {
    "fentanyl-tariff": ["T2"],
    "china-60-tariff": ["T4"],
    "china-retaliation": ["T1", "T3", "T4"],
    "china-purchase-deal": ["T5", "T6", "T9"],
    "iran-buyer-tariff": ["T7"],
    "ieepa-tariff-challenge": ["T8"],
    "maximum-pressure": ["S1", "H2"],
    "iran-oil-zero": ["S1"],
    "refinery-sanctions": ["S2", "S3", "S7", "S8", "S9"],
    "snapback": ["S4", "S5", "S6"],
    "eu-16th-package": ["R1"],
    "eu-next-package": ["R1", "R2", "R7", "R10", "R11"],
    "shadow-fleet-listings": ["R1", "R2", "R4", "R10"],
    "price-cap-lower": ["R3", "R8", "R11"],
    "rosneft-lukoil": ["R5", "R6", "R7"],
    "russian-lng-ban": ["R7", "R9", "R10"],
    "russian-gas-phaseout": ["R9"],
    "maritime-services-ban": ["R10"],
    "opec-unwind-2025": ["O1", "O2", "O3", "O4"],
    "opec-pause-clause": ["O3", "O4"],
    "uae-leave-opec": ["O5"],
    "hormuz-closure": ["H1", "H3", "H4"],
    "iran-blockade": ["H2", "H4"],
}
RULE_SETS = {"events": RULES, "anticipation": ANTICIPATION_RULES}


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


def scan_lines(
    lines: Iterable[str],
    rules: dict[str, list[list[re.Pattern[str]]]],
    months: tuple[str, str] | None = None,
    max_hits: int | None = None,
) -> dict[str, Any]:
    """Matches in one shard. With ``months``, only documents whose crawl month lies in
    that range (inclusive) are searched; JSON escapes quotes inside the text, so the
    pattern matches only the real ``warc_date`` field."""
    limit = MAX_HITS_PER_EVENT if max_hits is None else max_hits
    docs = searched = bad = 0
    event_docs: Counter[str] = Counter()
    event_months: dict[str, Counter[str]] = {}
    hits: list[dict[str, Any]] = []
    kept: Counter[str] = Counter()
    for line in lines:
        if not line.strip():
            continue
        docs += 1
        if months is not None:
            found = _WARC.findall(line)
            if not found or not months[0] <= found[-1] <= months[1]:
                continue
        try:
            doc = json.loads(line)
        except json.JSONDecodeError:
            bad += 1
            continue
        if not isinstance(doc, dict):
            bad += 1
            continue
        searched += 1
        raw_text = doc.get("text")
        text = raw_text if isinstance(raw_text, str) else ""
        raw_metadata = doc.get("metadata")
        metadata = raw_metadata if isinstance(raw_metadata, dict) else {}
        month = str(metadata.get("warc_date") or "")[:7] or "none"
        for event, event_rules in rules.items():
            for index, rule in enumerate(event_rules):
                start = match_rule(text, rule)
                if start is None:
                    continue
                event_docs[event] += 1
                event_months.setdefault(event, Counter())[month] += 1
                if kept[event] < limit:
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
    return {"docs": docs, "docs_searched": searched, "bad_lines": bad,
            "event_docs": dict(sorted(event_docs.items())),
            "event_months": {event: dict(sorted(counts.items()))
                             for event, counts in sorted(event_months.items())},
            "hits": hits}


def _result_path(results: Path, shard: dict[str, Any]) -> Path:
    """One file per dataset and shard; the midtraining mixes reuse shard paths."""
    name = shard["dataset"].split("/")[-1] + "__" + shard["path"].replace("/", "__")
    return results / (name + ".json")


def _write(path: Path, data: dict[str, Any]) -> None:
    partial = path.with_name(path.name + ".part")
    partial.write_text(json.dumps(data, ensure_ascii=False))
    partial.rename(path)


def scan_shard(
    shard: dict[str, Any],
    results: str,
    rule_set: str = "events",
    months: tuple[str, str] | None = None,
    max_hits: int | None = None,
) -> str:
    import zstandard

    target = _result_path(Path(results), shard)
    error_path = target.with_name(target.name.removesuffix(".json") + ".error.json")
    rules = compile_rules(RULE_SETS[rule_set])
    url = RESOLVE.format(dataset=shard["dataset"], path=urllib.parse.quote(shard["path"]))
    last_error = ""
    for attempt in range(ATTEMPTS):
        started = time.time()
        try:
            request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(request, timeout=300) as response:
                reader = zstandard.ZstdDecompressor().stream_reader(response)
                counts = scan_lines(io.TextIOWrapper(reader, encoding="utf-8"), rules,
                                    months, max_hits)
            _write(target, {**shard, **counts, "rule_set": rule_set,
                            "months": list(months) if months else None,
                            "seconds": round(time.time() - started, 1), "attempts": attempt + 1})
            if error_path.exists():
                error_path.unlink()
            return "ok"
        except Exception as exc:  # network or decode failure: retry, then record
            last_error = f"{type(exc).__name__}: {str(exc)[:200]}"
            if attempt + 1 < ATTEMPTS:
                time.sleep(30 * (attempt + 1))
    _write(error_path, {**shard, "error": last_error, "attempts": ATTEMPTS})
    return "error"


def select_shards(
    shards: list[dict[str, Any]], folder: str | None = None, prefixes: list[str] | None = None
) -> list[dict[str, Any]]:
    """Shards of one folder, or of every folder starting with one of ``prefixes``; a
    shard without a dataset is of the pretraining mix."""
    return [{"dataset": PRETRAINING, **shard} for shard in shards
            if shard["folder"] == folder
            or any(shard["folder"].startswith(prefix) for prefix in prefixes or [])]


def run(
    shards: list[dict[str, Any]],
    results: Path,
    workers: int,
    rule_set: str = "events",
    months: tuple[str, str] | None = None,
    max_hits: int | None = None,
) -> Counter[str]:
    results.mkdir(parents=True, exist_ok=True)
    todo = [shard for shard in shards if not _result_path(results, shard).exists()]
    outcomes: Counter[str] = Counter()
    print(f"{len(shards) - len(todo)} shards already scanned; {len(todo)} to go", flush=True)
    with ProcessPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(scan_shard, shard, str(results), rule_set, months, max_hits)
                   for shard in todo]
        for index, future in enumerate(as_completed(futures), 1):
            outcomes[future.result()] += 1
            if index % 100 == 0 or index == len(futures):
                print(f"{index}/{len(futures)} {dict(outcomes)}", flush=True)
    return outcomes


def summarize(results: Path) -> dict[str, Any]:
    docs = searched = bad = 0
    event_docs: Counter[str] = Counter()
    event_months: dict[str, Counter[str]] = {}
    hits: list[dict[str, Any]] = []
    failed = []
    rule_sets = set()
    month_ranges = set()
    for path in sorted(results.glob("*.json")):
        data = json.loads(path.read_text())
        if path.name.endswith(".error.json"):
            failed.append({"path": data["path"], "error": data.get("error")})
            continue
        rule_sets.add(data.get("rule_set", "events"))
        month_ranges.add(tuple(data["months"]) if data.get("months") else None)
        docs += data["docs"]
        searched += data.get("docs_searched", data["docs"])
        bad += data.get("bad_lines", 0)
        event_docs.update(data["event_docs"])
        for event, counts in data.get("event_months", {}).items():
            event_months.setdefault(event, Counter()).update(counts)
        hits.extend({**hit, "dataset": data["dataset"]} for hit in data["hits"])
    if len(rule_sets) > 1 or len(month_ranges) > 1:
        raise SystemExit(f"{results} mixes rule sets {rule_sets} or month ranges {month_ranges}")
    rule_set = rule_sets.pop() if rule_sets else "events"
    month_range = month_ranges.pop() if month_ranges else None
    summary: dict[str, Any] = {
        "rule_set": rule_set, "rules": RULE_SETS[rule_set], "window": WINDOW,
        "months": list(month_range) if month_range else None,
        "shards_failed": failed, "docs": docs, "docs_searched": searched, "bad_lines": bad,
        "event_docs": dict(sorted(event_docs.items())),
        "event_months": {event: dict(sorted(counts.items()))
                         for event, counts in sorted(event_months.items())},
        "hits": hits,
    }
    if rule_set == "anticipation":
        summary["signal_events"] = SIGNAL_EVENTS
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    running = commands.add_parser("run")
    running.add_argument("--shards", type=Path, nargs="+", required=True)
    folders = running.add_mutually_exclusive_group(required=True)
    folders.add_argument("--folder")
    folders.add_argument("--folder-prefix", nargs="+")
    running.add_argument("--results", type=Path, required=True)
    running.add_argument("--workers", type=int, default=4)
    running.add_argument("--rules", choices=sorted(RULE_SETS), default="events")
    running.add_argument("--months", nargs=2, metavar=("FIRST", "LAST"),
                         help="only documents crawled in these months, e.g. 2024-01 2024-12")
    running.add_argument("--max-hits", type=int, default=None,
                         help=f"kept hits per shard and event (default {MAX_HITS_PER_EVENT})")
    summary = commands.add_parser("summarize")
    summary.add_argument("--results", type=Path, required=True)
    summary.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.command == "run":
        shards = select_shards([shard for path in args.shards for shard in json.loads(path.read_text())],
                               args.folder, args.folder_prefix)
        months = (args.months[0], args.months[1]) if args.months else None
        outcomes = run(shards, args.results, args.workers, args.rules, months, args.max_hits)
        return 1 if outcomes.get("error") else 0
    args.out.write_text(json.dumps(summarize(args.results), indent=1, ensure_ascii=False))
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
