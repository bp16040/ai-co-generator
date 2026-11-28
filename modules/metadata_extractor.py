import json
import re

from config import GEMINI_MODEL, get_gemini_client


def _fallback_metadata(text: str) -> dict:
    sample = "\n".join(line.strip() for line in text.splitlines()[:100])

    def find(pattern):
        match = re.search(pattern, sample, re.IGNORECASE | re.MULTILINE)
        return match.group(1).strip(" \t:-") if match else ""

    return {
        "programme": find(r"^\s*(?:programme|program)\s*[:\-]\s*([^\n]+)"),
        "subject": find(r"^\s*(?:subject|course)\s*(?:name|title)?\s*[:\-]\s*([^\n]+)"),
        "course_code": find(r"^\s*(?:course\s*code|subject\s*code)\s*[:\-]\s*([A-Za-z0-9./_-]+)"),
        "semester": find(r"^\s*semester\s*[:\-]\s*([^\n]+)"),
        "academic_year": find(r"^\s*(?:academic\s*year|batch)\s*[:\-]\s*([^\n]+)"),
        "course_objectives": "",
        "course_description": "",
    }


def extract_metadata(raw_text: str) -> dict:
    """Extract metadata with Gemini; use conservative text patterns if unavailable."""
    client = get_gemini_client()
    fallback = _fallback_metadata(raw_text)
    if client is None:
        return fallback

    prompt = f"""
Read the syllabus and extract only information explicitly supported by it.
Return valid JSON with these string keys:
programme, subject, course_code, semester, academic_year,
course_objectives, course_description.
Use an empty string for information not stated. Do not infer or invent.

SYLLABUS:
{raw_text[:24000]}
"""
    try:
        response = client.models.generate_content(model=GEMINI_MODEL, contents=prompt)
        content = (response.text or "").strip()
        content = re.sub(r"^```(?:json)?\s*|\s*```$", "", content, flags=re.I)
        data = json.loads(content)
        return {key: str(data.get(key) or fallback.get(key, "")) for key in fallback}
    except Exception:
        return fallback
