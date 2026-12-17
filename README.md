# Certified Payroll (WH-347) Checker

Checks a weekly certified payroll (Form WH-347, January 2025 revision) for mistakes before you sign it, and answers questions about how to fill the form in. For contractors and subcontractors on federal and federally assisted construction work under the Davis-Bacon Act.

## What it checks

- Wage plus fringe against the wage determination rates you give it, for each worker and classification
- Overtime past 40 hours: the base rate, and fringe on every hour
- Columns 4 to 9: hours, fringe totals, gross, deductions and net pay
- The Statement of Compliance against page 1: boxes, fringe plans and apprentices
- Full Social Security numbers, which must not be on a weekly payroll

Each finding names the worker, the figure and the rule, and is marked as something to fix, something to review, or something that could not be checked.

## Try it

- "Check this certified payroll before I sign it. The determination is 22.50 plus 8.10 for a carpenter." (attach the PDF or spreadsheet)
- "The prime sent back our WH-347 and said column 6C is wrong. What goes there?"
- "A carpenter worked 44 hours and gets the fringe in cash. What should 6A, 6C and 7A show?"

## What it does with your data

The plugin is instructions for Claude and one Python script. Claude saves the payroll's figures, names and pay included, to a temporary file for the script to read, and is told to delete it after the report. The script prints its findings. It uses only Python's standard library, opens no network connection, installs nothing and writes no file. ExcelGurus receives nothing. Your conversation with Claude, including any payroll you attach, is handled under your own Claude account's terms. Remove full Social Security numbers before you share a payroll.

## Limits

- You supply the wage determination rates. It does not look them up.
- It does not decide whether a classification fits the work, or test apprentice ratios.
- Federal Davis-Bacon rules only. State prevailing wage laws and service contracts (SCA) differ.
- No findings does not mean a payroll will be accepted. The person who signs is responsible for it.
- This is not legal advice.

The rules come from the Department of Labor's WH-347 instructions and 29 CFR parts 3, 5 and 778, DOL's Prevailing Wage Resource Book and FAR 22.305, read on December 16 and 17, 2026.

## Who makes it

ExcelGurus, LLC, which also sells certified payroll software for Excel. The plugin is free and works without it. ExcelGurus is not affiliated with, endorsed by, or acting for the U.S. Department of Labor or Anthropic.

Questions and problems: https://excel-gurus.com/support/

## License

MIT. See [LICENSE](LICENSE).
