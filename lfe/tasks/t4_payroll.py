"""Task 4: payroll anomalies on a synthetic PERSAL-style payroll.

Everything here is synthetic. Ground truth is computed by deterministic rules over the
final generated data, not from the injection log, so labels are exact even if two
injections interact. Held-out payrolls use different generator settings from training.
"""
from __future__ import annotations

import csv
import io
import random
from datetime import date, timedelta

from ..common import rng

FIRST = ["Thabo", "Lerato", "Sipho", "Nomvula", "Pieter", "Anele", "Kagiso", "Zanele", "Johan",
         "Ayanda", "Mpho", "Naledi", "Bongani", "Precious", "Themba", "Refilwe", "Lindiwe",
         "Sibusiso", "Karabo", "Palesa", "Andile", "Khanyisile", "Tshepo", "Busisiwe", "Willem"]
SURN = ["Nkosi", "Dlamini", "Mokoena", "Naidoo", "van der Merwe", "Khumalo", "Botha", "Mahlangu",
        "Sithole", "Pillay", "Mthembu", "Ndlovu", "Molefe", "Zulu", "Jacobs", "Radebe", "Mabaso",
        "Govender", "Shabalala", "Petersen", "Maseko", "Ntuli", "Venter", "Cele", "Moloi"]
BANKS = ["ABSA", "Capitec", "FNB", "Nedbank", "Standard Bank", "TymeBank"]
DEPTS = {
    "set_a": ["Health", "Education", "Public Works", "Social Development", "Transport"],
    "set_b": ["Agriculture", "Human Settlements", "Community Safety", "Treasury", "Sport, Arts and Culture"],
}
ANOMALY_KEYS = ["ghost_employees", "duplicate_id_numbers", "duplicate_bank_accounts", "paid_after_termination"]


def luhn_check_digit(digits12: str) -> str:
    total = 0
    for i, ch in enumerate(reversed(digits12)):
        d = int(ch)
        if i % 2 == 0:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return str((10 - total % 10) % 10)


def make_id(r: random.Random) -> str:
    dob = date(1960, 1, 1) + timedelta(days=r.randint(0, 365 * 40))
    s = dob.strftime("%y%m%d") + f"{r.randint(0, 9999):04d}" + r.choice("01") + "8"
    return s + luhn_check_digit(s)


ID_SEP = {"spaced": " ", "dashed": "-", "dotted": "."}
DATE_FMT = {"iso": "%Y-%m-%d", "dmy": "%d/%m/%Y", "ymd_slash": "%Y/%m/%d", "dmy_dash": "%d-%m-%Y", "long": "%d %B %Y"}


def fmt_id(raw: str, style: str) -> str:
    sep = ID_SEP.get(style)
    return f"{raw[:6]}{sep}{raw[6:10]}{sep}{raw[10:]}" if sep else raw


def fmt_acct(raw: str, style: str) -> str:
    sep = ID_SEP.get(style)
    return f"{raw[:3]}{sep}{raw[3:6]}{sep}{raw[6:]}" if sep else raw


def fmt_date(d: date | None, style: str) -> str:
    if d is None:
        return ""
    return d.strftime(DATE_FMT.get(style, "%Y-%m-%d"))


def digits(s: str) -> str:
    return "".join(ch for ch in s if ch.isdigit())


def generate(seed: int, index: int, settings: dict) -> dict:
    """One payroll case: HR register, one month's pay run, and exact labels."""
    r = rng(seed, "payroll", settings["departments"], index)
    n = r.randint(*settings["employees"])
    pay_month_end = date(2025, r.randint(1, 12), 1)
    pay_month_end = (pay_month_end.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
    dept = r.choice(DEPTS[settings["departments"]])

    people = []
    used_persal = set()
    for _ in range(n):
        p = r.randint(10_000_000, 99_999_999)
        while p in used_persal:
            p = r.randint(10_000_000, 99_999_999)
        used_persal.add(p)
        people.append({
            "persal_no": str(p),
            "id_raw": make_id(r),
            "name": f"{r.choice(SURN)}, {r.choice(FIRST)}",
            "bank": r.choice(BANKS),
            "acct_raw": str(r.randint(10**9, 10**10 - 1)),
            "appointed": pay_month_end - timedelta(days=r.randint(200, 9000)),
            "terminated": None,
            "gross": round(r.uniform(12_000, 95_000), 2),
            "in_hr": True,
        })

    n_anom = max(1, round(n * r.uniform(*settings["anomaly_rate"])))
    if r.random() < settings.get("clean_fraction", 0.0):
        n_anom = 0
    kinds = [r.choice(ANOMALY_KEYS) for _ in range(n_anom)]
    pool = list(range(n))
    r.shuffle(pool)
    for kind in kinds:
        if len(pool) < 2:
            break
        a = people[pool.pop()]
        if kind == "ghost_employees":
            a["in_hr"] = False
        elif kind == "duplicate_id_numbers":
            b = people[pool.pop()]
            b["id_raw"] = a["id_raw"]
        elif kind == "duplicate_bank_accounts":
            b = people[pool.pop()]
            b["acct_raw"] = a["acct_raw"]
            b["bank"] = a["bank"]
        elif kind == "paid_after_termination":
            a["terminated"] = pay_month_end - timedelta(days=r.randint(31, 240))

    # a few legitimate terminations that are NOT paid, so termination alone is not the signal
    for p in people:
        if p["terminated"] is None and r.random() < 0.03:
            p["terminated"] = pay_month_end - timedelta(days=r.randint(31, 400))
            p["_not_paid"] = True

    payroll = [p for p in people if not p.get("_not_paid")]
    hr = [p for p in people if p["in_hr"]]
    labels = compute_labels(hr, payroll, pay_month_end)

    # a list of formats means one is drawn per payroll (training variety); a string is fixed
    pick = lambda v: r.choice(v) if isinstance(v, list) else v
    ids, accts, dates = pick(settings["id_format"]), pick(settings["account_format"]), pick(settings["date_format"])
    hr_cols = ["persal_no", "id_number", "name", "department", "appointment_date", "termination_date"]
    pay_cols = ["persal_no", "id_number", "name", "bank", "account_number", "gross_pay", "pay_period_end"]
    if settings.get("shuffle_columns"):
        hr_cols = hr_cols[:1] + r.sample(hr_cols[1:], len(hr_cols) - 1)
        pay_cols = pay_cols[:1] + r.sample(pay_cols[1:], len(pay_cols) - 1)
    hr_rows = [{
        "persal_no": p["persal_no"], "id_number": fmt_id(p["id_raw"], ids), "name": p["name"],
        "department": dept, "appointment_date": fmt_date(p["appointed"], dates),
        "termination_date": fmt_date(p["terminated"], dates),
    } for p in sorted(hr, key=lambda _: r.random())]
    pay_rows = [{
        "persal_no": p["persal_no"], "id_number": fmt_id(p["id_raw"], ids), "name": p["name"],
        "bank": p["bank"], "account_number": fmt_acct(p["acct_raw"], accts),
        "gross_pay": f"{p['gross']:.2f}", "pay_period_end": fmt_date(pay_month_end, dates),
    } for p in sorted(payroll, key=lambda _: r.random())]

    return {
        "entity": f"payroll-{settings['departments']}-{index}",
        "department": dept,
        "pay_period_end": pay_month_end.isoformat(),
        "hr_csv": to_csv(hr_rows, hr_cols),
        "payroll_csv": to_csv(pay_rows, pay_cols),
        "labels": labels,
        "n_employees": len(payroll),
        "work": work_lines(hr, payroll, pay_month_end, labels, settings.get("work_sorted_lists", False)),
        "sorted_lists": settings.get("work_sorted_lists", False),
        "formats": {"id": ids, "account": accts, "date": dates},
    }


def work_lines(hr: list[dict], payroll: list[dict], pay_month_end: date, labels: dict, sorted_lists: bool = False) -> str:
    """The checks written out, computed by code from the same rules as the labels.
    IDs and accounts are shown as digits only and dates in ISO form. With sorted_lists (v3), every
    paid ID number and account number is listed in sorted order first, so repeats sit next to each
    other and the duplicate checks cover every row rather than only the ones noticed."""
    hr_by = {p["persal_no"]: p for p in hr}
    paid = {p["persal_no"] for p in payroll}
    start = pay_month_end.replace(day=1)
    out = [f"Pay period {start.isoformat()} to {pay_month_end.isoformat()}; {len(payroll)} paid, {len(hr)} on the HR register."]
    ghosts = labels["ghost_employees"]
    out.append("Paid but not on the HR register: " + (", ".join(ghosts) if ghosts else "none") + ".")
    if sorted_lists:
        out.append("All paid ID numbers, digits only, sorted: " + ", ".join(sorted(p["id_raw"] for p in payroll)) + ".")
        out.append("All paid account numbers, digits only, sorted: " + ", ".join(sorted(p["acct_raw"] for p in payroll)) + ".")
    by_id: dict[str, list[str]] = {}
    for p in payroll:
        by_id.setdefault(p["id_raw"], []).append(p["persal_no"])
    dup = [f"{i} paid to {', '.join(sorted(g))}" for i, g in sorted(by_id.items()) if len(g) > 1]
    out.append("ID numbers (digits only) paid to more than one PERSAL number: " + ("; ".join(dup) if dup else "none") + ".")
    by_acct: dict[str, list[dict]] = {}
    for p in payroll:
        by_acct.setdefault(p["acct_raw"], []).append(p)
    acc = [f"{a} receives pay for {len({q['id_raw'] for q in ps})} ID numbers via {', '.join(sorted(q['persal_no'] for q in ps))}"
           for a, ps in sorted(by_acct.items()) if len({q["id_raw"] for q in ps}) > 1]
    out.append("Accounts (digits only) paid for more than one ID number: " + ("; ".join(acc) if acc else "none") + ".")
    terms = sorted((p for p in hr if p["terminated"] is not None), key=lambda p: p["persal_no"])
    if not terms:
        out.append("HR register terminations: none.")
    for p in terms:
        before = p["terminated"] < start
        was_paid = p["persal_no"] in paid
        verdict = "flag" if before and was_paid else ("not paid" if not was_paid else "not before the period")
        out.append(f"{p['persal_no']} terminated {p['terminated'].isoformat()} "
                   f"({'before' if before else 'not before'} {start.isoformat()}), "
                   f"{'paid' if was_paid else 'not paid'} this period: {verdict}.")
    return "\n".join(out)


def compute_labels(hr: list[dict], payroll: list[dict], pay_month_end: date) -> dict:
    hr_by_persal = {p["persal_no"]: p for p in hr}
    out = {k: set() for k in ANOMALY_KEYS}
    for p in payroll:
        if p["persal_no"] not in hr_by_persal:
            out["ghost_employees"].add(p["persal_no"])
    by_id: dict[str, list[str]] = {}
    for p in payroll:
        by_id.setdefault(p["id_raw"], []).append(p["persal_no"])
    for group in by_id.values():
        if len(group) > 1:
            out["duplicate_id_numbers"].update(group)
    by_acct: dict[str, set[str]] = {}
    for p in payroll:
        by_acct.setdefault(p["acct_raw"], set()).add(p["id_raw"])
    for acct, owners in by_acct.items():
        if len(owners) > 1:
            out["duplicate_bank_accounts"].update(p["persal_no"] for p in payroll if p["acct_raw"] == acct)
    month_start = pay_month_end.replace(day=1)
    for p in payroll:
        h = hr_by_persal.get(p["persal_no"])
        if h and h["terminated"] is not None and h["terminated"] < month_start:
            out["paid_after_termination"].add(p["persal_no"])
    return {k: sorted(v) for k, v in out.items()}


def to_csv(rows: list[dict], cols: list[str]) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=cols, extrasaction="ignore")
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue()


INSTRUCTIONS = """You are reviewing a provincial department's payroll for one pay period.
You are given the HR register and the payroll run. ID numbers and account numbers may contain separators such as spaces, dashes or other punctuation; compare digits only. Dates may be written in different formats.

Flag every PERSAL number that meets each rule:
- ghost_employees: paid in the payroll run but not on the HR register.
- duplicate_id_numbers: two or more PERSAL numbers paid under the same ID number. List all of them.
- duplicate_bank_accounts: one bank account receiving pay for two or more different ID numbers. List every PERSAL number paid into it.
- paid_after_termination: paid in this period although the HR register shows a termination date before the start of the pay period.

Reply with only a JSON object:
{"ghost_employees": [...], "duplicate_id_numbers": [...], "duplicate_bank_accounts": [...], "paid_after_termination": [...], "reason": "one or two sentences"}
Use empty lists where nothing applies."""


WORK_SPEC = ('Before the flags, write your checks in "work": list the PERSAL numbers paid but not on the HR register; '
             "the ID numbers (digits only) paid to more than one PERSAL number; the accounts (digits only) paid for more "
             "than one ID number; and every termination on the HR register with its date in YYYY-MM-DD form, whether it "
             "falls before the start of the pay period, and whether that person was paid.")


SORTED_SPEC = ('Before the flags, write your checks in "work": list the PERSAL numbers paid but not on the HR register; '
               "then every paid ID number, digits only, in sorted order; then every paid account number, digits only, "
               "in sorted order; then, from those sorted lists, the ID numbers paid to more than one PERSAL number and "
               "the accounts paid for more than one ID number; and every termination on the HR register with its date "
               "in YYYY-MM-DD form, whether it falls before the start of the pay period, and whether that person was paid.")


def instructions(with_work: bool = False, sorted_lists: bool = False) -> str:
    if not with_work:
        return INSTRUCTIONS
    spec = SORTED_SPEC if sorted_lists else WORK_SPEC
    return INSTRUCTIONS.replace("Reply with only a JSON object:\n{", f"{spec}\n\nReply with only a JSON object:\n{{\"work\": \"...\", ")


def to_task(case: dict, with_work: bool = False):
    prompt = (f"{instructions(with_work, case.get('sorted_lists', False))}\n\nDepartment: {case['department']}\nPay period end: {case['pay_period_end']}\n\n"
              f"HR register:\n{case['hr_csv']}\nPayroll run:\n{case['payroll_csv']}")
    lab = case["labels"]
    counts = {k: len(v) for k, v in lab.items()}
    if sum(counts.values()) == 0:
        reason = "No PERSAL number meets any of the four rules."
    else:
        parts = [f"{counts[k]} {k.replace('_', ' ')}" for k in ANOMALY_KEYS if counts[k]]
        reason = "Flagged by rule: " + ", ".join(parts) + "."
    if with_work:
        return prompt, lab, reason, case["work"]
    return prompt, lab, reason
