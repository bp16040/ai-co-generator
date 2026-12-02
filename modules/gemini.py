import time

import httpx
from google.genai import errors, types

from config import GEMINI_EMBEDDING_MODEL, GEMINI_FALLBACK_MODEL, GEMINI_MODEL, get_gemini_client

_TIMEOUT_ERRORS = (httpx.TimeoutException,)
_NETWORK_ERRORS = (httpx.RequestError,)
try:
    import httpx2
except ImportError:
    pass
else:
    _TIMEOUT_ERRORS += (httpx2.TimeoutException,)
    _NETWORK_ERRORS += (httpx2.RequestError,)


class GeminiError(RuntimeError):
    """A user-facing error that does not contain raw API diagnostics."""


class GeminiUnavailable(GeminiError):
    """A Gemini API server failure that may recover on a different model."""


def require_client():
    try:
        client = get_gemini_client()
    except Exception:
        raise GeminiError("Gemini could not start. Check the server's Gemini configuration.") from None
    if client is None:
        raise GeminiError("Configure GEMINI_API_KEY in Streamlit secrets or your local .env file.")
    return client


def _call(operation, model_role, retry=False):
    delays = (1, 3) if retry else ()
    for delay in (*delays, None):
        try:
            return operation()
        except errors.APIError as exc:
            code = exc.code
            status = exc.status
            if code in (429, 500, 502, 503, 504) and delay is not None:
                time.sleep(delay)
                continue
            if code in (401, 403) or (code == 400 and status in ("INVALID_ARGUMENT", "FAILED_PRECONDITION")):
                message = "Gemini rejected the request. Check your API key, model access, and project settings."
            elif code == 404:
                message = f"The Gemini {model_role} model is unavailable. Check the configured model name and access."
            elif code == 429:
                message = "Gemini quota or rate limit reached. Check your project quota or try again later."
            elif code and code >= 500:
                raise GeminiUnavailable(
                    f"Gemini {model_role} is temporarily unavailable (HTTP {code}). Try again shortly."
                ) from None
            else:
                message = "Gemini could not complete the request. Check the configured model and try again."
        except _TIMEOUT_ERRORS:
            message = "Gemini timed out. Check connectivity and try again."
        except _NETWORK_ERRORS:
            message = "Could not reach Gemini. Check the server's network connection and try again."
        except Exception:
            message = "Gemini could not complete the request. Check the server configuration and try again."
        raise GeminiError(message) from None


def generate_text(client, prompt, *, json_output=False, retry=False):
    config = types.GenerateContentConfig(response_mime_type="application/json") if json_output else None
    def generate(model, retry=False):
        return _call(
            lambda: client.models.generate_content(model=model, contents=prompt, config=config),
            "generation",
            retry=retry,
        )

    try:
        response = generate(GEMINI_MODEL, retry=retry)
    except GeminiUnavailable:
        if not GEMINI_FALLBACK_MODEL or GEMINI_FALLBACK_MODEL == GEMINI_MODEL:
            raise
        try:
            response = generate(GEMINI_FALLBACK_MODEL)
        except GeminiError as exc:
            raise GeminiError(f"The primary Gemini model is temporarily unavailable. Fallback failed. {exc}") from None

    try:
        text = (response.text or "").strip()
    except Exception:
        text = ""
    if not text:
        raise GeminiError("Gemini returned no text. Check the input and try again.")
    return text


def test_connection():
    client = require_client()
    generate_text(client, "Reply with OK.")
    try:
        response = _call(
            lambda: client.models.embed_content(model=GEMINI_EMBEDDING_MODEL, contents="Connection test"),
            "embedding",
        )
        if not response.embeddings or not response.embeddings[0].values:
            return "The embedding model returned no vector."
    except GeminiError as exc:
        return str(exc)
    return None
