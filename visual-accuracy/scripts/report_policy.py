"""Weighted quality scoring and acceptance rules."""

from decimal import Decimal, ROUND_HALF_UP

CATEGORIES = ("anatomy", "geometry", "perspective", "physics", "lighting", "consistency")
SEVERITIES = ("CRITICAL", "MAJOR", "MINOR", "INFO")
MISSING_SCORES = ("NOT_APPLICABLE", "NOT_VERIFIED")
CONFIDENCE_LEVELS = ("low", "medium", "high")
STOP_REASONS = ("completed", "review_only", "limit", "budget", "tool_unavailable", "no_improvement")
STATUSES = ("PASSED", "PASSED_WITH_WARNINGS", "NEEDS_CORRECTION", "FAILED", "UNVERIFIED", "BLOCKED")


def weighted_score(scores, weights):
    measured = [category for category in CATEGORIES if scores[category] not in MISSING_SCORES]
    if not measured:
        return None
    numerator = sum(Decimal(str(scores[key])) * Decimal(str(weights[key])) for key in measured)
    denominator = sum(Decimal(str(weights[key])) for key in measured)
    return float((numerator / denominator).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def expected_status(report, profile, overall):
    checks = {item["status"] for item in report["critical_checks"]}
    material_issues = [item for item in report["issues"] if item["severity"] != "INFO"]
    has_unresolved_severity = any(
        item["severity"] not in profile["allowed_severities"] and item["finding"] == "LIKELY"
        for item in material_issues
    )
    has_blocking_defect = "FAILED" in checks or any(
        item["severity"] not in profile["allowed_severities"] and item["finding"] == "CONFIRMED"
        for item in material_issues
    )
    stop_reason = report["stop_reason"]
    missing_required_evidence = "NOT_VERIFIED" in checks or has_unresolved_severity
    if not report["visual_inspected"] or overall is None:
        return "BLOCKED" if stop_reason == "tool_unavailable" else "UNVERIFIED"
    if has_blocking_defect:
        return nonpassing_status(stop_reason)
    if missing_required_evidence:
        return "BLOCKED" if stop_reason == "tool_unavailable" else "UNVERIFIED"
    if overall < profile["target_score"]:
        return nonpassing_status(stop_reason)
    # Tentative material findings still need a warning on an otherwise acceptable image.
    if material_issues or "NOT_VERIFIED" in report["scores"].values():
        return "PASSED_WITH_WARNINGS"
    return "PASSED"


def nonpassing_status(stop_reason):
    if stop_reason == "tool_unavailable":
        return "BLOCKED"
    if stop_reason in ("limit", "budget", "no_improvement"):
        return "FAILED"
    return "NEEDS_CORRECTION"
