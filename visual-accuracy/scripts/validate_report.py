"""Validate the structure, scoring and acceptance status of a visual report."""

import argparse
import sys
from decimal import Decimal
from pathlib import Path

if __name__ == "__main__":
    sys.dont_write_bytecode = True

from cli_support import InputError, main, parse_json
from report_policy import expected_status, weighted_score
from report_structure import check_report, score_number, valid_configuration

PROFILE_PATH = Path(__file__).resolve().parents[1] / "config" / "quality-profiles.json"


def policy_issues(report, profile, overall, expected):
    issues = []
    numeric_scores = any(score_number(value) for value in report["scores"].values())
    if not report["visual_inspected"] and numeric_scores:
        issues.append("Numeric category scores require actual visual inspection")
    if not report["visual_inspected"] and any(
        item["status"] == "VERIFIED" for item in report["critical_checks"]
    ):
        issues.append("Verified critical checks require actual visual inspection")
    limit = report.get("correction_limit", profile["max_corrections"])
    if report["iterations"] > limit:
        issues.append(f"iterations exceeds the correction limit of {limit}")
    if report["stop_reason"] == "limit" and report["iterations"] != limit:
        issues.append("stop_reason limit requires reaching the correction limit")
    actual = report["overall_score"]
    if (actual is None) != (overall is None) or (
        actual is not None and overall is not None and Decimal(str(actual)) != Decimal(str(overall))
    ):
        issues.append(f"overall_score should be {overall}")
    if report["status"] != expected:
        issues.append(f"status should be {expected}")
    return issues


def check(args):
    config = parse_json(PROFILE_PATH.read_text(encoding="utf-8"))
    if not valid_configuration(config):
        raise InputError("Quality profile configuration is invalid")
    source = sys.stdin.read() if args.report == "-" else Path(args.report).read_text(encoding="utf-8-sig")
    report = parse_json(source)
    issues = check_report(report, config["profiles"])
    if issues:
        return {"ok": False, "issues": issues}
    profile = config["profiles"][report["profile"]]
    overall = weighted_score(report["scores"], config["weights"])
    expected = expected_status(report, profile, overall)
    issues = policy_issues(report, profile, overall, expected)
    return {
        "ok": not issues, "computed_overall_score": overall,
        "provisional_score": overall is not None and "NOT_VERIFIED" in report["scores"].values(),
        "expected_status": expected, "issues": issues,
    }


def parser():
    flags = argparse.ArgumentParser(description=__doc__)
    flags.add_argument("report", help="UTF-8 report path or '-' for stdin")
    return flags


if __name__ == "__main__":
    main(check, parser())
