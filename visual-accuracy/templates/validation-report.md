# JSON report contract

The report describes the selected candidate. Keep the attempt history in delivery notes when relevant. Each critical requirement from the visual specification needs an entry with evidence. Use an empty array only when there are no critical requirements. Record a failed known check as `FAILED` and an obscured or unsupported check as `NOT_VERIFIED`. The CLI validates the report's fields and policy. Evidence still requires inspection.

```json
{
  "asset": "mug-v2.png",
  "profile": "balanced",
  "status": "PASSED_WITH_WARNINGS",
  "overall_score": 93.47,
  "confidence": "high",
  "visual_inspected": true,
  "scores": {
    "anatomy": "NOT_APPLICABLE",
    "geometry": 96,
    "perspective": 92,
    "physics": 92,
    "lighting": 91,
    "consistency": 94
  },
  "critical_checks": [
    {
      "id": "HANDLE",
      "requirement": "One complete right-side handle",
      "status": "VERIFIED",
      "evidence": "The continuous loop meets the mug at two visible joins"
    }
  ],
  "issues": [
    {
      "id": "VA-001",
      "category": "lighting",
      "severity": "MINOR",
      "location": "bottom right",
      "description": "Small highlight jump on the lower handle",
      "evidence": "A short bright patch interrupts the gradient at the lower join",
      "finding": "CONFIRMED",
      "confidence": "high",
      "correction": "Smooth only the short highlight transition if required"
    }
  ],
  "iterations": 1,
  "stop_reason": "completed",
  "generator": "imagegen"
}
```

- Score keys are required. Numeric scores are `0–100`. Omit `NOT_APPLICABLE` weights from the denominator. If any relevant score is `NOT_VERIFIED`, normalize by the weight of the measured categories and treat the result as provisional. If no scores are measured, use `null`. Round half up to two decimals. The weighted score is a review estimate.
- Evidence kinds are `CONFIRMED`, `LIKELY`, and `OBSERVATION`. `OBSERVATION` and `INFO` pair together. Set `generator` to `null` when unknown or unused. Report the count of attempted correction calls, with an optional `correction_limit` when the user overrides the profile default.
- Use `PASSED` for accepted reports without outstanding defects or unverified categories. Use `PASSED_WITH_WARNINGS` when the result qualifies but there are permitted findings or a noncritical verification gap. Confirmed severity must meet the profile. A likely defect at a severity the profile excludes blocks acceptance through the missing-evidence rule.
- With insufficient visual evidence or an unresolved critical check, use `UNVERIFIED` or `BLOCKED` for an unavailable required tool. When an inspected image has a known blocking defect, use `NEEDS_CORRECTION` while actionable or under `review_only`, `FAILED` after `limit`, `budget`, or `no_improvement`, and `BLOCKED` for `tool_unavailable`. The same routing applies below the target score. Use `completed` for a completed workflow, with any observed limitations still recorded.
- In `validate` mode, return the report in chat or stdout. For optional report saving in other modes use a fresh path. `validate_report.py` accepts a UTF-8 file or `-` for stdin and prints computed status, numeric score and an explicit provisional flag if structure is valid.
