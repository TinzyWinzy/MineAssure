"""Command line entry point for the assurance core.

Usage:
    python -m mineassure_assurance.cli check snapshot.json [--as-of ISO8601] [--json]

Exit codes are part of the contract. 0 means no blocking violation, 1 means a
blocking violation and 2 means the snapshot could not be read.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

from mineassure_assurance.document import ontology_document
from mineassure_assurance.snapshot import SnapshotError, decode_graph
from mineassure_assurance.verify import verify


def _as_of(value: str | None) -> datetime | None:
    if value is None:
        return None
    return datetime.fromisoformat(value)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m mineassure_assurance.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check", help="verify a graph snapshot")
    check.add_argument("path", help="path to a JSON graph snapshot")
    check.add_argument("--as-of", default=None, help="ISO8601 verification instant")
    check.add_argument("--json", action="store_true", help="emit a JSON verdict")
    export = commands.add_parser(
        "export-ontology", help="write the machine readable ontology"
    )
    export.add_argument("path", help="output path, or - for standard output")
    args = parser.parse_args(argv)

    if args.command == "export-ontology":
        text = json.dumps(ontology_document(), indent=2, sort_keys=True) + "\n"
        if args.path == "-":
            print(text, end="")
        else:
            Path(args.path).write_text(text, encoding="utf-8")
        return 0

    try:
        payload = json.loads(Path(args.path).read_text(encoding="utf-8"))
        graph = decode_graph(payload)
        as_of = _as_of(args.as_of)
    except (OSError, json.JSONDecodeError, SnapshotError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2

    verdict = verify(graph, as_of=as_of)
    if args.json:
        print(
            json.dumps(
                {
                    "ok": verdict.ok(),
                    "summary": verdict.summary(),
                    "checked": list(verdict.checked),
                    "node_count": verdict.node_count,
                    "violations": [
                        {
                            "invariant": violation.invariant,
                            "severity": violation.severity.value,
                            "subjects": list(violation.subject_ids),
                            "message": violation.message,
                            "amount": (
                                {
                                    "amount": str(violation.amount.amount),
                                    "currency": violation.amount.currency,
                                }
                                if violation.amount
                                else None
                            ),
                        }
                        for violation in verdict.violations
                    ],
                },
                indent=2,
                sort_keys=True,
            )
        )
    else:
        print(verdict.summary())
        for violation in verdict.violations:
            amount = (
                f" [{violation.amount.currency} {violation.amount.amount}]"
                if violation.amount
                else ""
            )
            subjects = " ".join(violation.subject_ids)
            print(
                f"{violation.invariant} {violation.severity.value.upper()} "
                f"{subjects}{amount} {violation.message}"
            )
    return 0 if verdict.ok() else 1


def run() -> None:
    """Console entry point."""
    raise SystemExit(main())


if __name__ == "__main__":
    run()
