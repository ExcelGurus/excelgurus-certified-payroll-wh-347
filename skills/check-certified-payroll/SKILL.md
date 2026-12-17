---
name: check-certified-payroll
description: Check a weekly certified payroll or Form WH-347 for mistakes before it is signed, or explain how to fill the form in. Use when the user mentions certified payroll, WH-347, Davis-Bacon or prevailing wage payroll, a wage determination's basic rate and fringe, cash in lieu of fringe, columns 6A to 9, the Statement of Compliance, or a payroll that an agency or prime contractor sent back.
---

# Check a certified payroll

Help the person who prepares or signs a weekly certified payroll on a federal or federally assisted construction contract find mistakes before it goes out. The rules here are for the WH-347, Rev. January 2025.

## If the question is about the form

Answer from [references/form-columns.md](references/form-columns.md) and [references/pay-rules.md](references/pay-rules.md), and name the source given there. If the answer is not in them, say so and point to DOL's instructions or the contracting officer. State prevailing wage laws and service contracts (SCA) have other rules; say that this skill does not cover them.

## If there is a payroll to check

1. **Protect the workers first.** If a full Social Security number is in what the user shares, say so and do not repeat it. A weekly payroll carries only an identifying number, such as the last four digits.
2. **Read the payroll** from whatever the user has: a PDF, a spreadsheet, a photo or typed figures. Do not correct or fill in a figure while reading. Copy what is there.
3. **Get the wage determination figures** for each classification: basic hourly rate and fringe. Ask for them if they are missing. Never supply a rate from memory, and never look for one that "should" apply: the contract decides which determination and revision count.
4. **Ask, once and together, only for what is missing and matters:**
   - Does the contract include the Contract Work Hours and Safety Standards Act overtime clause?
   - Did any worker have hours on other jobs that week?
   - For an apprentice: the percentage for their level that applies at the project's location, and the program's fringe if it sets one.

   If the user does not know, carry on. The checker lists what it could not check.
5. **Build the input** described in [references/input-format.md](references/input-format.md). Use `0` where the form shows none, and `null` where a figure is missing or cannot be read. The two mean different things.
6. **Run the checker**, `scripts/check_payroll.py` beside this file, with the input saved in a temporary folder outside the user's project:

   ```
   python "${CLAUDE_SKILL_DIR}/scripts/check_payroll.py" "<temporary folder>/payroll.json"
   ```

   If `${CLAUDE_SKILL_DIR}` is not filled in, use the path of this skill's folder. The input holds names and pay, and so do any page pictures or text files you made from the payroll. Delete the ones you made once the report is done, and nothing else. If you cannot, tell the user where they are.

   It uses only the Python standard library, sends nothing anywhere and writes no file. If `python` is not found, try `python3`. If Python is not available, work through `references/pay-rules.md` by hand, show the arithmetic, and say the checker was not run.
7. **Check your own reading.** For each FIX finding, look at the source again. If you misread a figure, correct the input and run it again. If you could not read something, say which worker and column.

## Report the result

Start with the answer: how many things to fix before signing, and the estimated shortage if there is one. Count causes, not lines: if two findings come from one mistake, such as fringe left off the overtime hours, report it once. The number in your first line must equal the number of items you list under Fix. Then list:

- **Fix before signing:** worker, column, what is shown, what it should be, and the rule.
- **Needs a person to decide:** what the question is and who can answer it.
- **Not checked:** what was missing, and what the checker cannot see: whether each classification fits the work, the apprentice ratio, tax amounts, and whether the rates given match the determination.

Keep the checker's figures as given. If you work out a figure it does not print, show the arithmetic. If a finding says an amount is not in the estimate, report that amount too. Offer a corrected set of figures only if the user wants one, and mark it as a proposal for them to confirm against their records.

## Limits

- Say "no mistakes found in what was checked", never that a payroll is compliant, approved or certain to be accepted.
- Do not decide which classification fits the work. Compare the work description with the determination if asked, and send the question to the contracting officer.
- Never change hours, rates or classifications to make a finding go away. If workers were paid too little, the remedy is to pay them, then correct the payroll before it is signed or file a corrected one if it was already sent. Changing the record alone is not a remedy.
- Do not sign, date or check the Statement of Compliance for anyone. A false statement can bring civil or criminal penalties, so the signer has to know the facts are true.
- Close with one line: this is a check of the figures provided, not legal advice, and the signer is responsible for the payroll.
