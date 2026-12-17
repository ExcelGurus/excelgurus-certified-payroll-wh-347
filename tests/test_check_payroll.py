"""Run from the plugin folder: python -m unittest discover tests"""
import copy
import importlib.util
import pathlib
import unittest
from decimal import Decimal

PATH = (pathlib.Path(__file__).resolve().parents[1]
        / "skills/check-certified-payroll/scripts/check_payroll.py")
SPEC = importlib.util.spec_from_file_location("check_payroll", PATH)
cp = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(cp)


def good():
    """44 hours, basic 22.50 + fringe 8.10, 5.00 to a plan and 3.10 in cash."""
    return {
        "cwhssa_applies": True,
        "header": {"project_name": "Sample Library", "project_or_contract_no": "S-100",
                   "payroll_no": 4, "previous_payroll_no": 3, "business_name": "Sample Co",
                   "business_address": "1 Main St", "project_location": "Sample County, OH",
                   "wage_determination_no": "OH0000 Rev 1", "week_ending": "2026-06-20",
                   "prime_or_sub": "sub"},
        "days": ["2026-06-%d" % d for d in range(14, 21)],
        "classifications": [{"name": "Carpenter", "basic": 22.50, "fringe": 8.10},
                            {"name": "Laborer", "basic": 15.00, "fringe": 4.00}],
        "workers": [{
            "entry_no": 1, "name": "A. Sample", "id": "0001", "other_hours": 0,
            "gross_all_work": 1171.40,
            "deductions": {"tax": 100, "fica": 89.61, "other": 0, "other_description": None,
                           "total": 189.61},
            "net": 981.79,
            "lines": [{"classification": "Carpenter", "status": "J",
                       "st": [0, 8, 8, 8, 8, 8, 0], "ot": [0, 0, 0, 0, 0, 0, 4],
                       "total_hours": 44, "st_rate": 22.50, "ot_rate": 33.75,
                       "fringe_credit_rate": 5, "cash_fringe_rate": 3.10,
                       "col_6b": 220, "col_6c": 136.40, "gross_project": 1171.40}]}],
        "statement": {"boxes": {"1": True, "2": True, "3": True, "4": False, "5": True,
                                "6": True},
                      "apprenticeship_programs": [],
                      "fringe_plans": [{"name": "Sample Health", "type": "Health",
                                        "number": "1", "funded": True}],
                      "official": "B. Sample, Owner", "signed": True, "date": "2026-06-22"}}


def run(data):
    checker = cp.Checker(data)
    checker.run()
    return checker


class Tests(unittest.TestCase):
    def setUp(self):
        self.d = good()
        self.w = self.d["workers"][0]
        self.l = self.w["lines"][0]
        self.s = self.d["statement"]

    def has(self, level, text):
        c = run(self.d)
        hits = [f for f in c.findings if f["level"] == level and text in f["message"]]
        self.assertTrue(hits, "no %s with %r in %s" % (level, text, c.findings))
        return c

    def none(self, text):
        c = run(self.d)
        self.assertFalse([f for f in c.findings if text in f["message"]], c.findings)
        return c

    def test_clean(self):
        self.assertEqual(run(self.d).findings, [])

    def test_template_shape(self):
        for key in cp.TEMPLATE:
            self.assertIn(key, cp.KEYS["top"])
        self.assertEqual(set(cp.TEMPLATE["workers"][0]["lines"][0]), cp.KEYS["line"])

    # pay
    def test_dollar_short(self):
        self.l["st_rate"], self.l["ot_rate"] = 21.50, 32.25
        c = self.has("FIX", "$1.00 an hour short")
        self.assertEqual(c.shortage, Decimal("46.00"))      # 40 x 1.00 + 4 x 1.50

    def test_overtime_above_the_minimum(self):
        self.l["ot_rate"] = 45.90
        self.none("Overtime comes to")

    def test_overtime_at_straight_rate(self):
        self.l["ot_rate"] = 22.50
        c = self.has("FIX", "Overtime comes to $30.60")
        self.assertEqual(c.shortage, Decimal("45.00"))

    def test_fringe_missing_on_all_hours(self):
        self.l.update(fringe_credit_rate=0, cash_fringe_rate=0)
        self.d["cwhssa_applies"] = None
        c = self.has("FIX", "Overtime comes to $33.75")
        self.assertEqual(c.shortage, Decimal("356.40"))     # 44 x 8.10

    def test_overtime_base_is_paid_rate(self):              # 29 CFR 5.32(c)(2)
        self.l["st_rate"] = 25
        self.has("FIX", "$3.75 an hour short")

    def test_wage_below_basic_made_up_by_fringe(self):      # 29 CFR 5.32(c)(3)
        self.d["classifications"][0].update(basic=3.00, fringe=0.50)
        self.l.update(st_rate=2.75, ot_rate=4.50, fringe_credit_rate=1, cash_fringe_rate=0)
        c = self.has("REVIEW", "fringe makes up the difference")
        self.assertEqual(c.shortage, 0)

    def test_all_in_wage(self):
        self.l.update(st_rate=30.60, ot_rate=45.90, fringe_credit_rate=0, cash_fringe_rate=0)
        c = self.has("REVIEW", "belongs in column 6C")
        self.assertEqual(c.shortage, 0)

    def test_cash_in_lieu_hidden_in_6a(self):
        self.l.update(st_rate=30.60, ot_rate=41.85, fringe_credit_rate=0, cash_fringe_rate=0)
        self.has("FIX", "move the cash to column 6C")

    def test_unknown_cwhssa_makes_premium_review(self):
        self.l["ot_rate"] = 22.50
        self.d["cwhssa_applies"] = None
        self.has("REVIEW", "Overtime comes to $30.60")

    def two_lines(self, ot_rate):
        second = copy.deepcopy(self.l)
        self.l.update(st=[0, 8, 8, 8, 0, 0, 0], ot=[0] * 7, total_hours=24)
        second.update(classification="Laborer", st=[0, 0, 0, 0, 8, 8, 0],
                      ot=[0, 0, 0, 0, 0, 0, 4], total_hours=20, st_rate=15, ot_rate=ot_rate,
                      fringe_credit_rate=4, cash_fringe_rate=0)
        self.w["lines"].append(second)

    def test_two_rates_own_rate_needs_agreement(self):
        self.two_lines(22.50)
        c = self.has("REVIEW", "only if the worker agreed")
        self.assertEqual(c.shortage, 0)

    # The worked examples on DOL's "Overtime Pay on Government Contracts" page
    def dol_electrician(self, wage, ot_rate, credit, cash):
        self.d["classifications"][0].update(basic=35, fringe=15)
        self.l.update(st_rate=wage, ot_rate=ot_rate, fringe_credit_rate=credit,
                      cash_fringe_rate=cash)
        c = self.none("Overtime comes to")
        self.assertEqual(c.shortage, 0)

    def test_dol_example_1(self):
        self.dol_electrician(35, 52.50, 15, 0)

    def test_dol_example_2(self):
        self.dol_electrician(30, 47.50, 20, 0)
        self.l["ot_rate"] = 45          # one and one-half times the 30.00 paid is not enough
        self.has("FIX", "$2.50 an hour short")

    def test_dol_example_3(self):
        self.dol_electrician(35, 52.50, 10, 5)

    def test_dol_painter_and_electrician(self):
        self.d["classifications"] = [{"name": "Painter", "basic": 33, "fringe": 17},
                                     {"name": "Electrician", "basic": 35, "fringe": 15}]
        second = copy.deepcopy(self.l)
        self.l.update(classification="Painter", st=[0, 10, 10, 10, 0, 0, 0], ot=[0] * 7,
                      total_hours=30, st_rate=33, fringe_credit_rate=17, cash_fringe_rate=0)
        second.update(classification="Electrician", st=[0, 0, 0, 0, 0, 10, 0],
                      ot=[0, 0, 0, 0, 0, 0, 8], total_hours=18, st_rate=35,
                      ot_rate=51.88, fringe_credit_rate=15, cash_fringe_rate=0)
        self.w["lines"].append(second)
        c = self.has("REVIEW", "weighted average of the week's rates ($33.75)")
        self.assertEqual(c.shortage, 0)
        second["ot_rate"] = 52.50
        self.none("weighted")

    def test_two_rates_weighted(self):
        # (24 x 22.50 + 20 x 15) / 44 = 19.09; a carpenter hour at 22.50 + 9.55
        self.two_lines(22.50)
        a, b = self.w["lines"]
        a["st"], a["ot"], b["ot"] = [0, 4, 8, 8, 0, 0, 0], [0, 0, 0, 0, 0, 0, 4], [0] * 7
        b["st"] = [0, 4, 0, 0, 8, 8, 0]
        a["ot_rate"] = 32.05
        self.has("REVIEW", "weighted average")

    def test_two_rates_short_uses_the_weighted_average(self):
        self.d["classifications"] = [{"name": "Electrician", "basic": 48, "fringe": 10},
                                     {"name": "Laborer", "basic": 18, "fringe": 4}]
        second = copy.deepcopy(self.l)
        self.l.update(classification="Electrician", st=[0, 10, 10, 10, 0, 0, 0], ot=[0] * 7,
                      st_rate=48, fringe_credit_rate=10, cash_fringe_rate=0)
        second.update(classification="Laborer", st=[0, 0, 0, 0, 10, 0, 0],
                      ot=[0, 0, 0, 0, 0, 8, 0], st_rate=18, ot_rate=18, fringe_credit_rate=4,
                      cash_fringe_rate=0)
        self.w["lines"].append(second)
        c = self.has("FIX", "it is $9.00 an hour short instead")
        self.assertEqual(c.shortage, Decimal("147.00"))
        second.update(st=[0, 0, 0, 0, 10, 8, 0], ot=[0] * 7)    # the same hours, not marked
        self.assertEqual(run(self.d).shortage, Decimal("147.00"))

    def test_last_hours_are_past_40_in_any_row_order(self):
        self.d["classifications"] = [{"name": "Electrician", "basic": 48, "fringe": 10},
                                     {"name": "Laborer", "basic": 18, "fringe": 4}]
        second = copy.deepcopy(self.l)
        self.l.update(classification="Electrician", st=[0, 8, 8, 0, 0, 0, 0],
                      ot=[0, 2, 2, 0, 0, 0, 0], st_rate=48, ot_rate=72, fringe_credit_rate=10,
                      cash_fringe_rate=0)
        second.update(classification="Laborer", st=[0, 0, 0, 10, 10, 0, 0],
                      ot=[0, 0, 0, 0, 0, 4, 0], st_rate=18, ot_rate=18, fringe_credit_rate=4,
                      cash_fringe_rate=0)
        self.w["lines"].append(second)
        first = self.has("REVIEW", "last overtime hours of the week").shortage
        self.assertGreater(first, 0)
        self.w["lines"].reverse()
        self.assertEqual(run(self.d).shortage, first)

    def weighted_low_row(self, ot_rate, cash, credit=0):
        """40 carpenter hours at 40.00, then 8 laborer overtime hours at 22.50 + 8.10."""
        self.d["classifications"] = [{"name": "Carpenter", "basic": 40, "fringe": 12},
                                     {"name": "Laborer", "basic": 22.50, "fringe": 8.10}]
        second = copy.deepcopy(self.l)
        self.l.update(st_rate=40, ot=[0] * 7, fringe_credit_rate=12, cash_fringe_rate=0)
        second.update(classification="Laborer", st=[0] * 7, ot=[0, 0, 0, 0, 0, 0, 8],
                      st_rate=22.50, ot_rate=ot_rate, fringe_credit_rate=credit,
                      cash_fringe_rate=cash)
        self.w["lines"] = [self.l, second]

    def test_weighted_premium_does_not_hide_a_fringe_shortage(self):
        for rate, owed in ((41.04, "24.81"), (41.00, "25.13")):
            self.weighted_low_row(rate, 5)
            c = run(self.d)
            self.assertEqual(c.shortage, Decimal(owed), rate)
            self.assertIn("Overtime comes to", cp.report(c))
        self.weighted_low_row(41.04, 8.10)
        self.assertEqual(run(self.d).shortage, 0)

    def test_own_rate_names_the_amount_outside_the_estimate(self):
        self.weighted_low_row(33.75, 8.10)
        c = self.has("REVIEW", "about $58.33 more is owed")     # 8 x (18.5417 - 11.25)
        self.assertEqual(c.shortage, 0)

    def test_missing_rate_on_another_row(self):
        self.weighted_low_row(33.00, 8.10)
        self.l["st_rate"] = None
        self.has("NOT CHECKED", "weighted average is not known")
        self.has("REVIEW", "Overtime comes to")

    def test_two_rates_short(self):
        self.two_lines(20)
        self.has("FIX", "Overtime comes to $24.00")

    # hours
    def test_unmarked_overtime(self):
        self.l.update(st=[0, 8, 8, 8, 8, 8, 4], ot=[0] * 7)
        self.has("FIX", "only 0 are shown as overtime")

    def test_unmarked_overtime_is_in_the_estimate(self):
        self.l.update(st=[0, 8, 8, 8, 8, 8, 4], ot=[0] * 7)
        self.assertEqual(run(self.d).shortage, Decimal("45.00"))    # 4 x 11.25
        self.l["st_rate"] = 22
        self.assertEqual(run(self.d).shortage, Decimal("67.00"))    # 40 x 0.50 + 4 x 11.75

    def test_unmarked_overtime_without_a_rate(self):
        self.l.update(st=[0, 8, 8, 8, 8, 8, 4], ot=[0] * 7, st_rate=None)
        self.has("FIX", "is not in the estimate")

    def test_overtime_in_a_short_week_needs_no_premium(self):
        self.l.update(st=[0, 8, 8, 8, 0, 0, 0], ot=[0, 2, 0, 0, 0, 0, 0], st_rate=25)
        self.assertEqual(run(self.d).shortage, 0)
        self.l.update(st_rate=22.50, ot_rate=20)
        c = self.has("FIX", "need no federal overtime premium")
        self.assertEqual(c.shortage, Decimal("5.00"))

    def test_only_hours_past_40_get_the_premium(self):
        self.l.update(st=[0, 8, 8, 8, 8, 4, 0], ot=[0, 2, 2, 2, 0, 0, 0], ot_rate=22.50)
        c = self.has("FIX", "Only 2 of the 6 hours")
        self.assertEqual(c.shortage, Decimal("22.50"))

    def test_other_hours(self):
        self.l.update(st=[0, 8, 8, 8, 0, 0, 0], ot=[0] * 7)
        self.w["other_hours"] = 20
        self.has("REVIEW", "on other work the week is 44 hours")
        self.has("REVIEW", "premium on the 4 hours not shown")
        self.w["other_hours"] = None
        self.has("NOT CHECKED", "Hours on other work were not given")

    def test_past_40_only_with_other_work(self):
        self.l.update(st=[0, 8, 8, 8, 8, 0, 0], ot_rate=22.50)
        self.w["other_hours"] = 10
        c = self.has("REVIEW", "only with the other work")
        self.assertEqual(c.shortage, Decimal("45.00"))

    def test_daily_overtime(self):
        self.l.update(st=[0, 8, 8, 0, 0, 0, 0], ot=[0, 2, 0, 0, 0, 0, 0])
        self.has("REVIEW", "a week of 18 hours")

    def test_column_5(self):
        self.l["total_hours"] = 43
        self.has("FIX", "Column 5 shows 43")

    def test_unreadable_day(self):
        self.l["st"][1] = None
        self.has("NOT CHECKED", "daily figure in column 4")

    # amounts
    def test_6b_without_overtime_hours(self):
        self.l["col_6b"] = 200
        self.has("FIX", "Column 6B shows $200.00")

    def test_rate_read_back_from_weekly_total(self):
        self.l.update(fringe_credit_rate=None, cash_fringe_rate=None)
        self.assertEqual(run(self.d).findings, [])

    def test_7a_without_cash(self):
        self.l["gross_project"] = 1035
        self.has("REVIEW", "leaves out the $136.40")
        self.l["gross_project"] = 1020
        self.has("FIX", "up to $151.40 more may be owed")

    def test_7a_wrong(self):
        self.l["gross_project"] = 1100
        self.has("FIX", "Column 7A shows $1,100.00")

    def test_rounded_rates_are_not_a_mistake(self):
        self.l["gross_project"] = 1171.60
        self.has("REVIEW", "rounding the hourly rate")
        self.l["gross_project"] = 1171.70
        self.has("FIX", "Column 7A shows")

    def test_low_6c_with_the_rate_given(self):
        self.l["col_6c"] = 124
        self.has("FIX", "up to $12.40 more may be owed")

    def test_fringe_left_off_overtime_hours(self):
        self.l.update(cash_fringe_rate=None, col_6c=124)
        c = self.has("FIX", "left off the overtime hours")
        self.assertEqual(c.shortage, Decimal("12.40"))

    def test_low_net_may_be_owed(self):
        self.w["net"] = 971.79
        self.has("FIX", "$10.00 more is owed")

    def test_7b_and_net(self):
        self.w["gross_all_work"] = 1000
        self.has("FIX", "is less than 7A")
        self.has("FIX", "Column 9 shows $981.79")

    def test_deductions(self):
        self.w["deductions"].update(other=25)
        self.has("FIX", "have no description")
        self.has("FIX", "Total deductions show")
        self.w["deductions"]["other_description"] = "Lost tools"
        self.has("REVIEW", "may need DOL approval")

    # people
    def test_ssn_is_flagged_and_never_printed(self):
        self.w["id"] = "000-12-3456"
        c = self.has("FIX", "nine digits")
        self.assertNotIn("3456", cp.report(c))

    def test_full_ssn_note_from_the_input_guide(self):
        self.w["id"] = "full SSN shown"
        self.d["workers"].append(copy.deepcopy(self.w))
        self.has("FIX", "shows a full Social Security number")
        self.none("same identifying number")

    def test_ssn_in_a_name_is_masked(self):
        self.w["name"] = "A. Sample 000-12-3456"
        self.l["total_hours"] = 40
        c = self.has("FIX", "shape of a full Social Security")
        self.assertNotIn("3456", cp.report(c))

    def test_one_person_on_two_sheets(self):
        other = copy.deepcopy(self.w)
        other.update(entry_no=2, id="xxx-xx-0001")
        self.d["workers"].append(other)
        self.has("REVIEW", "carry the same identifying number and name")
        other.update(id="7777", name="Sample, B")
        self.none("carry the same")

    def test_nine_bare_digits_in_a_text_field(self):
        self.w["deductions"].update(other=5, other_description="uniform 000123456")
        c = self.has("REVIEW", "nine digits in a row")
        self.assertNotIn("3456", cp.report(c))

    def test_no_overtime_clause_cites_the_flsa(self):
        self.d["cwhssa_applies"] = False
        self.l["ot_rate"] = 22.50
        c = self.has("REVIEW", "Fair Labor Standards Act usually")
        self.assertNotIn("5.5(b)(1)", cp.report(c))

    def test_other_ssn_shapes_in_a_name(self):
        for text in ("000.12.3456", "000 - 12 - 3456", "000\u201312\u20133456", "000123456"):
            self.w["name"] = "A. Sample " + text
            self.l["total_hours"] = 40
            out = cp.report(self.has("FIX", "full Social Security"))
            self.assertNotIn("3456", out, text)

    def test_classification_punctuation(self):
        self.d["classifications"][0]["name"] = "Laborer, General"
        for text in ("LABORER: General", "Laborer - General", "Laborer (General)",
                     "Laborer\u2013General"):
            self.l["classification"] = text
            self.assertEqual(run(self.d).findings, [], text)

    def test_wrapped_classification_name(self):
        self.d["classifications"][0]["name"] = "Cement Mason/Concrete Finisher"
        self.l["classification"] = "Cement Mason/ Concrete Finisher"
        self.assertEqual(run(self.d).findings, [])

    def test_apprentice(self):
        self.l.update(status="RA", level="2nd year", apprentice_percent=60, st_rate=13.50,
                      ot_rate=20.25)
        c = self.has("FIX", "box 4 is not checked")
        self.assertEqual(c.shortage, 0)
        self.l["st_rate"] = 12.50
        self.has("FIX", "$1.00 an hour short")
        self.has("FIX", "The apprentice's terms call for")

    def test_apprentice_without_percent(self):
        self.l.update(status="RA", level="2", st_rate=12)
        self.has("NOT CHECKED", "percentage for this level")

    def test_unknown_classification(self):
        self.l["classification"] = "Framer"
        self.has("NOT CHECKED", "not among the wage determination rates")

    # page 2
    def test_boxes(self):
        self.s["boxes"].update({"2": False, "5": False})
        self.has("FIX", "Not checked: box 2.")
        self.has("FIX", "box 5 is not checked")

    def test_plans(self):
        self.s["fringe_plans"][0]["funded"] = False
        self.has("REVIEW", "unfunded")
        self.s["fringe_plans"] = []
        self.has("FIX", "no plan is listed")

    def test_missing_page_2_figures_are_not_facts(self):
        self.s.update(fringe_plans=None, signed=None)
        c = run(self.d)
        self.assertEqual({f["level"] for f in c.findings}, {"NOT CHECKED"})

    def test_funded_as_text(self):
        self.s["fringe_plans"][0]["funded"] = "Funded"
        self.assertEqual(run(self.d).findings, [])

    def test_signed_before_the_fixes(self):
        self.l["ot_rate"] = 22.50
        self.has("REVIEW", "boxes 1 and 6 may not be true")
        self.s["signed"] = False
        self.none("already signed")

    # heading and input
    def test_messy_text(self):
        self.d["header"].update(payroll_no="4 (Final)", week_ending="06/20/2026")
        self.assertEqual(run(self.d).findings, [])
        self.w["other_hours"] = " "
        self.has("NOT CHECKED", "Hours on other work were not given")
        self.l["col_6b"] = "N/A"
        self.has("NOT CHECKED", "Column 6B was not given")
        self.d["header"]["payroll_no"] = "Final"
        self.has("NOT CHECKED", "sequence was not checked")

    def test_heading(self):
        self.d["header"].update(payroll_no=6, week_ending="2026-06-21")
        self.has("FIX", "Payroll 6 follows payroll 3")
        self.has("FIX", "the week ending date is 2026-06-21")

    def test_nulls_do_not_pass_silently(self):
        for key in ("st_rate", "ot_rate", "gross_project", "total_hours"):
            d = good()
            d["workers"][0]["lines"][0][key] = None
            self.assertTrue([f for f in run(d).findings if f["level"] == "NOT CHECKED"], key)

    def test_misspelled_field(self):
        self.l["straight_rate"] = 1
        self.has("NOT CHECKED", "straight_rate")

    def test_bad_input(self):
        for change in ({"st": [1, 2]}, {"st_rate": "abc"}, {"st_rate": "NaN"},
                       {"st_rate": True}):
            d = good()
            d["workers"][0]["lines"][0].update(change)
            with self.assertRaises(cp.InputError):
                run(d)

    def test_empty(self):
        with self.assertRaises(cp.InputError):
            run({})


if __name__ == "__main__":
    unittest.main()
