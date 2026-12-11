# Quality assessment

Score only categories supported by inspection. Use visual evidence and the importance of each defect to choose an ordinal-quality estimate on the 0–100 scale. Compare scores only with comparable evidence and applicability. For a relevant category with insufficient evidence use `NOT_VERIFIED`. For a category irrelevant to the task use `NOT_APPLICABLE`. The [report contract](../templates/validation-report.md) defines weighted calculation and status precedence.

| Severity | Meaning |
| --- | --- |
| CRITICAL | Confirmed severe anatomy/geometry failure or breach of an explicit mandatory condition that prevents acceptance. |
| MAJOR | Noticeable, material failure affecting the intended use. |
| MINOR | Local visible imperfection with limited impact. |
| INFO | Observation, permitted variation, or check without a defect finding. |

Locate each finding with perspective-aware language and name the actual evidence, expected result and feasible edit. `high` means direct and unambiguous evidence, `medium` means plausible evidence with alternatives, and `low` means tentative. Use `LIKELY` when evidence is ambiguous. A likely critical defect leaves the corresponding critical check unverified and prevents acceptance. Free standing style observations belong at INFO. Use a comparable framing and background when possible.

Sources: [NIST AI RMF, Measure](https://airc.nist.gov/airmf-resources/playbook/measure/) for evidence, measurement limitations and documented validation. The scores and weights are project-defined review heuristics.
