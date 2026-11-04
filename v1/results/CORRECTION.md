# Correction to v1 (found 2026-11-04, after the v1 report)

In v1, 11 of GPT-5.5 3-shot's 100 t4_payroll replies were OpenAI API rate-limit errors
(HTTP 429), not model answers. The v1 code scored them as invalid JSON, so REPORT.md shows
GPT-5.5 3-shot at 96.3% overall and 89.0% on t4_payroll, with 36.7 invalid JSON per 1,000.

Excluding those 11 API errors, GPT-5.5 3-shot scored 100% on every task it answered
(289 of 300), with zero serious errors. No other model had API errors.

The v1 files are left as they were produced. From v2 on, API errors are retried, and a run
with API errors left after the retries writes nothing and stops, so an API error can never be
scored as a wrong answer (`lfe/run_eval.py`).
