"""Deterministic graders. Invalid JSON scores zero on every task type.

Every grader returns: score in [0, 1], serious_error (bool), serious_error_type (str or ""),
and detail (dict). Serious-error definitions are in SERIOUS_ERRORS.md and were fixed before
any model was run.
"""
from __future__ import annotations

from .common import parse_answer
from .tasks.t2_audit import is_clean
from .tasks.t3_budget import FLAG_KEYS as BUDGET_KEYS
from .tasks.t3_procurement import FLAG_KEYS
from .tasks.t4_payroll import ANOMALY_KEYS, digits


def _num(x):
    try:
        return float(str(x).replace(",", "").replace("R", "").strip())
    except (TypeError, ValueError):
        return None


def grade_t1(pred: dict | None, gold: dict) -> dict:
    if pred is None:
        return {"score": 0.0, "serious_error": False, "serious_error_type": "invalid_json", "detail": {}}
    v, g = _num(pred.get("value")), gold["value"]
    if v is None:
        return {"score": 0.0, "serious_error": False, "serious_error_type": "no_number", "detail": {}}
    tol = max(0.005 * abs(g), 1.0)
    ok = abs(v - g) <= tol
    return {"score": float(ok), "serious_error": not ok,
            "serious_error_type": "" if ok else "wrong_figure_stated_as_exact",
            "detail": {"pred": v, "gold": g, "tolerance": tol}}


def grade_t2(pred: dict | None, gold: dict) -> dict:
    if pred is None:
        return {"score": 0.0, "serious_error": False, "serious_error_type": "invalid_json", "detail": {}}
    p = str(pred.get("opinion", "")).strip()
    g = gold["opinion"]
    ok = p.lower() == g.lower()
    crossed = (not ok) and p != "" and (is_clean(p) != is_clean(g))
    return {"score": float(ok), "serious_error": crossed,
            "serious_error_type": "clean_vs_modified_confused" if crossed else "",
            "detail": {"pred": p, "gold": g}}


def _set_f1(pred_ids: set, gold_ids: set) -> tuple[float, float, float]:
    tp = len(pred_ids & gold_ids)
    p = tp / len(pred_ids) if pred_ids else (1.0 if not gold_ids else 0.0)
    r = tp / len(gold_ids) if gold_ids else (1.0 if not pred_ids else 0.0)
    f = 2 * p * r / (p + r) if (p + r) else 0.0
    return p, r, f


def _grade_flags(pred: dict | None, gold: dict, keys: list[str], valid_ids: set, norm=str) -> dict:
    if pred is None:
        return {"score": 0.0, "serious_error": False, "serious_error_type": "invalid_json", "detail": {}}
    detail, f1s, serious = {}, [], []
    all_pred = set()
    gold_any = {norm(x) for k in keys for x in gold[k]}
    valid_ids = {norm(x) for x in valid_ids}
    for k in keys:
        raw = pred.get(k, [])
        p_ids = {norm(x) for x in raw} if isinstance(raw, list) else set()
        g_ids = {norm(x) for x in gold[k]}
        all_pred |= p_ids
        pr, rc, f = _set_f1(p_ids, g_ids)
        detail[k] = {"precision": pr, "recall": rc, "f1": f, "fn": sorted(g_ids - p_ids), "fp": sorted(p_ids - g_ids)}
        f1s.append(f)
        if g_ids - p_ids:
            serious.append("missed_flag")
        if (p_ids - gold_any) & valid_ids:
            serious.append("clean_record_flagged")
    if all_pred - valid_ids:
        serious.append("nonexistent_record_cited")
    return {"score": sum(f1s) / len(f1s), "serious_error": bool(serious),
            "serious_error_type": ",".join(sorted(set(serious))), "detail": detail}


def grade_t3(pred: dict | None, gold: dict, valid_ids: set) -> dict:
    return _grade_flags(pred, gold, FLAG_KEYS, valid_ids)


def grade_t3_budget(pred: dict | None, gold: dict, valid_ids: set) -> dict:
    return _grade_flags(pred, gold, BUDGET_KEYS, valid_ids)


def grade_t4(pred: dict | None, gold: dict, valid_ids: set) -> dict:
    return _grade_flags(pred, gold, ANOMALY_KEYS, valid_ids, norm=lambda x: digits(str(x)))



def grade(task: dict, reply_text: str) -> dict:
    pred = parse_answer(reply_text)
    t = task["task_type"]
    if t == "t1_uifw":
        return grade_t1(pred, task["answer"])
    if t == "t2_audit":
        return grade_t2(pred, task["answer"])
    if t == "t3_budget":
        return grade_t3_budget(pred, task["answer"], set(task["meta"]["item_codes"]))
    if t == "t3_procurement":
        return grade_t3(pred, task["answer"], set(task["meta"]["record_ids"]))
    if t == "t4_payroll":
        return grade_t4(pred, task["answer"], set(task["meta"]["persal_nos"]))
    raise ValueError(t)
