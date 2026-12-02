import json
import time

import httpx

from config import XAI_MODEL, get_setting


class GrokError(RuntimeError):
    """A user-facing error that omits raw API diagnostics."""


def require_api_key():
    api_key = get_setting("XAI_API_KEY").strip()
    if not api_key or api_key == "replace_with_your_api_key":
        raise GrokError("Configure XAI_API_KEY in Streamlit secrets or your local .env file.")
    return api_key


def generate_text(api_key, prompt, *, json_output=False, retry=False):
    payload = {"model": XAI_MODEL, "input": prompt, "store": False}
    if json_output:
        payload["text"] = {"format": {"type": "json_object"}}

    delays = (1, 3) if retry else ()
    for delay in (*delays, None):
        try:
            response = httpx.post(
                "https://api.x.ai/v1/responses",
                headers={"Authorization": f"Bearer {api_key}"},
                json=payload,
                timeout=45.0,
            )
        except httpx.TimeoutException:
            raise GrokError("Grok timed out. Check connectivity and try again.") from None
        except httpx.RequestError:
            raise GrokError("Could not reach xAI. Check the server's network connection.") from None

        status = response.status_code
        if status in (429, 500, 502, 503, 504) and delay is not None:
            time.sleep(delay)
            continue
        if status in (401, 403):
            raise GrokError("xAI denied access. Check your API key and model permissions.")
        if status == 402:
            raise GrokError("xAI requires payment. Check your API credits and billing settings.")
        if status == 404:
            raise GrokError("The Grok model is unavailable. Check XAI_MODEL and model access.")
        if status == 429:
            raise GrokError("Grok quota or rate limit reached. Check your quota or try again later.")
        if status >= 500:
            raise GrokError("Grok is temporarily unavailable. Try again shortly.")
        if not response.is_success:
            raise GrokError("Grok rejected the request. Check the configured model and try again.")
        break

    try:
        data = response.json()
        if data.get("status") != "completed":
            raise GrokError("Grok did not complete its response. Please try again.")
        text = "\n".join(
            part["text"]
            for item in data["output"] if item["type"] == "message"
            for part in item["content"] if part["type"] == "output_text"
        ).strip()
    except (AttributeError, KeyError, TypeError, ValueError):
        raise GrokError("Grok returned an unreadable response. Please try again.") from None
    if not text:
        raise GrokError("Grok returned no text. Check the input and try again.")
    return text


def test_connection():
    text = generate_text(
        require_api_key(), 'Respond with the JSON object {"ok": true}.', json_output=True,
    )
    try:
        result = json.loads(text)
    except ValueError:
        raise GrokError("Grok responded but returned invalid JSON.") from None
    if result != {"ok": True}:
        raise GrokError("Grok responded but did not return the expected test result.")
