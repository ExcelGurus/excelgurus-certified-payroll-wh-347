# Certified Payroll (WH-347) Checker

Check a weekly certified payroll (Form WH-347, January 2025 revision) before you sign it, and get answers on how to fill the form in. For contractors and subcontractors on federal and federally assisted construction work under the Davis-Bacon Act.

Give Claude your payroll as a PDF, a scan, a spreadsheet or typed figures, with the rates from your wage determination. You get a list of what to fix before signing, with the worker, the column, the figure it should be and the rule behind it.

## What it checks

- Wage plus fringe against the wage determination rates you give it, for each worker and classification
- Overtime past 40 hours: the base rate, two classifications in one week, and fringe on every hour
- Columns 4 to 9: hours, fringe totals, gross, deductions and net pay
- The Statement of Compliance against page 1: boxes, fringe plans and apprentices
- Full Social Security numbers, which must not be on a weekly payroll

Each finding is marked as something to fix, something for a person to decide, or something that could not be checked.

## Try it

These use made-up figures, so you can paste them as they are.

**1. Check a payroll**

> Check this certified payroll line before I sign it. Carpenter, journeyworker, 8 hours Monday to Friday plus 4 overtime hours on Saturday, nothing on other jobs. Column 6A shows 22.50 and 33.75. No benefit plan, so 6B is 0. Column 6C shows 324.00 and 7A shows 1,359.00. The determination is 22.50 plus 8.10, and the contract has the overtime clause.

You should see that the cash fringe was left off the 4 overtime hours: 6C should be 356.40, so the worker is 32.40 short.

**2. Fill in a line**

> A carpenter worked 44 hours this week, all on this project, and gets the whole fringe in cash. The determination is 22.50 plus 8.10. What should columns 6A, 6B, 6C and 7A show?

You should see 22.50 and 33.75 in 6A, 0 in 6B, 356.40 in 6C and 1,391.40 in 7A.

**3. Ask about the form**

> The prime sent back our WH-347 because box 5 on the Statement of Compliance was not checked. We pay the fringe in cash, not to a plan. Do we check it?

You should see that box 5 covers fringe paid in cash as well as to plans.

## Install

- **Claude on the web or the desktop app:** go to Customize > Plugins, find Certified Payroll (WH-347) Checker, and select Add.
- **Claude Code:** `/plugin install excelgurus-certified-payroll-wh-347 --marketplace ExcelGurus/excelgurus-certified-payroll-wh-347`

Then start a new chat and ask about your payroll. You do not need to name the plugin.

## How it works and what it does with your data

The plugin is one skill (written instructions for Claude), three reference files and one Python script.

1. Claude reads the payroll you share. For a scan it may make temporary pictures of the pages.
2. Claude saves the figures, names and pay included, to a temporary file for the script.
3. The script does the arithmetic and prints its findings. It uses only Python's standard library, opens no network connection, installs nothing and writes no file.
4. Claude is told to delete the temporary files after the report, or to tell you where they are.

The plugin sends nothing to ExcelGurus or anyone else, and ExcelGurus never sees your payroll. Your conversation with Claude, including any payroll you attach, is handled under your own Claude account's terms. Remove full Social Security numbers before you share a payroll.

## Limits

- You supply the wage determination rates. It does not look them up.
- It does not decide whether a classification fits the work, or test apprentice ratios.
- Federal Davis-Bacon rules only. State prevailing wage laws and service contracts (SCA) differ.
- Claude can misread a scan. Compare each finding with your own records before you change anything.
- No findings does not mean a payroll will be accepted. A person who knows the payroll has to review the result, and the person who signs is responsible for it.
- This is not legal advice.

The rules come from the Department of Labor's WH-347 instructions, 29 CFR parts 3, 5 and 778, DOL's Prevailing Wage Resource Book and FAR 22.305, read on December 16 and 17, 2026.

## If something goes wrong

- **Claude answers without checking the figures:** ask it to "use the certified payroll checker".
- **It says the checker could not run:** the script needs Python, which Claude's code execution provides. Turn that on in your Claude settings. Without it, Claude works through the same rules by hand and says so.
- **Pay was "not compared":** a rate is missing, or the classification's name differs from the one you gave. Give the rate, or say which classification it is.
- **A figure was misread:** say what the figure is and ask for the check again.

Questions, problems and security reports: https://excel-gurus.com/support/. Please do not send a real payroll with a report; made-up figures that show the problem are enough.

## Who makes it

ExcelGurus, LLC, which also sells certified payroll software for Excel. The plugin is free and works without it. ExcelGurus is not affiliated with, endorsed by, or acting for the U.S. Department of Labor or Anthropic.

## License

MIT. See [LICENSE](LICENSE).
