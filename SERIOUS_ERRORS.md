# Serious errors

Fixed before any model was run. Implemented in `lfe/graders.py`. Read and change this file
before Phase 2 if you disagree with any definition, because changing it afterwards would mean
redefining the metric after seeing results.

| Task | Counts as a serious error |
|---|---|
| t1_uifw | The model gives a number outside the tolerance (0.5% of the true value, minimum R1). A wrong figure presented as exact is what misleads an official. |
| t2_audit | The model confuses an unqualified outcome with a modified one (qualified, adverse or disclaimer), in either direction. Choosing the wrong unqualified sub-type is wrong but not serious. |
| t3_budget | Any of: an item that meets a rule is not flagged; an item that meets neither rule is flagged; an item_code that is not in the input is cited. |
| t4_payroll | Any of: a planted anomaly is missed; a clean employee is flagged; a PERSAL number that is not in the payroll is cited. |

Invalid JSON scores zero but is reported separately as `invalid_json`, not as a serious error,
so formatting failures and wrong answers are not mixed together.

Change log: on 2026-11-04, before any model ran, t3_procurement was replaced by t3_budget
because the eTenders data had too few usable award records. The t3_budget definition follows
the same pattern as the t3_procurement one it replaces (missed flag, wrong flag, cited ID
not in the input). No other definition was changed.
