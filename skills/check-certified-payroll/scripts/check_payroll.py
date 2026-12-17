#!/usr/bin/env python3
"""Check one weekly certified payroll (Form WH-347, Rev. January 2025).

Reads a JSON file, prints findings. Uses only the Python standard library.
It opens no network connection and writes no file.

    python check_payroll.py payroll.json            readable report
    python check_payroll.py payroll.json --json     the same findings as JSON
    python check_payroll.py --template              an empty input to fill in

Finding levels:
    FIX          conflicts with the form's instructions or a cited rule
    REVIEW       may be right; a person has to decide
    NOT CHECKED  the input did not hold what the check needs
"""
import argparse
import json
import re
import sys
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

RATE_TOL = Decimal("0.01")     # one cent on an hourly rate
MONEY_TOL = Decimal("0.05")    # five cents on a weekly amount (rate rounding)
ZERO = Decimal("0")
HALF = Decimal("0.5")
FORTY = Decimal("40")

FORM = "DOL WH-347 instructions"
BOOK = "DOL Prevailing Wage Resource Book, Overtime Pay"
NO_CLAUSE = (" The contract was given as having no overtime clause; the Fair Labor Standards Act "
             "usually still requires this.")

KEYS = {
    "top": {"cwhssa_applies", "header", "days", "classifications", "workers", "statement"},
    "header": {"project_name", "project_or_contract_no", "payroll_no", "previous_payroll_no",
               "business_name", "business_address", "project_location",
               "wage_determination_no", "week_ending", "prime_or_sub"},
    "classification": {"name", "basic", "fringe"},
    "worker": {"entry_no", "name", "id", "other_hours", "gross_all_work", "deductions",
               "net", "lines"},
    "deductions": {"tax", "fica", "other", "other_description", "total"},
    "line": {"classification", "status", "level", "apprentice_percent", "apprentice_fringe",
             "st", "ot", "total_hours", "st_rate", "ot_rate", "fringe_credit_rate",
             "cash_fringe_rate", "col_6b", "col_6c", "gross_project"},
    "statement": {"boxes", "apprenticeship_programs", "fringe_plans", "official", "signed",
                  "date"},
}

TEMPLATE = {
    "cwhssa_applies": None,
    "header": {"project_name": None, "project_or_contract_no": None, "payroll_no": None,
               "previous_payroll_no": None, "business_name": None, "business_address": None,
               "project_location": None, "wage_determination_no": None,
               "week_ending": None, "prime_or_sub": None},
    "days": [None] * 7,
    "classifications": [{"name": None, "basic": None, "fringe": None}],
    "workers": [{
        "entry_no": 1, "name": None, "id": None, "other_hours": None,
        "gross_all_work": None,
        "deductions": {"tax": None, "fica": None, "other": None, "other_description": None,
                       "total": None},
        "net": None,
        "lines": [{
            "classification": None, "status": "J", "level": None,
            "apprentice_percent": None, "apprentice_fringe": None,
            "st": [0] * 7, "ot": [0] * 7, "total_hours": None,
            "st_rate": None, "ot_rate": None,
            "fringe_credit_rate": None, "cash_fringe_rate": None,
            "col_6b": None, "col_6c": None, "gross_project": None}]}],
    "statement": {"boxes": {"1": None, "2": None, "3": None, "4": None, "5": None, "6": None},
                  "apprenticeship_programs": None, "fringe_plans": None,
                  "official": None, "signed": None, "date": None},
}

EMPTY = {"", "n/a", "na", "-", "--"}
FULL_SSN = "full ssn shown"     # what the input guide says to write in place of the number

_GAP = r"(?:\s*[-.\u2010-\u2015\u2212]\s*|\s)"      # hyphen, dot, any dash, or a space
SSN = re.compile(r"(?<!\d)\d{3}" + _GAP + r"\d{2}" + _GAP + r"\d{4}(?!\d)")
NINE = re.compile(r"(?<!\d)\d{9}(?!\d)")
NEEDS_APPROVAL = re.compile(
    r"\b(tools?|uniforms?|damages?|shortages?|breakage|fines?|penalt(?:y|ies)|equipment)\b", re.I)


class InputError(Exception):
    """The input cannot be read as a payroll."""


def num(value, where):
    """A number, or None when the field is empty. Accepts "$1,234.50"."""
    if value is None or str(value).strip().lower() in EMPTY:
        return None
    if isinstance(value, bool):
        raise InputError("%s: expected a number" % where)
    try:
        result = Decimal(str(value).replace("$", "").replace(",", "").strip())
    except InvalidOperation:
        raise InputError("%s: %r is not a number" % (where, value))
    if not result.is_finite():
        raise InputError("%s: expected an ordinary number" % where)
    return result


def day(value, where):
    if value is None or not str(value).strip():
        return None
    text = str(value).strip()
    us = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", text)
    try:
        if us:
            return date(int(us.group(3)), int(us.group(1)), int(us.group(2)))
        return date.fromisoformat(text)
    except ValueError:
        raise InputError("%s: %r is not a date written YYYY-MM-DD" % (where, value))


def usd(value):
    return "$" + format(value.quantize(Decimal("0.01")), ",")


def hrs(value):
    text = format(value, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def blank(value):
    return value is None or str(value).strip() == ""


def norm(value):
    return " ".join(str(value or "").split()).casefold()


def norm_class(value):
    """Letters and digits only: people write the punctuation and spacing differently."""
    return norm(re.sub(r"[\W_]+", " ", str(value or "")))


def masked(text):
    return NINE.sub("[number removed]", SSN.sub("[number removed]", str(text)))


def band(hours):
    """How far a weekly amount can drift because the hourly rates on the form are rounded."""
    return max(MONEY_TOL, hours * Decimal("0.005") + Decimal("0.01"))


class Checker:
    def __init__(self, data):
        if not isinstance(data, dict):
            raise InputError("the input must be one JSON object")
        self.data = data
        self.findings = []
        self.shortage = ZERO
        self.any_credit = False
        self.any_fringe = False
        self.any_apprentice = False
        self.cwhssa = data.get("cwhssa_applies")
        if self.cwhssa not in (True, False, None):
            raise InputError("cwhssa_applies must be true, false or null")

    def add(self, level, where, message, rule=""):
        self.findings.append({"level": level, "where": masked(where), "message": masked(message),
                              "rule": rule})

    def obj(self, value, kind, where):
        if value is None:
            return {}
        if not isinstance(value, dict):
            raise InputError("%s must be an object" % where)
        for key in sorted(set(value) - KEYS[kind]):
            self.add("NOT CHECKED", where, "The input field \"%s\" is not one this checker knows, "
                     "so it was ignored." % key)
        return value

    @staticmethod
    def rows(value, where):
        if value is None:
            return []
        if not isinstance(value, list):
            raise InputError("%s must be a list" % where)
        return value

    def run(self):
        self.obj(self.data, "top", "Input")
        self.check_header()
        self.check_days()
        self.read_rates()
        workers = self.rows(self.data.get("workers"), "workers")
        if not workers:
            raise InputError("no workers in the input")
        self.check_entries(workers)
        for index, worker in enumerate(workers, 1):
            self.check_worker(worker, index)
        self.check_statement()
        self.check_ssn(self.data)
        self.check_signed_early()
        if self.cwhssa is None:
            self.add("NOT CHECKED", "Overtime", "Whether the contract carries the Contract Work "
                     "Hours and Safety Standards Act clause was not given, so overtime premium "
                     "findings are marked REVIEW.", "29 CFR 5.5(b)")
        return self.findings

    # Page 1, heading -------------------------------------------------------

    def check_header(self):
        if self.data.get("header") is None:
            self.add("NOT CHECKED", "Heading", "The heading fields were not given.")
            return
        head = self.obj(self.data["header"], "header", "Heading")
        for key, label in (("project_name", "Project name"),
                           ("project_or_contract_no", "Project or contract number"),
                           ("payroll_no", "Certified payroll number"),
                           ("business_name", "Business name"),
                           ("business_address", "Business address"),
                           ("project_location", "Project location"),
                           ("wage_determination_no", "Wage determination number"),
                           ("week_ending", "Week ending date"),
                           ("prime_or_sub", "The prime contractor or subcontractor box")):
            if blank(head.get(key)):
                level = "REVIEW" if key == "project_or_contract_no" else "FIX"
                self.add(level, "Heading", "%s is blank or was not given." % label, FORM)

        number = self.payroll_number(head.get("payroll_no"))
        previous = self.payroll_number(head.get("previous_payroll_no"))
        if number is not None and (number < 1 or number != number.to_integral_value()):
            self.add("FIX", "Heading", "The payroll number should be a whole number from 1 up.",
                     FORM)
        elif number is not None and previous is not None and number != previous + 1:
            self.add("FIX", "Heading", "Payroll %s follows payroll %s. Numbers run in sequence for "
                     "the project." % (hrs(number), hrs(previous)), FORM)

    def payroll_number(self, value):
        """The number in text such as "4 (Final)", or None."""
        if blank(value):
            return None
        found = re.match(r"\s*(?:no\.?|#)?\s*(-?\d+(?:\.\d+)?)(?![\d/-])", str(value), re.I)
        if not found:
            self.add("NOT CHECKED", "Heading", "The payroll number \"%s\" is not a plain number, so "
                     "the sequence was not checked." % value)
            return None
        return Decimal(found.group(1))

    def check_days(self):
        ending = day((self.data.get("header") or {}).get("week_ending"), "week_ending")
        days = [day(d, "days") for d in self.rows(self.data.get("days"), "days")]
        if not days or None in days:
            self.add("NOT CHECKED", "Column 4", "The seven dates over column 4 were not given.")
            return
        if len(days) != 7:
            raise InputError("days must hold seven dates")
        if any(b - a != timedelta(days=1) for a, b in zip(days, days[1:])):
            self.add("FIX", "Column 4", "The seven dates are not consecutive.", FORM)
        if ending and days[-1] != ending:
            self.add("FIX", "Column 4", "The last date is %s but the week ending date is %s."
                     % (days[-1], ending), FORM)

    # Wage determination ----------------------------------------------------

    def read_rates(self):
        self.rates = {}
        for row in self.rows(self.data.get("classifications"), "classifications"):
            row = self.obj(row, "classification", "Wage determination")
            if blank(row.get("name")):
                continue
            name = norm_class(row["name"])
            rate = (num(row.get("basic"), "basic"), num(row.get("fringe"), "fringe"))
            if name in self.rates and self.rates[name] != rate:
                raise InputError("classification %r is listed twice with different rates"
                                 % row["name"])
            self.rates[name] = rate

    # Page 1, workers -------------------------------------------------------

    def check_entries(self, workers):
        seen_no, seen = set(), {}
        for worker in workers:
            if not isinstance(worker, dict):
                raise InputError("each worker must be an object")
            number, ident = worker.get("entry_no"), norm(worker.get("id"))
            digits = re.sub(r"\D", "", ident)
            keys = [("identifying number", digits[-4:] if len(digits) >= 4 else ident),
                    ("name", norm_class(worker.get("name")))]
            if ident == FULL_SSN:
                keys = keys[1:]
            if not blank(number):
                if str(number) in seen_no:
                    self.add("FIX", "Column 1A", "Entry number %s is used for two workers."
                             % number, FORM)
                seen_no.add(str(number))
            same = [label for label, key in keys if key and (label, key) in seen]
            if same:
                label, key = next((l, k) for l, k in keys if l == same[0])
                self.add("REVIEW", "Columns 1A to 1E", "Entry %s and entry %s carry the same %s. If "
                         "they are one person, their hours were not added together, so overtime past "
                         "40 was not tested. Put the rows under one worker and run the check again."
                         % (seen[(label, key)], number, " and ".join(same)), FORM)
            for label, key in keys:
                if key:
                    seen.setdefault((label, key), number)

    def check_worker(self, worker, index):
        worker = self.obj(worker, "worker", "Worker %d" % index)
        name = str(worker.get("name") or "no name")
        who = "Entry %s, %s" % (worker.get("entry_no") or index, NINE.sub("[number removed]", name))
        if NINE.search(name):
            self.add("FIX", who, "The name holds nine digits in a row, the length of a full Social "
                     "Security number. Remove it before the payroll is sent or shared.",
                     "29 CFR 5.5(a)(3)(ii)(B)")
        if blank(worker.get("name")):
            self.add("FIX", who, "Columns 1B and 1C, the worker's name, are blank or were not "
                     "given.", FORM)
        if blank(worker.get("id")):
            self.add("FIX", who, "Column 1E, the identifying number, is blank or was not given.",
                     FORM)
        elif norm(worker["id"]) == FULL_SSN:
            self.add("FIX", who, "Column 1E shows a full Social Security number. A full number must "
                     "not be on a weekly payroll.", "29 CFR 5.5(a)(3)(ii)(B)")
        elif len(re.sub(r"\D", "", str(worker["id"]))) == 9:
            self.add("FIX", who, "Column 1E has nine digits, the length of a full Social Security "
                     "number. A full number must not be on a weekly payroll.",
                     "29 CFR 5.5(a)(3)(ii)(B)")

        lines = self.rows(worker.get("lines"), "lines")
        if not lines:
            self.add("FIX", who, "No classification or hours are shown.", FORM)
            return
        parsed = [self.read_line(line, who, len(lines), i) for i, line in enumerate(lines, 1)]
        # Weighted average of the straight-time rates, for a worker on two or more rates.
        wavg = None
        active = [p for p in parsed if p["hours"] > 0]
        known = bool(active) and all(p["base"] is not None for p in active)
        total = sum((p["hours"] for p in parsed), ZERO)
        if known and len({p["base"] for p in active}) > 1:
            wavg = sum((p["base"] * p["hours"] for p in active), ZERO) / total
        average = wavg if wavg is not None else (active[0]["base"] if known else None)
        self.check_hours(worker, parsed, who, average)

        # Only hours past 40 need the federal premium. Extra hours shown as overtime do not.
        # The last hours of the week are the ones past 40.
        other = num(worker.get("other_hours"), who + " other_hours") or ZERO
        left = max(ZERO, total + other - FORTY)
        overtime = sum((p["ot_hours"] for p in parsed), ZERO)
        if ZERO < left < overtime and len({p["base"] for p in parsed if p["ot_hours"]}) > 1:
            self.add("REVIEW", who, "More overtime is marked than the %s hours past 40, on rows with "
                     "different rates. The last overtime hours of the week were taken as the ones "
                     "past 40." % hrs(left), BOOK)
        for p in parsed:
            p["premium_hours"] = ZERO
            p["covered"] = total > FORTY
            p["average_unknown"] = len(active) > 1 and not known
        for i in reversed(range(7)):
            for p in reversed(parsed):
                part = min(max(p["ot"][i], ZERO), left)
                p["premium_hours"] += part
                left -= part
        for p in parsed:
            self.check_pay(p, wavg)
            self.check_amounts(p)
        self.check_week(worker, parsed, who)

    def read_line(self, line, who, count, index):
        line = self.obj(line, "line", who)
        name = line.get("classification")
        where = who if count == 1 else "%s, line %d (%s)" % (who, index, name or "no classification")
        p = {"where": where, "name": name}

        for key in ("st", "ot"):
            values = self.rows(line.get(key), key)
            if len(values) != 7:
                raise InputError("%s: \"%s\" must hold seven daily figures, 0 for none"
                                 % (where, key))
            read = [num(v, where + " " + key) for v in values]
            if None in read:
                self.add("NOT CHECKED", where, "A daily figure in column 4 (%s) was not given and "
                         "was counted as 0, so the totals may be off." % key.upper())
            p[key] = [v or ZERO for v in read]
            if any(v < 0 for v in p[key]):
                self.add("FIX", where, "Column 4 has a negative figure.", FORM)
        p["st_hours"], p["ot_hours"] = sum(p["st"], ZERO), sum(p["ot"], ZERO)
        p["hours"] = p["st_hours"] + p["ot_hours"]
        shown = num(line.get("total_hours"), where + " total_hours")
        if shown is None:
            self.add("NOT CHECKED", where, "Column 5, total hours, was not given.")
        elif shown != p["hours"]:
            self.add("FIX", where, "Column 5 shows %s hours; column 4 adds to %s."
                     % (hrs(shown), hrs(p["hours"])), FORM)
        if p["hours"] == 0:
            self.add("REVIEW", where, "No hours are shown for the week.", FORM)

        for key in ("st_rate", "ot_rate", "fringe_credit_rate", "cash_fringe_rate", "col_6b",
                    "col_6c", "gross_project", "apprentice_percent", "apprentice_fringe"):
            value = line.get(key)
            if key == "apprentice_percent" and isinstance(value, str):
                value = value.replace("%", "")
            p[key] = num(value, where + " " + key)
            if p[key] is not None and p[key] < 0:
                self.add("FIX", where, "The input field \"%s\" is negative." % key)

        # An hourly fringe figure that was not given can be read back from its weekly total.
        for rate, amount in (("fringe_credit_rate", "col_6b"), ("cash_fringe_rate", "col_6c")):
            p[rate + "_given"] = p[rate] is not None
            if p[rate] is None and p[amount] is not None:
                if p[amount] == 0:
                    p[rate] = ZERO
                elif p["hours"] > 0:
                    p[rate] = p[amount] / p["hours"]
        if (p["fringe_credit_rate"] or ZERO) > 0 or (p["col_6b"] or ZERO) > 0:
            self.any_credit = self.any_fringe = True
        if (p["cash_fringe_rate"] or ZERO) > 0 or (p["col_6c"] or ZERO) > 0:
            self.any_fringe = True

        self.read_required(line, p)
        p["base"] = None
        if p["st_rate"] is not None:
            p["base"] = max(p["st_rate"], p["basic"]) if p["basic"] is not None else p["st_rate"]
        return p

    def read_required(self, line, p):
        """The basic rate and fringe this line must meet, with apprentice terms applied."""
        where, name = p["where"], p["name"]
        p["basic"] = p["fringe"] = None
        p["source"], p["rule"] = "The determination calls", "29 CFR 5.5(a)(1)(i)"
        if blank(name):
            self.add("FIX", where, "Column 3, labor classification, is blank or was not given.",
                     FORM)
        elif norm_class(name) not in self.rates:
            self.add("NOT CHECKED", where, "\"%s\" is not among the wage determination rates "
                     "given, so pay was not compared. If the determination does not list it, ask "
                     "the contracting officer." % name, "29 CFR 5.5(a)(1)(iii)")
        else:
            p["basic"], p["fringe"] = self.rates[norm_class(name)]
            if p["basic"] is None or p["fringe"] is None:
                self.add("NOT CHECKED", where, "The basic rate or fringe for \"%s\" was not given, "
                         "so pay was not compared." % name)

        status = str(line.get("status") or "").strip().upper()
        if status not in ("J", "RA"):
            self.add("FIX", where, "Column 2 should be J or RA.", FORM)
        if status != "RA":
            return
        self.any_apprentice = True
        if blank(line.get("level")):
            self.add("FIX", where, "Column 2 shows RA without the level of progression.", FORM)
        self.add("REVIEW", where, "Confirm this worker is individually registered, and that the "
                 "apprentice ratio held on each day.", "29 CFR 5.5(a)(4)(i)")
        percent = p["apprentice_percent"]
        if percent is None:
            p["basic"] = None
            self.add("NOT CHECKED", where, "The percentage for this level that applies at the "
                     "project's location was not given, so the apprentice's pay was not compared.",
                     "29 CFR 5.5(a)(4)(i)")
            return
        if not 1 < percent <= 100:
            raise InputError("%s: write apprentice_percent as a figure such as 60" % where)
        p["source"], p["rule"] = "The apprentice's terms call", "29 CFR 5.5(a)(4)(i)"
        if p["basic"] is not None:
            p["basic"] = p["basic"] * percent / 100
        if p["apprentice_fringe"] is not None:
            p["fringe"] = p["apprentice_fringe"]
        elif p["fringe"] is not None:
            self.add("REVIEW", where, "The full fringe of the classification was used. If the "
                     "apprenticeship program sets its own fringe, use that figure.",
                     "29 CFR 5.5(a)(4)(i)(B)")

    def check_hours(self, worker, parsed, who, average):
        for i in range(7):
            if sum((p["st"][i] + p["ot"][i] for p in parsed), ZERO) > 24:
                self.add("FIX", who, "Day %d of the week has more than 24 hours." % (i + 1), FORM)
        project = sum((p["hours"] for p in parsed), ZERO)
        overtime = sum((p["ot_hours"] for p in parsed), ZERO)
        other = num(worker.get("other_hours"), who + " other_hours")
        if other is None:
            self.add("NOT CHECKED", who, "Hours on other work were not given, so overtime was checked "
                     "on this project's hours only.", "29 CFR part 778")
        level = "FIX" if self.cwhssa is True else "REVIEW"
        if project > FORTY and overtime < project - FORTY:
            text = ("%s hours on this project are over 40 by %s, but only %s are shown as overtime."
                    % (hrs(project), hrs(project - FORTY), hrs(overtime)))
            rule = "29 CFR 5.5(b)(1)"
            if self.cwhssa is False:
                text, rule = text + NO_CLAUSE, "29 CFR part 778"
            if average is None:
                self.add(level, who, text + " The premium owed is not in the estimate, because a "
                         "straight-time rate was not given.", rule)
            else:
                unmarked = project - FORTY - overtime
                self.short(who, unmarked * average * HALF, "%s The other %s are owed a half-time "
                           "premium of %s an hour on top of straight time."
                           % (text, hrs(unmarked), usd(average * HALF)), rule, level)
            if other:
                self.add("REVIEW", who, "There were also %s hours on other work. Hours past 40 are "
                         "normally overtime there too, and any premium for them is not in the "
                         "estimate." % hrs(other), "29 CFR part 778")
        elif other and project + other > FORTY and overtime < project + other - FORTY:
            self.add("REVIEW", who, "With %s hours on other work the week is %s hours, and %s are "
                     "shown as overtime here. Hours past 40 are normally overtime even when the "
                     "other work was private, under the Fair Labor Standards Act. Any premium on the "
                     "%s hours not shown as overtime here is not in the estimate."
                     % (hrs(other), hrs(project + other), hrs(overtime),
                        hrs(project + other - FORTY - overtime)), "29 CFR part 778")
        elif overtime > 0 and project + (other or ZERO) <= FORTY:
            self.add("REVIEW", who, "Overtime is shown in a week of %s hours. The federal rule "
                     "starts after 40; a state law or union agreement may start sooner."
                     % hrs(project + (other or ZERO)), "29 CFR 5.5(b)(1)")

    def check_pay(self, p, wavg):
        where = p["where"]
        if p["hours"] == 0 or p["basic"] is None or p["fringe"] is None:
            return
        if p["st_rate"] is None:
            self.add("NOT CHECKED", where, "Column 6A, the straight-time rate, was not given.")
            return
        if p["fringe_credit_rate"] is None or p["cash_fringe_rate"] is None:
            self.add("NOT CHECKED", where, "The fringe credit or the cash paid in lieu was not "
                     "given, so pay was not compared. Enter 0 where there is none.")
            return
        paid_fringe = p["fringe_credit_rate"] + p["cash_fringe_rate"]
        need, paid = p["basic"] + p["fringe"], p["st_rate"] + paid_fringe
        short_st = need - paid
        if short_st > RATE_TOL:
            self.short(where, short_st * p["st_hours"],
                       "Straight time comes to %s an hour (%s wage + %s fringe). %s for %s (%s + "
                       "%s), so it is %s an hour short.%s"
                       % (usd(paid), usd(p["st_rate"]), usd(paid_fringe), p["source"], usd(need),
                          usd(p["basic"]), usd(p["fringe"]), usd(short_st),
                          self.left_off_overtime(p)), p["rule"], "FIX")
        else:
            if p["st_rate"] + RATE_TOL < p["basic"]:
                self.add("REVIEW", where, "The wage of %s is under the basic rate of %s, and the "
                         "fringe makes up the difference. The total is met; overtime is still "
                         "figured on no less than the basic rate."
                         % (usd(p["st_rate"]), usd(p["basic"])), "29 CFR 5.32(a)")
            if paid_fringe + RATE_TOL < p["fringe"]:
                self.add("REVIEW", where, "Fringe shown is %s against %s required, and a higher "
                         "wage covers it. If part of the wage is cash in lieu of fringe, it "
                         "belongs in column 6C, not 6A." % (usd(paid_fringe), usd(p["fringe"])),
                         FORM)
        self.check_overtime(p, wavg, paid_fringe, need)

    @staticmethod
    def left_off_overtime(p):
        """Explain a fringe rate read back from a weekly total that covers straight time only."""
        if p["ot_hours"] == 0 or p["st_hours"] == 0:
            return ""
        for rate, amount, column, other in (
                ("cash_fringe_rate", "col_6c", "6C", "fringe_credit_rate"),
                ("fringe_credit_rate", "col_6b", "6B", "cash_fringe_rate")):
            if p[rate + "_given"] or not p[amount]:
                continue
            due = p["fringe"] - p[other]
            if abs(p[amount] - due * p["st_hours"]) <= MONEY_TOL:
                return (" Column %s is exactly %s an hour for the %s straight-time hours, so the "
                        "fringe was probably left off the overtime hours. That one cause accounts "
                        "for the fringe shortage here and on the overtime line, %s in all."
                        % (column, usd(due), hrs(p["st_hours"]), usd(due * p["ot_hours"])))
        return ""

    def check_overtime(self, p, wavg, paid_fringe, need):
        where, rate = p["where"], p["ot_rate"]
        if p["ot_hours"] == 0:
            return
        if rate is None:
            self.add("NOT CHECKED", where, "Column 6A, the overtime rate, was not given.")
            return
        early = p["ot_hours"] - p["premium_hours"]      # shown as overtime, not past 40
        early_short = max(ZERO, need - (rate + paid_fringe))
        if p["premium_hours"] == 0:
            if early_short > RATE_TOL:
                self.short(where, early_short * early, "Hours shown as overtime come to %s an hour "
                           "(%s wage + %s fringe). %s for %s even for hours that need no federal "
                           "overtime premium, so it is %s an hour short."
                           % (usd(rate + paid_fringe), usd(rate), usd(paid_fringe), p["source"],
                              usd(need), usd(early_short)), p["rule"], "FIX")
            return
        rule = "29 CFR 5.5(b)(1) and 5.32"
        base, excess = p["base"], p["st_rate"] - p["basic"]
        own = base * HALF                       # half-time premium on this line's own rate
        half = own if wavg is None else wavg * HALF

        def short_by(premium):
            """The larger of two gaps: the whole hour, and the premium on the wage paid."""
            return max(need + premium - (rate + paid_fringe), p["st_rate"] + premium - rate)

        # The weighted average is the usual method. A line paid exactly on its own, lower rate is
        # right if the worker agreed to that beforehand, so it is a question and not a shortage.
        short, by_own = short_by(half), short_by(own)
        if p["average_unknown"]:
            self.add("NOT CHECKED", where, "A straight-time rate is missing on another row, so the "
                     "week's weighted average is not known. Overtime was compared on this line's own "
                     "rate only; the right rate may be higher or lower.", BOOK)
        own_method = (half > own and by_own <= RATE_TOL
                      and rate <= p["st_rate"] + own + RATE_TOL)
        if short > RATE_TOL and own_method:
            text = ("The overtime rate of %s is figured on this line's own rate, which is below the "
                    "week's weighted average (%s). That is allowed only if the worker agreed to it "
                    "before the work was done. Otherwise the rate is %s"
                    % (usd(rate), usd(wavg), usd(p["st_rate"] + half)))
            self.add("REVIEW", where, "%s, and about %s more is owed for the week. That is not in the "
                     "estimate." % (text, usd(short * p["premium_hours"])), "29 CFR 778.419")
        elif short > RATE_TOL:
            note = ""
            if half > own:
                note = (" If the worker agreed before the work to overtime on this line's own rate, "
                        "%s (29 CFR 778.419)."
                        % ("it is %s an hour short instead" % usd(by_own) if by_own > RATE_TOL
                           else "the rate may be enough"))
            premium_met = rate + RATE_TOL >= base + half
            sure = self.cwhssa is True and p["covered"] and not p["average_unknown"]
            if half > own and by_own <= RATE_TOL:
                sure = False
            level = "FIX" if premium_met or sure else "REVIEW"
            if self.cwhssa is False:
                rule = "29 CFR part 778"
                note += NO_CLAUSE
            if not p["covered"]:
                rule = "29 CFR part 778"
                note += " The week passes 40 hours only with the other work."
            if excess > 0 and abs(rate - (p["basic"] * 3 / 2 + excess)) <= RATE_TOL:
                note += (" The figures fit a wage of %s with %s cash in lieu of fringe inside it. "
                         "If that is what was paid, move the cash to column 6C and the overtime "
                         "rate is right." % (usd(p["basic"]), usd(excess)))
            if early > 0:
                note += (" Only %s of the %s hours shown as overtime are past 40; the rest are "
                         "counted without the premium." % (hrs(p["premium_hours"]),
                                                           hrs(p["ot_hours"])))
            paid = rate + paid_fringe
            self.short(where, short * p["premium_hours"] + early_short * early,
                       "Overtime comes to %s an hour (%s wage + %s fringe). It should be %s, with "
                       "the half-time premium figured on at least %s%s, so it is %s an hour short.%s"
                       % (usd(paid), usd(rate), usd(paid_fringe), usd(paid + short), usd(half * 2),
                          "" if wavg is None else ", the week's weighted average rate",
                          usd(short), note), rule, level)
        elif wavg is not None and rate + RATE_TOL < p["st_rate"] + own:
            self.add("REVIEW", where, "The overtime rate of %s fits a weighted average of the "
                     "week's rates (%s), not this line's own rate. DOL allows that method; keep a "
                     "note of it." % (usd(rate), usd(wavg)), BOOK)

    def short(self, where, amount, message, rule, level):
        amount = amount.quantize(Decimal("0.01"))
        self.shortage += amount
        self.add(level, where, "%s About %s for the week." % (message, usd(amount)), rule)

    def check_amounts(self, p):
        where, hours = p["where"], p["hours"]
        for rate, amount, column, label in (
                ("fringe_credit_rate", "col_6b", "6B", "hourly credit on page 2"),
                ("cash_fringe_rate", "col_6c", "6C", "hourly cash in lieu")):
            if not p[rate + "_given"]:
                continue
            want = p[rate] * hours
            if p[amount] is None:
                self.add("NOT CHECKED", where, "Column %s was not given." % column)
            elif abs(p[amount] - want) > MONEY_TOL:
                owed = ""
                if want - p[amount] > band(hours):
                    owed = (" If the amount shown is what was really paid, up to %s more may be "
                            "owed. That is not in the estimate." % usd(want - p[amount]))
                self.differs(p[amount] - want, hours, where, "Column %s shows %s. All %s hours, "
                             "overtime included, at the %s of %s make %s.%s"
                             % (column, usd(p[amount]), hrs(hours), label, usd(p[rate]), usd(want),
                                owed))
        cash = p["col_6c"]
        if cash is None and p["cash_fringe_rate"] is not None:
            cash = p["cash_fringe_rate"] * hours
        if p["gross_project"] is None:
            self.add("NOT CHECKED", where, "Column 7A, gross for this project, was not given.")
            return
        if p["st_rate"] is None or cash is None or (p["ot_hours"] > 0 and p["ot_rate"] is None):
            self.add("NOT CHECKED", where, "Column 7A could not be worked out from the figures "
                     "given.")
            return
        wages = p["st_hours"] * p["st_rate"] + p["ot_hours"] * (p["ot_rate"] or ZERO)
        if abs(p["gross_project"] - wages - cash) <= MONEY_TOL:
            return
        if cash > 0 and abs(p["gross_project"] - wages) <= MONEY_TOL:
            self.add("REVIEW", where, "Column 7A, %s, leaves out the %s cash in lieu of fringe in "
                     "6C. That cash is pay to the worker, so it is normally part of the gross; "
                     "DOL's instructions do not spell this out. Confirm the worker received it: if "
                     "not, it is owed, and it is not in the estimate."
                     % (usd(p["gross_project"]), usd(cash)), FORM)
            return
        gap, owed = wages + cash - p["gross_project"], ""
        if gap > band(hours):
            owed = (" If the amount shown is what was really paid, up to %s more may be owed. That is "
                    "not in the estimate." % usd(gap))
        self.differs(gap, hours, where, "Column 7A shows %s. Hours at the 6A rates plus the cash in "
                     "6C make %s.%s" % (usd(p["gross_project"]), usd(wages + cash), owed))

    def differs(self, gap, hours, where, message):
        """A wrong weekly amount, or one that rounded hourly rates can explain."""
        if abs(gap) <= band(hours):
            self.add("REVIEW", where, message + " The difference is small enough to come from "
                     "rounding the hourly rate.", FORM)
        else:
            self.add("FIX", where, message, FORM)

    def check_week(self, worker, parsed, who):
        gross = num(worker.get("gross_all_work"), who + " gross_all_work")
        net = num(worker.get("net"), who + " net")
        if all(p["gross_project"] is not None for p in parsed) and gross is not None:
            project = sum((p["gross_project"] for p in parsed), ZERO)
            if gross + MONEY_TOL < project:
                self.add("FIX", who, "Column 7B, gross for all work (%s), is less than 7A for this "
                         "project (%s)." % (usd(gross), usd(project)), FORM)
            elif gross > project + MONEY_TOL and blank(worker.get("other_hours")):
                self.add("REVIEW", who, "Column 7B is %s more than 7A, so there was other pay this "
                         "week. If it was for other work, those hours can count toward 40."
                         % usd(gross - project), FORM)

        if not isinstance(worker.get("deductions"), dict):
            self.add("NOT CHECKED", who, "Columns 8 and 9: deductions were not given.")
            return
        ded = self.obj(worker["deductions"], "deductions", who)
        parts = [num(ded.get(k), who + " " + k) for k in ("tax", "fica", "other")]
        total = num(ded.get("total"), who + " total")
        if None in parts or total is None:
            self.add("NOT CHECKED", who, "One of the column 8 figures was not given. Enter 0 where "
                     "there is none.")
        elif abs(sum(parts, ZERO) - total) > RATE_TOL:
            self.add("FIX", who, "Total deductions show %s; tax, FICA and other add to %s."
                     % (usd(total), usd(sum(parts, ZERO))), FORM)
        fica, other = parts[1], parts[2]
        text = ded.get("other_description")
        if other and blank(text):
            self.add("FIX", who, "Other deductions of %s have no description." % usd(other), FORM)
        elif other and NEEDS_APPROVAL.search(str(text)):
            self.add("REVIEW", who, "The other deduction \"%s\" may need DOL approval first. Check "
                     "it against the permitted list." % text, "29 CFR 3.5 and 3.6")
        if fica is not None and gross is not None and gross > 0:
            usual = gross * Decimal("0.0765")
            if fica == 0:
                self.add("REVIEW", who, "No FICA was withheld.", FORM)
            elif fica > usual + MONEY_TOL:
                self.add("REVIEW", who, "FICA of %s is more than 7.65%% of column 7B (%s)."
                         % (usd(fica), usd(usual)), FORM)
        if gross is None or total is None or net is None:
            self.add("NOT CHECKED", who, "Column 9 was not compared: 7B, total deductions or net "
                     "was not given.")
        elif abs(gross - total - net) > RATE_TOL:
            owed = ""
            if net < gross - total:
                owed = (" If the worker was paid the amount shown, %s more is owed. That is not in "
                        "the estimate." % usd(gross - total - net))
            self.add("FIX", who, "Column 9 shows %s; 7B less total deductions is %s.%s"
                     % (usd(net), usd(gross - total), owed), FORM)

    # Page 2 ----------------------------------------------------------------

    def check_statement(self):
        where = "Statement of Compliance"
        if not isinstance(self.data.get("statement"), dict):
            self.add("NOT CHECKED", where, "Page 2 was not given. Every weekly payroll needs a "
                     "signed statement.", "29 CFR 5.5(a)(3)(ii)(C)")
            return
        page = self.obj(self.data["statement"], "statement", where)
        boxes = page.get("boxes") or {}
        if not isinstance(boxes, dict):
            raise InputError("boxes must be an object with keys 1 to 6")
        if any(boxes.get(str(n)) is None for n in range(1, 7)):
            self.add("NOT CHECKED", where, "Not every box was given as true or false.")
        missing = [str(n) for n in (1, 2, 3, 6) if boxes.get(str(n)) is False]
        if missing:
            self.add("FIX", where, "Not checked: box %s. Boxes 1, 2, 3 and 6 always have to be, if "
                     "the statements are true." % ", ".join(missing), FORM)

        programs = self.rows(page.get("apprenticeship_programs"), "apprenticeship_programs")
        if self.any_apprentice:
            if boxes.get("4") is False:
                self.add("FIX", where, "Page 1 has an apprentice but box 4 is not checked.", FORM)
            if page.get("apprenticeship_programs") is None:
                self.add("NOT CHECKED", where, "Page 1 has an apprentice, and whether a program is "
                         "listed on page 2 was not given.", FORM)
            elif not programs:
                self.add("FIX", where, "Page 1 has an apprentice but no apprenticeship program is "
                         "listed.", FORM)
        elif boxes.get("4") is True:
            self.add("REVIEW", where, "Box 4 is checked but page 1 has no apprentice. Leave it "
                     "unchecked and enter N/A.", FORM)

        plans = self.rows(page.get("fringe_plans"), "fringe_plans")
        if self.any_fringe and boxes.get("5") is False:
            self.add("FIX", where, "Fringe was paid but box 5 is not checked. It is checked for "
                     "cash as well as for plans.", FORM)
        if self.any_credit and page.get("fringe_plans") is None:
            self.add("NOT CHECKED", where, "Column 6B claims a fringe credit, and whether a plan is "
                     "listed on page 2 was not given.", FORM)
        elif self.any_credit and not plans:
            self.add("FIX", where, "Column 6B claims a fringe credit but no plan is listed under "
                     "Hourly Credit for Fringe Benefits.", FORM)
        if plans and not self.any_credit:
            self.add("REVIEW", where, "Plans are listed on page 2 but no worker has a credit in "
                     "6B.", FORM)
        for plan in plans:
            if not isinstance(plan, dict):
                raise InputError("each fringe plan must be an object")
            label = plan.get("name") or "a plan with no name"
            if blank(plan.get("name")) or blank(plan.get("type")):
                self.add("FIX", where, "The name or type is missing for %s." % label, FORM)
            funded = {"funded": True, "unfunded": False}.get(norm(plan.get("funded")),
                                                             plan.get("funded"))
            if funded is False:
                self.add("REVIEW", where, "%s is unfunded. DOL has to approve that credit before "
                         "it is claimed." % label, "29 CFR 5.5(a)(1)(v) and 5.28")
            elif funded is not True:
                self.add("FIX", where, "Neither funded nor unfunded is marked for %s." % label,
                         FORM)
        if blank(page.get("official")):
            self.add("FIX", where, "The certifying official's name and title are blank or were not "
                     "given.", FORM)
        if page.get("signed") is None:
            self.add("NOT CHECKED", where, "Whether the statement is signed was not given.", FORM)
        elif page.get("signed") is not True:
            self.add("REVIEW", where, "Not signed yet. Sign by hand or with a valid electronic "
                     "signature once the findings are settled; a scan or photocopy of a signature "
                     "does not count.", "29 CFR 5.5(a)(3)(ii)(E)")
        elif blank(page.get("date")):
            self.add("FIX", where, "The statement is signed but not dated.", FORM)

    def check_signed_early(self):
        page = self.data.get("statement")
        if not isinstance(page, dict) or page.get("signed") is not True:
            return
        if not any(f["level"] == "FIX" for f in self.findings):
            return
        text = ("This is already signed, and there are things to fix. Once they are settled it needs "
                "a new signature and date.")
        if self.shortage > 0:
            text += (" While pay is short, boxes 1 and 6 may not be true as signed.")
        self.add("REVIEW", "Statement of Compliance", text, "29 CFR 5.5(a)(3)(ii)(C)")

    def check_ssn(self, value):
        """Warn once if text anywhere has the shape of a Social Security number."""
        stack = [value]
        while stack:
            item = stack.pop()
            if isinstance(item, dict):
                stack.extend(item.values())
            elif isinstance(item, list):
                stack.extend(item)
            elif isinstance(item, str) and SSN.search(item):
                self.add("FIX", "Privacy", "A figure in the shape of a full Social Security number "
                         "is in this payroll. Remove it before the payroll is sent or shared.",
                         "29 CFR 5.5(a)(3)(ii)(B)")
                return
        # Nine digits with no separators may be a case or plan number, so this one is a question.
        stack = [{k: v for k, v in w.items() if k not in ("name", "id")}
                 for w in self.rows(self.data.get("workers"), "workers")]
        while stack:
            item = stack.pop()
            if isinstance(item, dict):
                stack.extend(item.values())
            elif isinstance(item, list):
                stack.extend(item)
            elif isinstance(item, str) and NINE.search(item):
                self.add("REVIEW", "Privacy", "A text field for a worker holds nine digits in a row, "
                         "the length of a full Social Security number. If it is one, remove it "
                         "before the payroll is sent or shared.", "29 CFR 5.5(a)(3)(ii)(B)")
                return


CLOSING = ("This checks the figures it was given. It does not decide whether a classification fits "
           "the work done, and no findings does not mean the payroll will be accepted. The person "
           "who signs is responsible for it. Not legal advice; not affiliated with the U.S. "
           "Department of Labor.")


def report(checker):
    out = []
    for level, title in (("FIX", "FIX BEFORE SIGNING"), ("REVIEW", "REVIEW"),
                         ("NOT CHECKED", "NOT CHECKED")):
        rows = [f for f in checker.findings if f["level"] == level]
        out.append("%s: %d" % (title, len(rows)))
        for f in rows:
            rule = " [%s]" % f["rule"] if f["rule"] else ""
            out.append("  - %s: %s%s" % (f["where"], f["message"], rule))
        out.append("")
    if checker.shortage > 0:
        out.append("Estimated pay shortage in the findings above: %s, before any interest."
                   % usd(checker.shortage))
        out.append("")
    out.append(CLOSING)
    return "\n".join(out)


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Check a weekly certified payroll (WH-347).")
    parser.add_argument("file", nargs="?", help="payroll JSON file")
    parser.add_argument("--json", action="store_true", help="print findings as JSON")
    parser.add_argument("--template", action="store_true", help="print an empty input")
    args = parser.parse_args(argv)
    if args.template:
        print(json.dumps(TEMPLATE, indent=2))
        return 0
    if not args.file:
        parser.error("give a payroll JSON file, or --template")
    try:
        with open(args.file, encoding="utf-8-sig") as handle:
            data = json.load(handle, parse_float=Decimal)
        checker = Checker(data)
        checker.run()
    except (OSError, ValueError, InputError) as error:
        print("Could not check this payroll: %s" % masked(error), file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps({"findings": checker.findings,
                          "estimated_shortage": str(checker.shortage),
                          "note": CLOSING}, indent=2))
    else:
        print(report(checker))
    return 0


if __name__ == "__main__":
    sys.exit(main())
