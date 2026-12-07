# AI Log

## Tools and What I Used Them For

- **Claude Code** (Anthropic), in VS Code, for most of the work:
  - planning the pipeline from the problem statement and data dictionary
  - writing the code and the tests
  - running the pipeline, the tests and the evaluation
  - building the review app
  - drafting the documentation

  I read and tested what it produced, asked it to explain every module in plain terms, and
  made the decisions that change what a user sees, such as how statuses are shown, what the
  app may lock, and when to push and merge.
- **qwen/qwen3.8-27b** on Groq is the model inside the tool. It drafts the notes. It was not
  used to write code.

## Where the AI Was Wrong, or Where I Changed Its Output

**1. It nearly let git change the task files.**
The first repository setup allowed git to convert line endings in `data/`, although the problem
statement says the files must never be edited. This was caught while checking the first commit.
**Fix:** a `.gitattributes` rule (`data/** -text`) keeps every data file byte for byte as received.

**2. Keyword matching inside words.**
The offline drafter tagged "I worked in a fabrication shop" as `textiles`, because "fabric" is
inside "fabrication". Sample S19 in the labelled data expects `metalwork`, which showed the
mistake.
**Fix:** whole-word matching, and a test for exactly that sentence.

**3. Its first scan of the data missed an attack.**
The first summary of the data quirks listed bad JSON, duplicates and injected instructions, but
missed HTML and script code hidden in line 72 (an `<img onerror=...>` in the project idea) and
line 181 (a `<script>` in the name and email). It was found later on a closer read of the data.
**Fix:** the guard flags markup for a person, and the review app shows all applicant text as
plain text, never as HTML.

**4. It did not expect a "token bomb".**
In the first full model run, one application (line 59) had a field so long that the provider
refused the request as too large.
**Fix:** fields over 1,500 characters are shortened before sending, keeping the start and the end.

**5. Error messages leaked an account ID.**
After the first model run, `run_info.json` contained the provider's error text, including our
Groq organisation ID. It was noticed when checking the file after the run.
**Fix:** IDs are redacted from every error message, and committed files are scanned for IDs and
keys.

**6. The evaluation could lose its work.**
The first evaluation script saved results only at the very end. When the free tier slowed down
and the run was stopped, 79 finished drafts were lost.
**Fix:** each run is saved as soon as it finishes, and `--resume` continues from there.

**7. It misjudged the daily token budget, twice.**
It said "Groq is up" because a test call worked and the request counter looked fine. But Groq's
daily token limit is not shown in its replies, and the evaluation ran out of tokens almost at
once, so 86 of 90 drafts fell back to the offline drafter. A day later it miscounted again,
forgetting that tokens used that morning still counted for 24 hours. The report's own warning
and the log showed it.
**Fixes:**
- a daily-limit reply now switches the model off at once, instead of waiting
- `--resume` no longer reuses runs that contain fallback drafts, which would have mixed offline
  results into the model's score
- a second key for the same model can take over

**8. A bug in its own second-key change.**
After adding the second key, `run_info.json` would have named the second client as the backup
model. That client is now the second key, so the file would have said the backup was qwen
instead of Gemini. It was caught on a read-through of the change, before any real run used it.
**Fix:** the backup is the first client with a different model, with a test.

**9. The review list called 161 of 205 applications "fail".**
The first version of the app showed one red "fail" for any failed rule check. When I looked at
it, almost every application was red, and 155 of them only lacked an induction, which is what
staff book anyway. I asked why and changed the design. The list now shows Blocked, Unclear,
Needs induction or Ready, and one blocked area no longer blocks the rest. `rule_checks.csv`
keeps the spec's words. I also rejected its first page design as looking like a spreadsheet and
had it redesigned.

**10. Hidden characters and a wrong guess about animation.**
- When it changed the page's labels, its edit script turned the regex `\b` into an invisible
  backspace character, so "3d printing" was never capitalised. It spotted this in a screenshot,
  rewrote the pattern, and scanned every file for other hidden characters.
- The collapsible side panel snapped open and shut on my computer instead of sliding. The cause
  was an accessibility rule it had added. Windows has animation effects turned off on my PC, and
  the rule switched off all animation. Frame-by-frame measurement showed it. The fix drops only
  the movement effects for "reduce motion", while the short panel animation stays.

**11. A clean-up command that was too broad.**
To stop a test server, it first wrote a command that would have stopped every Python process on
my computer. The tool's safety check blocked it. It rewrote the test server to shut itself down,
and since then it stops processes only by the port they use.
