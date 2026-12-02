
import os

import streamlit as st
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


XAI_MODEL = get_setting("XAI_MODEL").strip() or "grok-4.7"

MAX_CHARS_PER_UNIT_CHUNK = int(
    get_setting("MAX_CHARS_PER_UNIT_CHUNK", "1800")
)

SESSION_TTL_MINUTES = int(
    get_setting("SESSION_TTL_MINUTES", "60")
)
