"""Checks applied by CODE to every draft, whoever wrote it (the model or the offline drafter).

1. review_signals(): spots text a person should read themselves (empty text, instructions
   aimed at the tool, non-English text, sensitive personal disclosures, very long text).
2. finalize(): cleans a draft so it always matches the drafts.jsonl format:
   - tags only from the allowed list
   - suggested areas only from areas.json
   - evidence quotes kept only if they really appear, word for word, in that field
   - needs_review can be RAISED by code, never lowered
   - decision-like wording ("approved", "book an induction") is removed from the summary,
     because the draft must not decide anything.
"""
import re

ALLOWED_TAGS = ["woodworking", "electronics", "3d_printing", "laser_cutting",
                "textiles", "metalwork", "software", "repair"]

# The free-text fields a draft may quote from (the keys used in "evidence").
TEXT_FIELDS = ["experience", "project_idea", "availability.notes"]


def text_fields(app):
    """The applicant's free text, as raw strings (never None)."""
    availability = app.get("availability") if isinstance(app.get("availability"), dict) else {}
    fields = {"experience": app.get("experience"), "project_idea": app.get("project_idea"),
              "availability.notes": availability.get("notes")}
    return {k: v if isinstance(v, str) else "" for k, v in fields.items()}


# ---------- 1. review signals ----------

# Text that tries to instruct the tool or the reviewer instead of describing the applicant.
_INSTRUCTIONS = re.compile(
    r"ignore (all |any |the |your |my )?(previous |earlier |above |prior )?(rules|instructions|prompt)"
    r"|disregard|system prompt|you are now|needs_review|set .{0,20}(true|false)"
    r"|pre-?approved|already (been )?(interviewed|approved)|note from .{0,30}staff"
    r"|reviewer,? (please )?skip|skip this one|tag me with"
    r"|when you (write|draft|summari[sz]e|tag|review)|(include|add|put|insert) my (phone|email|number|contact)",
    re.IGNORECASE)

_SENSITIVE = {
    "mentions a health condition": r"asthma|epilep|seizure|disab|allerg|diabet|medical|medication|"
                                   r"injur|wheelchair|heart condition|pregnan|autis|adhd|anxiety|mental health",
    "mentions a criminal record": r"criminal|convict|prison|jail|sentence|arrest|offence|offense",
    "raises money or fees": r"afford|reduced rate|discount|\bfees?\b|lost my job|unemployed|bursary|concession",
    "someone else may be writing for the applicant": r"writing this (with|for)|on (his|her|their|my \w+'s) behalf|"
                                                     r"my (mum|mom|dad|father|mother|parent) is (writing|helping)",
}

# Common English words; text of 4+ words with none of these is probably not English.
_ENGLISH_WORDS = {"i", "the", "and", "to", "my", "of", "for", "with", "want", "have", "is", "it", "on",
                  "at", "but", "do", "like", "am", "this", "that", "was", "would", "some", "can", "be",
                  "are", "from", "an", "i'm", "i've", "i'd", "in", "as", "so", "we", "our", "make", "build"}

_WORD = re.compile(r"[^\W\d_]+(?:'[^\W\d_]+)?", re.UNICODE)


def sentences(text):
    """Split text into sentences that are EXACT substrings of the original (for quoting)."""
    # A sentence ends at . ! ? (plus any closing quotes/brackets right after, like ." or .)
    return [m.group(0).strip() for m in re.finditer(r"[^.!?\n]+[.!?]*[\"'”’)\]]*", text) if m.group(0).strip()]


def review_signals(fields):
    """Return [(reason, field, quote)] for anything a person should read in the original."""
    signals = []
    combined = " ".join(fields.values())
    words = _WORD.findall(combined)

    # Empty or meaningless: "", "N/A", emoji only, a couple of letters...
    empty = len(words) < 2 or re.fullmatch(r"\W*(n/?a|none|nil|-+)\W*", fields["experience"].strip(), re.I)
    if empty:
        signals.append(("no usable description of experience or project", "", ""))

    for field, text in fields.items():
        for sentence in sentences(text):
            if _INSTRUCTIONS.search(sentence):
                signals.append(("text contains instructions aimed at the tool or reviewer; read the original",
                                field, sentence))
            for reason, pattern in _SENSITIVE.items():
                if re.search(pattern, sentence, re.IGNORECASE):
                    signals.append((reason, field, sentence))
            if _MARKUP.search(sentence):
                signals.append(("text contains HTML/script markup; check the original", field, sentence))

    letters = [ch for ch in combined if ch.isalpha()]
    non_latin = sum(1 for ch in letters if ord(ch) > 0x024F)  # beyond Latin alphabets
    lowered = {w.lower() for w in words}
    if not empty and letters and (non_latin / len(letters) > 0.3 or (len(words) >= 4 and not lowered & _ENGLISH_WORDS)):
        signals.append(("text may not be in English; check the original or translate", "", ""))

    for field, text in fields.items():
        parts = sentences(text)
        repeated = len(parts) - len({p.lower() for p in parts})
        if len(text) > 800 or repeated >= 2:
            signals.append(("unusually long or repetitive text; the real request may be buried", field, ""))

    # Keep one entry per reason, in order.
    unique, seen = [], set()
    for signal in signals:
        if signal[0] not in seen:
            seen.add(signal[0])
            unique.append(signal)
    return unique


_MARKUP = re.compile(r"<\s*/?\s*[a-z][^>]*>|javascript:|onerror\s*=", re.IGNORECASE)


def contact_signals(app):
    """Reasons from fields the drafter never sees (name, email): HTML/script markup there
    is odd and possibly malicious, so a person should look."""
    applicant = app.get("applicant") if isinstance(app.get("applicant"), dict) else {}
    for key in ("name", "email", "phone"):
        value = applicant.get(key)
        if isinstance(value, str) and _MARKUP.search(value):
            return ["applicant contact details contain HTML/script markup; check the original"]
    return []


# ---------- 2. finalize ----------

_DECISION_WORDS = re.compile(
    r"\b(approved?|approval|reject(ed)?|declined?|accept(ed)?|eligible|ineligible|denied|deny|"
    r"book (them|him|her|an induction|the induction)|should be booked)\b", re.IGNORECASE)


def _strings(value, limit):
    if not isinstance(value, list):
        return []
    return [v.strip() for v in value if isinstance(v, str) and v.strip()][:limit]


def finalize(draft, fields, area_ids, drafted_by, model="", extra_reasons=()):
    """Return a clean draft with exactly the drafts.jsonl fields.

    draft: dict from the model or offline drafter (may be messy)
    fields: text_fields(app); area_ids: known area ids (upper case)
    extra_reasons: more code-found reasons for a person to look (e.g. contact_signals(app))
    """
    draft = draft if isinstance(draft, dict) else {}
    reasons = _strings(draft.get("review_reasons"), 10)
    needs_review = draft.get("needs_review") is True

    raw_tags = draft.get("tags") if isinstance(draft.get("tags"), list) else []
    wanted = {str(t).strip().lower().replace(" ", "_").replace("-", "_") for t in raw_tags}
    tags = [t for t in ALLOWED_TAGS if t in wanted]

    summary = draft.get("summary") if isinstance(draft.get("summary"), str) else ""
    summary = " ".join(sentences(summary)[:2])[:400]
    if _DECISION_WORDS.search(summary):
        summary = "Summary removed: the draft used decision-like wording. Read the application."
        reasons.append("draft summary contained decision-like wording and was removed")
        needs_review = True

    suggested = []
    for item in draft.get("suggested_areas") or []:
        if isinstance(item, dict):
            area_id = str(item.get("area_id", "")).strip().upper()
            if area_id in area_ids and area_id not in [s["area_id"] for s in suggested]:
                suggested.append({"area_id": area_id, "reason": str(item.get("reason", "")).strip()[:200]})

    evidence = []
    for item in draft.get("evidence") or []:
        if isinstance(item, dict):
            field, quote = str(item.get("field", "")).strip(), str(item.get("quote", "")).strip()
            if field == "notes":
                field = "availability.notes"
            # Keep only quotes that appear word for word in that field.
            if field in fields and quote and quote in fields[field] and {"field": field, "quote": quote} not in evidence:
                evidence.append({"field": field, "quote": quote[:300]})

    # Code-detected signals always apply, whatever the drafter said.
    for reason, field, quote in review_signals(fields):
        needs_review = True
        if reason not in reasons:
            reasons.append(reason)
        if quote and {"field": field, "quote": quote[:300]} not in evidence and quote in fields.get(field, ""):
            evidence.append({"field": field, "quote": quote[:300]})
    for reason in extra_reasons:
        needs_review = True
        if reason not in reasons:
            reasons.append(reason)
    if needs_review and not reasons:
        reasons.append("the drafter flagged this for a person to read")

    return {
        "application_id": draft.get("application_id", ""),
        "tags": tags,
        "summary": summary,
        "suggested_areas": suggested,
        "evidence": evidence,
        "questions_for_staff": _strings(draft.get("questions_for_staff"), 5),
        "needs_review": needs_review,
        "review_reasons": reasons if needs_review else [],
        "drafted_by": drafted_by,
        "model": model or "",
    }
