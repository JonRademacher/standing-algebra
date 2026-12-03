"""CLI: analyze a JSON workflow or verify an exported report."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .engine import AnalysisError, analyze, verify_report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="boundary-ledger")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("analyze", help="analyze a workflow JSON file")
    run.add_argument("workflow")
    run.add_argument("--output", "-o", help="write report JSON to this path (stdout if omitted)")
    verify = sub.add_parser("verify", help="verify a report's deterministic digest")
    verify.add_argument("report")
    args = parser.parse_args(argv)
    try:
        raw = json.loads(Path(args.workflow if args.command == "analyze" else args.report).read_text(encoding="utf-8"))
        if args.command == "verify":
            ok, message = verify_report(raw)
            print(message, file=sys.stdout if ok else sys.stderr)
            return 0 if ok else 1
        report = analyze(raw)
        rendered = json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
        if args.output:
            Path(args.output).write_text(rendered, encoding="utf-8")
        else:
            print(rendered, end="")
        return 0
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, AnalysisError, ValueError) as error:
        print(f"boundary-ledger: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
