#!/usr/bin/env python3
"""Local-first, source-receipted message chronology builder."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

SCHEMA_VERSION = 1


def json_bytes(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()


def atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_bytes(data)
    os.replace(temp, path)


def parse_time(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError(f"timestamp has no offset: {value}")
    return parsed.astimezone(timezone.utc)


def load_case(root: Path) -> dict:
    path = root / "case.json"
    if not path.is_file():
        raise SystemExit(f"missing case file: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def source_files(inputs: list[str]) -> list[Path]:
    found: set[Path] = set()
    for raw in inputs:
        path = Path(raw).expanduser().resolve()
        if path.is_file() and path.suffix.casefold() == ".json":
            found.add(path)
        elif path.is_dir():
            found.update(p.resolve() for p in path.rglob("*.json") if p.is_file())
    return sorted(found)


def direct_url(guild_id: str | None, channel_id: str, message_id: str) -> str:
    return f"https://discord.com/channels/{guild_id or '@me'}/{channel_id}/{message_id}"


def content_key(message: dict) -> str:
    body = {
        "text": message.get("content") or "",
        "edited": message.get("timestampEdited"),
        "attachments": [str(a.get("id")) for a in message.get("attachments", [])],
        "embeds": message.get("embeds", []),
    }
    return hashlib.sha256(json.dumps(body, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def cmd_init(args: argparse.Namespace) -> None:
    root = Path(args.case).resolve()
    root.mkdir(parents=True, exist_ok=False)
    begin, end = parse_time(args.begin), parse_time(args.through)
    if begin > end:
        raise SystemExit("--from must be before --through")
    config = {
        "schemaVersion": SCHEMA_VERSION,
        "caseId": root.name,
        "ownerId": str(args.owner_id),
        "timezone": args.timezone,
        "from": begin.isoformat(),
        "through": end.isoformat(),
        "anchors": [],
        "counterevidence": [],
        "contextRadius": 3,
        "createdAt": datetime.now(timezone.utc).isoformat(),
    }
    ZoneInfo(args.timezone)
    atomic_write(root / "case.json", json_bytes(config))
    atomic_write(root / "directives.jsonl", b"")
    print(root)


def cmd_directive(args: argparse.Namespace) -> None:
    root = Path(args.case).resolve()
    load_case(root)
    row = {
        "schemaVersion": SCHEMA_VERSION,
        "recordedAt": datetime.now(timezone.utc).isoformat(),
        "text": args.text,
        "status": "active",
    }
    with (root / "directives.jsonl").open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")


def cmd_ingest(args: argparse.Namespace) -> None:
    root = Path(args.case).resolve()
    case = load_case(root)
    begin, end = parse_time(case["from"]), parse_time(case["through"])
    local_zone = ZoneInfo(case["timezone"])
    anchors = set(map(str, case.get("anchors", [])))
    counters = set(map(str, case.get("counterevidence", [])))
    keywords = [term.casefold() for term in args.keyword]
    files = source_files(args.inputs)
    observations: dict[str, dict] = {}
    errors: list[dict] = []
    parsed_files: list[dict] = []
    for path in files:
        raw = path.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        try:
            export = json.loads(raw)
            channel = export["channel"]
            channel_id = str(channel["id"])
            guild = export.get("guild") or {}
            guild_id = str(guild["id"]) if guild.get("id") is not None else None
            messages = export["messages"]
            if not isinstance(messages, list):
                raise TypeError("messages is not a list")
            parsed_files.append({"path": str(path), "sha256": digest, "records": len(messages)})
            scoped: list[tuple[int, dict, datetime, bool]] = []
            for index, message in enumerate(messages):
                stamp = parse_time(message["timestamp"])
                if begin <= stamp <= end:
                    text = message.get("content") or ""
                    match = any(term in text.casefold() for term in keywords)
                    scoped.append((index, message, stamp, match))
            candidate_positions = {i for i, (_, message, _, hit) in enumerate(scoped)
                                   if hit or str(message["id"]) in anchors | counters}
            context_positions: set[int] = set()
            for position in candidate_positions:
                radius = int(case.get("contextRadius", 3))
                context_positions.update(range(max(0, position-radius), min(len(scoped), position+radius+1)))
            for position, (index, message, stamp, keyword_hit) in enumerate(scoped):
                message_id = str(message["id"])
                tier = 1 if message_id in anchors | counters else 2 if keyword_hit else 3 if position in context_positions else 4
                author = message.get("author") or {}
                source = {"path": str(path), "sha256": digest, "recordIndex": index}
                candidate = {
                    "schemaVersion": SCHEMA_VERSION,
                    "id": message_id,
                    "utc": stamp.isoformat(),
                    "local": stamp.astimezone(local_zone).isoformat(),
                    "guildId": guild_id,
                    "channelId": channel_id,
                    "channelName": channel.get("name"),
                    "authorId": str(author.get("id")),
                    "author": author.get("name"),
                    "text": message.get("content") or "",
                    "edited": message.get("timestampEdited"),
                    "discordUrl": direct_url(guild_id, channel_id, message_id),
                    "tier": tier,
                    "tierBasis": "explicit anchor/counterevidence" if tier == 1 else "keyword" if tier == 2 else "candidate context" if tier == 3 else "complete scope",
                    "humanReviewed": False,
                    "approvedPublic": False,
                    "sourceObservations": [source],
                    "alternateVersions": [],
                    "_contentKey": content_key(message),
                }
                current = observations.get(message_id)
                if current is None:
                    observations[message_id] = candidate
                else:
                    current["tier"] = min(current["tier"], tier)
                    current["sourceObservations"].append(source)
                    if candidate["_contentKey"] != current["_contentKey"]:
                        current["alternateVersions"].append({
                            "text": candidate["text"], "edited": candidate["edited"], "source": source
                        })
        except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
            errors.append({"path": str(path), "sha256": digest, "error": type(exc).__name__, "detail": str(exc)})
    ordered = sorted(observations.values(), key=lambda row: (parse_time(row["utc"]), int(row["id"])))
    ledger = root / "ledger" / "messages.jsonl"
    ledger.parent.mkdir(parents=True, exist_ok=True)
    with ledger.open("w", encoding="utf-8") as handle:
        for index, row in enumerate(ordered, 1):
            row["chronologyIndex"] = index
            row.pop("_contentKey", None)
            handle.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
    receipt = {
        "schemaVersion": SCHEMA_VERSION,
        "completedAt": datetime.now(timezone.utc).isoformat(),
        "caseConfigSha256": hashlib.sha256((root / "case.json").read_bytes()).hexdigest(),
        "directivesSha256": hashlib.sha256((root / "directives.jsonl").read_bytes()).hexdigest(),
        "filesDiscovered": len(files), "filesParsed": len(parsed_files), "filesFailed": len(errors),
        "sourceFiles": parsed_files, "errors": errors, "uniqueMessages": len(ordered),
        "tierCounts": dict(Counter(str(row["tier"]) for row in ordered)),
        "machineTiered": len(ordered), "humanReviewed": 0, "approvedPublic": 0,
        "firstMessageId": ordered[0]["id"] if ordered else None,
        "lastMessageId": ordered[-1]["id"] if ordered else None,
        "ledgerSha256": hashlib.sha256(ledger.read_bytes()).hexdigest(),
    }
    atomic_write(root / "runs" / "latest-ingest.json", json_bytes(receipt))
    print(json.dumps({key: receipt[key] for key in ("uniqueMessages", "tierCounts", "filesParsed", "filesFailed")}, indent=2))


def read_ledger(root: Path) -> list[dict]:
    path = root / "ledger" / "messages.jsonl"
    if not path.is_file():
        raise SystemExit(f"missing ledger: {path}")
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def cmd_export_slides(args: argparse.Namespace) -> None:
    root = Path(args.case).resolve()
    load_case(root)
    rows = [row for row in read_ledger(root) if int(row["tier"]) <= args.max_tier]
    slides = [{
        "slideId": f"message:{row['channelId']}:{row['id']}",
        "order": index,
        "cardType": "message",
        "messageId": row["id"],
        "timestamp": row["local"],
        "author": row["author"],
        "text": row["text"],
        "tier": row["tier"],
        "discordUrl": row["discordUrl"],
        "reviewState": "pending",
        "releaseState": "private",
    } for index, row in enumerate(rows, 1)]
    manifest = {
        "schemaVersion": SCHEMA_VERSION,
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "oneMessagePerSlide": True,
        "maxTier": args.max_tier,
        "slides": slides,
    }
    atomic_write(root / "editions" / "private" / "slides.json", json_bytes(manifest))
    print(len(slides))


def cmd_verify(args: argparse.Namespace) -> None:
    root = Path(args.case).resolve()
    case = load_case(root)
    rows = read_ledger(root)
    ids = [row["id"] for row in rows]
    times = [parse_time(row["utc"]) for row in rows]
    failures: list[str] = []
    if len(ids) != len(set(ids)):
        failures.append("duplicate logical message IDs")
    if times != sorted(times):
        failures.append("chronology is not monotonic")
    if any(row.get("tier") not in {1, 2, 3, 4} for row in rows):
        failures.append("unassigned or invalid tier")
    if any(not row.get("sourceObservations") for row in rows):
        failures.append("message without source observation")
    slides_path = root / "editions" / "private" / "slides.json"
    if slides_path.is_file():
        slides = json.loads(slides_path.read_text(encoding="utf-8"))["slides"]
        slide_ids = [slide["messageId"] for slide in slides]
        if len(slide_ids) != len(set(slide_ids)):
            failures.append("duplicate message slide")
        if any(slide.get("cardType") != "message" for slide in slides):
            failures.append("non-message card in message slide array")
        if not set(slide_ids).issubset(ids):
            failures.append("slide points outside ledger")
    result = {"ok": not failures, "messages": len(rows), "first": ids[0] if ids else None,
              "last": ids[-1] if ids else None, "failures": failures,
              "scope": {"from": case["from"], "through": case["through"]}}
    print(json.dumps(result, indent=2))
    if failures:
        raise SystemExit(1)


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="evidence-chronicle")
    commands = root.add_subparsers(dest="command", required=True)
    init = commands.add_parser("init", help="create a private case")
    init.add_argument("case")
    init.add_argument("--owner-id", required=True)
    init.add_argument("--timezone", default="UTC")
    init.add_argument("--from", dest="begin", required=True)
    init.add_argument("--through", required=True)
    init.set_defaults(func=cmd_init)
    directive = commands.add_parser("directive", help="append an active directive")
    directive.add_argument("case")
    directive.add_argument("text")
    directive.set_defaults(func=cmd_directive)
    ingest = commands.add_parser("ingest", help="build the private message ledger")
    ingest.add_argument("case")
    ingest.add_argument("inputs", nargs="+")
    ingest.add_argument("--keyword", action="append", default=[])
    ingest.set_defaults(func=cmd_ingest)
    slides = commands.add_parser("export-slides", help="export one private slide per selected message")
    slides.add_argument("case")
    slides.add_argument("--max-tier", type=int, choices=(1, 2, 3, 4), default=2)
    slides.set_defaults(func=cmd_export_slides)
    verify = commands.add_parser("verify", help="verify chronology and slide integrity")
    verify.add_argument("case")
    verify.set_defaults(func=cmd_verify)
    return root


def main() -> None:
    args = parser().parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
