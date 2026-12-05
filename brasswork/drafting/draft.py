"""Draft ONE application: with the model(s) we have, otherwise offline.

Used by the pipeline (cli.py) and by the evaluation script, so both measure the same thing.
clients is a list tried in order: the main model, then an optional backup provider.
If every model fails (network down, rate limit, garbage reply), this application gets an
offline draft marked drafted_by="offline-fallback" and the run carries on.
"""
import time

from .guard import contact_signals, finalize, text_fields
from .offline import draft_offline
from .prompt import build_messages


def requested_area_list(app, areas):
    """[{"area_id", "name"}] for requested areas that exist in areas.json (for the prompt)."""
    result = []
    for raw_id in app.get("requested_areas") or []:
        area = areas.get(str(raw_id).strip().upper())
        if area and area["area_id"] not in [a["area_id"] for a in result]:
            result.append({"area_id": area["area_id"], "name": area.get("name", area["area_id"])})
    return result


def draft_one(app, areas, clients=()):
    """Return (draft, seconds, failures).

    failures: [(client, error), ...] for each model that was tried and failed, in order.
    So if failures is shorter than clients, clients[len(failures)] wrote the draft;
    draft["model"] also says which model it was.
    """
    fields = text_fields(app)
    extra = contact_signals(app)
    started = time.perf_counter()
    failures = []
    for client in clients:
        try:
            raw = client.chat_json(build_messages(fields, requested_area_list(app, areas)))
            raw["application_id"] = str(app.get("application_id", "")).strip()
            draft = finalize(raw, fields, set(areas), drafted_by="llm", model=client.model, extra_reasons=extra)
            return draft, time.perf_counter() - started, failures
        except Exception as err:  # LLMError, or anything unexpected: never stop the run
            failures.append((client, err))
    drafted_by = "offline-fallback" if clients else "offline"
    draft = finalize(draft_offline(app, fields, areas), fields, set(areas), drafted_by=drafted_by, extra_reasons=extra)
    return draft, time.perf_counter() - started, failures
