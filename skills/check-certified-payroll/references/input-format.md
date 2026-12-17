# Input for the checker

One JSON file per payroll. `python "<this skill's folder>/scripts/check_payroll.py" --template` prints an empty one.

Use `0` for "none" and `null` for "missing or unreadable". Figures may be numbers or text such as `"$1,234.50"`. Dates are `YYYY-MM-DD`. `python "<this skill's folder>/scripts/check_payroll.py" "<temporary folder>/payroll.json"` runs the check.

| Field | Meaning |
|---|---|
| `cwhssa_applies` | `true` or `false` for the contract's overtime clause, `null` if unknown |
| `header` | The heading fields. `previous_payroll_no` is optional and tests the sequence. `prime_or_sub` is `"prime"` or `"sub"`. Leave `header` out if only the figures are being checked |
| `days` | The seven dates over column 4, in the form's order |
| `classifications` | From the wage determination: `name`, `basic`, `fringe` (hourly) |
| `workers[].entry_no`, `name` | Columns 1A and 1B to 1D. `name` is one text, such as `"Pat Ames"` |
| `workers[].other_hours` | Hours on other work that week, `0` if none, `null` if not known |
| `workers[].id` | Column 1E. If a full SSN is shown, do not copy it: write `"full SSN shown"` and report it |
| `workers[].gross_all_work`, `net` | Columns 7B and 9 |
| `workers[].deductions` | Column 8: `tax`, `fica`, `other`, `other_description`, `total` |
| `lines[]` | One per classification row |
| `lines[].status`, `level` | Column 2: `J` or `RA`, and the apprentice's level |
| `lines[].apprentice_percent` | The percentage that applies at the project's location, such as `60` |
| `lines[].apprentice_fringe` | The program's hourly fringe, if it sets one |
| `lines[].st`, `ot` | Seven daily figures each |
| `lines[].total_hours` | Column 5, straight and overtime together |
| `lines[].st_rate`, `ot_rate` | Column 6A |
| `lines[].fringe_credit_rate` | Total hourly credit from page 2. If not given, it is worked back from 6B |
| `lines[].cash_fringe_rate` | Hourly cash in lieu. If not given, it is worked back from 6C |
| `lines[].col_6b`, `col_6c` | Weekly totals as shown |
| `lines[].gross_project` | Column 7A |
| `statement.boxes` | `"1"` to `"6"`, `true` or `false` |
| `statement.apprenticeship_programs` | List of `{"name", "registered_with", "classification"}`, `[]` if none is listed |
| `statement.fringe_plans` | List of `{"name", "type", "number", "funded"}`. `funded` is `true`, `false`, or `null` if neither is marked. Write `[]` if the table is empty |
| `statement.official`, `signed`, `date` | Name and title, `true` or `false`, date signed |

Copy each classification in the payroll's own words, on one line even if the form wraps it. The checker ignores differences in case, spacing and punctuation. If the words differ from the determination's, tell the user. Where both plainly mean the same classification, say so, give the determination entry the payroll's wording and run the check again, so pay is still compared. Where that is not plain, leave it unmatched.

If a payroll runs to more than one sheet, put every worker in one file. One person is one `workers` entry, with a `lines` entry for each row, even when the rows are on different sheets: otherwise hours past 40 are missed. Enter the statement once if the sheets agree; if they do not, report the difference.
