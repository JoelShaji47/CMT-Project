"""Call any OpenAI-compatible chat completions API (Groq, OpenRouter, Ollama, LM Studio...).

Settings come from three environment variables: LLM_BASE_URL, LLM_MODEL, LLM_API_KEY.
This module is only imported when NOT running with --offline, so offline mode never
touches the network or needs a key.

Robustness, because graders use their own endpoint:
  - "https://host/v1" and "https://host/v1/" both work (trailing slash stripped).
  - If the server rejects response_format={"type": "json_object"} (some local servers do,
    with 400/422), we retry once without it and remember that for later calls.
  - Replies wrapped in ```json ... ``` fences, or with text around the JSON, are still parsed.
  - 429 (rate limit), 5xx and network errors are retried with a growing wait,
    honouring the server's Retry-After header when it sends one.
  - A daily limit (or a Retry-After over 2 minutes) raises LLMUnavailable at once, so the
    pipeline can switch to the backup provider instead of waiting.
  - A reply cut off by max_tokens (finish_reason "length", typical of "thinking" models that
    reason before answering) is retried with a bigger limit, which that client then keeps.
"""
import json
import os
import re
import sys
import time

import httpx


class LLMError(Exception):
    """The model could not produce a usable draft (after retries).

    Error text ends up in run_info.json, which may be committed, so account and
    organisation ids that providers put in error messages are blanked out.
    """

    def __init__(self, message):
        super().__init__(redact(message))


class LLMUnavailable(LLMError):
    """The provider says to stop for a long time (e.g. a daily token limit is used up).
    Waiting is pointless: the caller should switch to a backup provider for the rest of the run."""

    stop_using_provider = True  # read by cli.draft_all (which must not import this module offline)


def redact(text):
    """'... organization `org_01kmwa...` ...' -> '... organization `org_[redacted]` ...'"""
    return re.sub(r"\b(org|user|proj|acct)[-_][A-Za-z0-9]{6,}", r"\1_[redacted]", str(text))


def load_config(prefix="LLM_"):
    """Read {prefix}BASE_URL, {prefix}MODEL, {prefix}API_KEY. Returns (config, missing_names).

    prefix "LLM_" is the main model (required by the task); "LLM_FALLBACK_" is an optional
    backup provider used when the main one fails.
    """
    config = {
        "base_url": os.environ.get(prefix + "BASE_URL", "").strip(),
        "model": os.environ.get(prefix + "MODEL", "").strip(),
        "api_key": os.environ.get(prefix + "API_KEY", "").strip(),
    }
    # A key is optional: local runtimes (Ollama, LM Studio) don't need one.
    missing = [prefix + name for name, key in (("BASE_URL", "base_url"), ("MODEL", "model")) if not config[key]]
    return config, missing


def server_message(response):
    """The provider's short error message (redacted), e.g. 'Rate limit reached for tokens per day'."""
    try:
        message = response.json()["error"]["message"]
    except (ValueError, KeyError, TypeError):
        message = response.text
    return redact(" ".join(str(message).split()))[:160]


def parse_json_reply(text):
    """Turn the model's reply into a dict, tolerating ```json fences and extra words."""
    if not isinstance(text, str):
        raise LLMError("empty reply")
    cleaned = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", text.strip(), flags=re.IGNORECASE)
    try:
        value = json.loads(cleaned)
    except json.JSONDecodeError:
        start, end = cleaned.find("{"), cleaned.rfind("}")
        if start == -1 or end <= start:
            raise LLMError("reply contained no JSON object")
        try:
            value = json.loads(cleaned[start:end + 1])
        except json.JSONDecodeError as err:
            raise LLMError(f"reply was not valid JSON ({err.msg})")
    if not isinstance(value, dict):
        raise LLMError("reply JSON was not an object")
    return value


MAX_TOKENS_CAP = 4000


class LLMClient:
    """Small client for POST {base_url}/chat/completions."""

    def __init__(self, base_url, model, api_key="", timeout=60.0, max_attempts=4,
                 max_rate_limit_waits=10, transport=None, sleep=time.sleep, log=None):
        self.url = base_url.rstrip("/") + "/chat/completions"
        self.model = model
        self.max_attempts = max_attempts
        self.max_rate_limit_waits = max_rate_limit_waits
        self.sleep = sleep  # replaced in tests so they don't really wait
        # Every retry is reported (to stderr by default) so slow runs can be explained.
        self.log = log or (lambda text: print(f"    {text}", file=sys.stderr))
        self.use_json_mode = True
        self.max_tokens = 700  # raised automatically if a "thinking" model's reply gets cut off
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        # transport lets tests plug in a fake server; None means the real network.
        self.http = httpx.Client(timeout=timeout, headers=headers, transport=transport)

    def close(self):
        self.http.close()

    def _body(self, messages):
        body = {"model": self.model, "messages": messages, "temperature": 0, "max_tokens": self.max_tokens}
        if self.use_json_mode:
            body["response_format"] = {"type": "json_object"}
        return body

    def chat_json(self, messages):
        """Send messages, return the reply parsed as a dict. Raises LLMError on failure."""
        last_error = "no attempt made"
        attempt = 0
        rate_limit_waits = 0
        while attempt < self.max_attempts:
            attempt += 1
            try:
                response = self.http.post(self.url, json=self._body(messages))
            except httpx.HTTPError as err:  # timeout, connection refused, DNS...
                last_error = f"network error ({type(err).__name__})"
                self._wait(attempt, None, last_error)
                continue

            if response.status_code in (400, 422) and self.use_json_mode:
                # Probably doesn't support response_format: retry once without it.
                self.use_json_mode = False
                response = self._retry_without_json_mode(messages)
                if response is None:
                    last_error = "network error"
                    continue
            if response.status_code == 429 and self._is_long_term_limit(response):
                raise LLMUnavailable(f"HTTP 429, long-term limit: {server_message(response)}")
            if response.status_code == 429 and rate_limit_waits < self.max_rate_limit_waits:
                # Rate limited: the model is fine, we're just too fast. Wait as told and try
                # again WITHOUT using up an attempt (free tiers allow few tokens per minute).
                rate_limit_waits += 1
                attempt -= 1
                last_error = f"HTTP 429 (rate limited: {server_message(response)})"
                seconds = self._seconds(response.headers.get("retry-after"), default=10.0)
                self.log(f"retrying in {seconds:.0f}s: {last_error}")
                self.sleep(seconds)
                continue
            if response.status_code == 429 or response.status_code >= 500:
                last_error = f"HTTP {response.status_code} ({server_message(response)})"
                self._wait(attempt, response.headers.get("retry-after"), last_error)
                continue
            if response.status_code != 200:
                # 401 wrong key, 404 wrong URL/model...: retrying won't help.
                raise LLMError(f"HTTP {response.status_code}: {response.text[:200]}")

            try:
                choice = response.json()["choices"][0]
                content = choice["message"]["content"]
            except (ValueError, KeyError, IndexError, TypeError):
                last_error = "unexpected response shape"
                self.log(f"retrying: {last_error}")
                continue
            if choice.get("finish_reason") == "length" and self.max_tokens < MAX_TOKENS_CAP:
                # Cut off: "thinking" models spend part of max_tokens on hidden reasoning.
                # Give this provider more room (and keep it for later calls), then retry.
                self.max_tokens = min(self.max_tokens * 4, MAX_TOKENS_CAP)
                last_error = "reply was cut off by the max_tokens limit"
                self.log(f"retrying with max_tokens={self.max_tokens}: {last_error}")
                continue
            try:
                return parse_json_reply(content)
            except LLMError as err:
                last_error = str(err)  # a model sometimes gets it right on a second try
                self.log(f"retrying: {last_error}")
                continue
        raise LLMError(f"gave up after {self.max_attempts} attempts: {last_error}")

    @staticmethod
    def _is_long_term_limit(response):
        """True for limits that won't clear in a minute or two: a daily quota, or a
        Retry-After longer than 2 minutes."""
        try:
            message = str(response.json()["error"]["message"]).lower()
        except (ValueError, KeyError, TypeError):
            message = response.text.lower()
        if "per day" in message or "daily" in message or "quota" in message:
            return True
        try:
            return float(response.headers.get("retry-after", 0)) > 120
        except ValueError:
            return False

    def _retry_without_json_mode(self, messages):
        try:
            return self.http.post(self.url, json=self._body(messages))
        except httpx.HTTPError:
            return None

    def _wait(self, attempt, retry_after, reason):
        """Wait before the next attempt: Retry-After if given (max 60 s), else 2, 4, 8 s..."""
        if attempt >= self.max_attempts:
            return
        seconds = self._seconds(retry_after, default=2.0 ** attempt)
        self.log(f"retrying in {seconds:.0f}s: {reason}")
        self.sleep(seconds)

    @staticmethod
    def _seconds(retry_after, default):
        """Retry-After header as seconds (capped at 60), or the default if missing/odd."""
        try:
            return min(max(float(retry_after), 0.0), 60.0)
        except (TypeError, ValueError):
            return default
