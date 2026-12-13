"""Score the labeled POC corpus against the assurance engine.

Exit code 0 means every declared discrepancy was detected, nothing was
invented, every amount outcome matched its label and every amount
invariant held. Any other result prints the mismatches and exits 1.
"""

import json
import sys
from pathlib import Path

project_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(project_root / "apps" / "api"))

from app.poc_corpus import build_corpus  # noqa: E402
from app.poc_eval import evaluate  # noqa: E402


def main() -> int:
    report = evaluate(build_corpus()).as_dict()

    header = f"{'rule':6} {'expected':>8} {'found':>6} {'tp':>4} {'fp':>4} {'fn':>4} {'precision':>9} {'recall':>7}"
    print(header)
    for code, metric in report["rules"].items():
        print(
            f"{code:6} {metric['expected']:>8} {metric['found']:>6} "
            f"{metric['true_positive']:>4} {metric['false_positive']:>4} "
            f"{metric['false_negative']:>4} {metric['precision']:>9} "
            f"{metric['recall']:>7}"
        )

    outcomes = report["outcomes"]
    candidates = report["duplicate_candidates"]
    print(
        f"\nscenarios {report['scenario_count']}, exact rule match "
        f"{report['exact_match']}, outcome accuracy {outcomes['accuracy']} "
        f"({outcomes['correct']}/{outcomes['checked']})"
    )
    print(
        f"duplicate candidates expected {candidates['expected']}, "
        f"found {candidates['found']}, tp {candidates['true_positive']}, "
        f"fp {candidates['false_positive']}, fn {candidates['false_negative']}"
    )
    for group in ("invariant_violations", "amount_violations", "rule_mismatches", "outcome_mismatches"):
        for entry in report[group]:
            print(f"{group}: {entry}")

    destination = project_root / "docs" / "research" / "poc-corpus-report.json"
    destination.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(f"\nreport written to {destination}")
    print("PASS" if report["passing"] else "FAIL")
    return 0 if report["passing"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
