
import os
from functools import lru_cache

import streamlit as st
from google import genai
from google.genai import types
from dotenv import load_dotenv

load_dotenv()


def get_setting(name, default=""):
    try:
        value = st.secrets.get(name, None)
        if value not in (None, ""):
            return str(value)
    except Exception:
        pass

    return os.getenv(name, default)


GEMINI_MODEL = get_setting("GEMINI_MODEL").strip() or "gemini-3.8-flash"
_default_fallback = "gemini-3.5-flash-lite" if GEMINI_MODEL != "gemini-3.5-flash-lite" else "gemini-3.8-flash"
GEMINI_FALLBACK_MODEL = get_setting("GEMINI_FALLBACK_MODEL", _default_fallback).strip()

GEMINI_EMBEDDING_MODEL = get_setting(
    "GEMINI_EMBEDDING_MODEL", "gemini-embedding-001"
)

MAX_CHARS_PER_UNIT_CHUNK = int(
    get_setting("MAX_CHARS_PER_UNIT_CHUNK", "1800")
)

SESSION_TTL_MINUTES = int(
    get_setting("SESSION_TTL_MINUTES", "60")
)


@lru_cache(maxsize=1)
def get_gemini_client():

    api_key = get_setting("GEMINI_API_KEY").strip()

    if not api_key or api_key == "replace_with_your_api_key":
        return None

    return genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=20000))
