import json
import os
from pathlib import Path
import time
import urllib.error
import urllib.request


DECISIONS_URL = "https://openrouter.ai/api/alpha/decisions"
CHAT_URL = "https://openrouter.ai/api/v1/chat/completions"
REQUEST_TIMEOUT_SEC = 30
MAX_RETRIES = 3
RETRY_BASE_DELAY_SEC = 1.0
ENV_FILE = Path(".env")


def load_api_key(env_path: Path = ENV_FILE) -> str:
    env_key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if env_key:
        return env_key

    if not env_path.exists():
        raise RuntimeError(f"Missing {env_path} and OPENROUTER_API_KEY is not set.")

    for line in env_path.read_text(encoding="utf-8").splitlines():
        cleaned = line.strip()
        if cleaned.startswith("OPENROUTER_API_KEY="):
            value = cleaned.split("=", 1)[1].strip().strip('"').strip("'")
            if value:
                return value

    raise RuntimeError(f"OPENROUTER_API_KEY not found in {env_path}.")


def _post_json(url: str, api_key: str, payload: dict) -> dict:
    # Preserve exact dict key order in criteria.
    raw_body = json.dumps(payload, ensure_ascii=False, sort_keys=False).encode("utf-8")
    last_error: Exception | None = None

    for attempt in range(MAX_RETRIES):
        request = urllib.request.Request(
            url,
            data=raw_body,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_SEC) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            err_text = exc.read().decode("utf-8", errors="replace")
            last_error = RuntimeError(f"HTTP {exc.code}: {err_text}")
            if exc.code not in (429, 500, 502, 503, 504):
                raise last_error from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            last_error = RuntimeError(f"Network error: {exc}")

        if attempt + 1 < MAX_RETRIES:
            time.sleep(RETRY_BASE_DELAY_SEC * (2 ** attempt))

    raise RuntimeError(f"POST {url} failed after {MAX_RETRIES} attempts: {last_error}")


def call_decision_api(api_key: str, payload: dict) -> dict:
    body = _post_json(DECISIONS_URL, api_key, payload)
    if "answers" not in body:
        raise RuntimeError(f"Unexpected decisions response: {body}")
    return body


def call_chat_api(api_key: str, payload: dict) -> dict:
    body = _post_json(CHAT_URL, api_key, payload)
    if "choices" not in body:
        raise RuntimeError(f"Unexpected chat response: {body}")
    return body
