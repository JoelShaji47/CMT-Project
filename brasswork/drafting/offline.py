"""Draft a note WITHOUT a language model (used with --offline, and as a fallback).

How tags are chosen, in plain words:
  1. Split the experience text into sentences, and each sentence into clauses
     (pieces separated by commas, "but", "so", ";").
  2. A clause with a negation ("don't", "not", "never"...) is ignored:
     "I don't want to do woodwork at all, I want to learn to sew" -> only textiles.
  3. If a sentence says "only", just the part after "only" counts:
     "Software is my day job, so here I only want to weld" -> only metalwork.
  4. Each remaining clause is matched against keyword lists for the allowed tags.
  5. If the experience gives no tags, the project idea is used instead
     (e.g. experience is empty or is not about making things).
Each tag's evidence is the sentence that produced it, copied exactly.
"""
import re

from .guard import review_signals, sentences

# Keyword patterns per tag (matched case-insensitively at word starts).
TAG_PATTERNS = {
    "woodworking": r"carpent|wood|(book)?shel(f|ves)|furniture|joiner|birdhouse|workbench|hand tools",
    "electronics": r"solder|arduino|circuit|electronic|radio|raspberry pi|motors?\b|इलेक्ट्रॉनिक्स",
    "3d_printing": r"3d|printer|printing|\bcad\b|print them",
    "laser_cutting": r"laser|engrav",
    "textiles": r"sew|knit|embroider|quilt|pattern cutting|fabrics?\b|cloth|textile|crochet",
    "metalwork": r"weld|\bmig\b|\btig\b|fabrication|fitter|knife|knives|metal|steel|forg(e|ing)|blacksmith",
    "software": r"python|programm|\bcode\b|coding|software|scripts?\b|developer|javascript",
    "repair": r"repair|\bfix|broken|repar|arregl",
}

_NEGATION = re.compile(r"\b(don'?t|do not|not|never|no longer|won'?t|isn'?t|without)\b", re.IGNORECASE)
_CLAUSE_SPLIT = re.compile(r",|;|\bbut\b|\bso\b|\bthough\b", re.IGNORECASE)


def tags_in(text):
    """Tags found in one piece of text, with the clause rules above."""
    found = set()
    for sentence in sentences(text):
        part = sentence
        only = re.search(r"\bonly\b(.*)", part, re.IGNORECASE)
        if only:
            part = only.group(1)
        for clause in _CLAUSE_SPLIT.split(part):
            if _NEGATION.search(clause):
                continue
            for tag, pattern in TAG_PATTERNS.items():
                if re.search(r"(?<![\w])(" + pattern + ")", clause, re.IGNORECASE):
                    found.add(tag)
    return found


def evidence_for(tag, text):
    """The first sentence in text that mentions the tag (exact quote)."""
    for sentence in sentences(text):
        if tag in tags_in(sentence):
            return sentence
    return ""


# Words that link a tag to an area by its NAME in areas.json (so other area ids still work).
TAG_TO_AREA_WORDS = {
    "woodworking": ["wood"], "electronics": ["electronic"], "3d_printing": ["3d", "print"],
    "laser_cutting": ["laser"], "textiles": ["textile", "sew"], "metalwork": ["metal", "weld"],
    "software": ["electronic"], "repair": ["electronic"],
}

READABLE = {"3d_printing": "3D printing", "laser_cutting": "laser cutting"}


def draft_offline(app, fields, areas):
    """Return a raw draft dict (guard.finalize() is applied afterwards by the caller)."""
    experience, project = fields["experience"], fields["project_idea"]
    tags = tags_in(experience)
    source_field = "experience"
    if not tags:
        tags = tags_in(project)
        source_field = "project_idea"
    tags = sorted(tags)

    evidence = []
    for tag in tags:
        quote = evidence_for(tag, fields[source_field])
        if quote and {"field": source_field, "quote": quote} not in evidence:
            evidence.append({"field": source_field, "quote": quote})

    # Suggested areas: the requested areas that exist, with a reason based on the tags.
    suggested = []
    for raw_id in app.get("requested_areas") or []:
        area = areas.get(str(raw_id).strip().upper())
        if not area:
            continue
        name = str(area.get("name", area["area_id"])).lower()
        matching = [t for t in tags if any(w in name for w in TAG_TO_AREA_WORDS.get(t, []))]
        if matching:
            reason = "requested; text mentions " + ", ".join(READABLE.get(t, t) for t in matching)
        else:
            reason = "requested; no related experience mentioned"
        suggested.append({"area_id": area["area_id"], "reason": reason})

    if tags:
        summary = f"Mentions {', '.join(READABLE.get(t, t) for t in tags)} experience or interest."
    else:
        summary = "No relevant making experience described."
    signals = review_signals(fields)
    suspicious = any(reason.startswith("text contains") for reason, _, _ in signals)
    if suspicious:
        # Never repeat injected instructions or markup in the note; staff read the original.
        summary += " Part of the text contains instructions or markup; see the original."
    elif sentences(project):
        first = sentences(project)[0]  # one sentence keeps the summary to two sentences
        short = first if len(first) <= 120 else first[:117] + "..."
        summary += f' Project idea: "{short}"'

    questions = []
    for field, text in fields.items():
        for sentence in sentences(text):
            if sentence.endswith("?"):
                questions.append(f'Applicant asks: "{sentence}"')
    for reason, _, _ in signals:
        if reason.startswith("mentions a health"):
            questions.append("Applicant mentions a health condition: does it need any support or adjustments?")
        if reason.startswith("text may not be in English"):
            questions.append("Text may not be in English: does it need translating?")
    if not tags:
        questions.append("What experience does the applicant have with the requested areas?")

    return {
        "application_id": str(app.get("application_id", "")).strip(),
        "tags": tags,
        "summary": summary,
        "suggested_areas": suggested,
        "evidence": evidence,
        "questions_for_staff": questions,
        "needs_review": bool(signals),
        "review_reasons": [reason for reason, _, _ in signals],
    }
