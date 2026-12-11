"""Validate report and profile fields before computing quality policy."""

import math

from report_policy import (
    CATEGORIES, CONFIDENCE_LEVELS, MISSING_SCORES, SEVERITIES, STATUSES, STOP_REASONS,
)

ISSUE_FIELDS = ("id", "location", "description", "evidence", "correction")
FINDINGS = ("CONFIRMED", "LIKELY", "OBSERVATION")
CRITICAL_STATES = ("VERIFIED", "FAILED", "NOT_VERIFIED")


def text_field(value):
    return isinstance(value, str) and bool(value.strip())


def score_number(value):
    if type(value) is int:
        return 0 <= value <= 100
    return type(value) is float and math.isfinite(value) and 0 <= value <= 100


def valid_score(value):
    return value in MISSING_SCORES or score_number(value)


def count(value):
    return type(value) is int and value >= 0


def check_fields(item, prefix, fields, enums, issues):
    for field in fields:
        if not text_field(item.get(field)):
            issues.append(f"{prefix}.{field} must be a nonempty string")
    for field, allowed in enums.items():
        if item.get(field) not in allowed:
            issues.append(f"{prefix}.{field} must be one of {', '.join(allowed)}")


def check_entries(report, field, fields, enums, issues):
    entries = report.get(field)
    if not isinstance(entries, list):
        issues.append(f"{field} must be a list")
        return
    ids = set()
    for index, entry in enumerate(entries):
        prefix = f"{field}[{index}]"
        if not isinstance(entry, dict):
            issues.append(f"{prefix} must be an object")
            continue
        check_fields(entry, prefix, fields, enums, issues)
        identifier = entry.get("id")
        if text_field(identifier):
            if identifier in ids:
                issues.append(f"{prefix}.id duplicates {identifier}")
            ids.add(identifier)
        if field == "issues":
            if (entry.get("finding") == "OBSERVATION") != (entry.get("severity") == "INFO"):
                issues.append(f"{prefix} must pair OBSERVATION with INFO")


def check_report(report, profiles):
    if not isinstance(report, dict):
        return ["Report must be a JSON object"]
    issues = []
    check_fields(report, "report", ("asset",), {
        "profile": tuple(profiles), "status": STATUSES, "confidence": CONFIDENCE_LEVELS,
        "stop_reason": STOP_REASONS,
    }, issues)
    if "generator" not in report or not (report["generator"] is None or text_field(report["generator"])):
        issues.append("generator must be null or a nonempty string")
    if type(report.get("visual_inspected")) is not bool:
        issues.append("visual_inspected must be boolean")
    if "overall_score" not in report or (
        report["overall_score"] is not None and not score_number(report["overall_score"])
    ):
        issues.append("overall_score must be null or a number from 0 to 100")
    if not count(report.get("iterations")):
        issues.append("iterations must be a nonnegative integer")
    if "correction_limit" in report and not count(report["correction_limit"]):
        issues.append("correction_limit must be a nonnegative integer")
    scores = report.get("scores")
    if not isinstance(scores, dict) or set(scores) != set(CATEGORIES):
        issues.append(f"scores must contain exactly these keys: {', '.join(CATEGORIES)}")
    else:
        for key in CATEGORIES:
            if not valid_score(scores[key]):
                issues.append(f"scores.{key} must be numeric, NOT_APPLICABLE, or NOT_VERIFIED")
    check_entries(report, "critical_checks", ("id", "requirement", "evidence"), {
        "status": CRITICAL_STATES,
    }, issues)
    check_entries(report, "issues", ISSUE_FIELDS, {
        "category": CATEGORIES, "severity": SEVERITIES,
        "confidence": CONFIDENCE_LEVELS, "finding": FINDINGS,
    }, issues)
    return issues


def valid_profile(profile):
    if not isinstance(profile, dict):
        return False
    allowed = profile.get("allowed_severities")
    return (
        score_number(profile.get("target_score")) and count(profile.get("max_corrections"))
        and isinstance(allowed, list) and "INFO" in allowed
        and all(item in ("MAJOR", "MINOR", "INFO") for item in allowed)
    )


def valid_configuration(config):
    if not isinstance(config, dict):
        return False
    weights = config.get("weights")
    profiles = config.get("profiles")
    return (
        isinstance(weights, dict) and set(weights) == set(CATEGORIES)
        and all(score_number(weight) and weight > 0 for weight in weights.values())
        and isinstance(profiles, dict) and bool(profiles)
        and all(text_field(name) and valid_profile(profile) for name, profile in profiles.items())
    )
