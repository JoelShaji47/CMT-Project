# AI Log

## Tools and What I Used Them For

- **Claude Code** (in VS Code) as a coding assistant. I used it to write first versions of the
  code, tests and documentation, to run commands, and to explain parts of the code I wanted to
  understand better. I reviewed and tested every change, and the design decisions were mine,
  including what the review app shows, how application statuses work, and how the work was
  split into branches and pull requests.
- **qwen/qwen3.8-27b** (on Groq) as the language model inside the tool. It drafts the reviewer
  notes and was not used to write any code.

## Where the AI Was Wrong, or Where I Changed Its Output

**1. The review list marked almost every application as "fail".**
The first version of the review app showed a red "fail" for any failed rule check, so 161 of
205 applications looked failed. When I used the app I saw that 155 of them only lacked an
induction, which staff book anyway. I changed the design so the list shows Blocked, Unclear,
Needs induction or Ready, and one blocked area no longer blocks the whole application.
`rule_checks.csv` keeps the original `pass`, `fail` and `unclear` results. I also rejected the
first page design, which looked like a spreadsheet, and had it redesigned.

**2. The daily token limit was misjudged.**
The AI reported that Groq was available because a test call worked. Groq's daily token limit is
not shown in its replies, and the evaluation ran out of tokens almost at once, so 86 of 90
drafts fell back to the offline drafter. The warning in the evaluation report showed this.
**Fix:** I set up a second API key from another Groq account for the same model, used when the
first key reaches its limit. A daily-limit reply now stops calls to that key at once, and
`--resume` redoes any run that contains fallback drafts.

**3. Keyword matching inside words.**
The offline drafter tagged "I worked in a fabrication shop" as `textiles`, because "fabric" is
inside "fabrication". The evaluation showed it, since sample S19 expects `metalwork`.
**Fix:** whole-word matching, and a test for that sentence.

**4. An oversized field was sent to the model.**
In the first full model run, one application (line 59) had a field so long that the provider
refused the request. It showed up in the errors recorded in `run_info.json`.
**Fix:** fields over 1,500 characters are shortened before sending, keeping the start and the end.

**5. Error messages exposed an account ID.**
Checking `run_info.json` before committing showed that the provider's error text included our
Groq organisation ID.
**Fix:** IDs are removed from every error message, and output files are scanned for IDs and keys
before they are committed.
