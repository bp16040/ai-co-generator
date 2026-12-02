import json
import re

from modules.gemini import GeminiError, generate_text, require_client


_SUBJECT = r"(?:(?:subject|course|paper)[ \t]*(?:name|title)|name[ \t]+of[ \t]+(?:the[ \t]+)?(?:subject|course|paper)|subject|course)"
_CODE = r"(?:course|subject|paper)[ \t]*(?:code|id|number|no\.?)"
_OTHER = r"(?:semester|credits?|academic[ \t]+year|programme|program|faculty|department|assessment)"
_FIELDS = {"subject": _SUBJECT, "course_code": _CODE}
_LABELS = "|".join((*_FIELDS.values(), _OTHER))
_TABLE_LABEL = re.compile(rf"(?:{_LABELS})[ \t]*[:：]?", re.I)
_MISSING = {"", "-", "n/a", "na", "none", "not applicable", "not available"}


def _fallback_metadata(text: str) -> dict:
    lines = [line.strip() for line in text.splitlines() if line.strip()][:150]
    metadata = dict.fromkeys(_FIELDS, "")
    for field, label in _FIELDS.items():
        pattern = re.compile(
            rf"(?:^|[|;]|[ \t]{{2,}}|(?<=[ \t]))[ \t]*(?:{label})"
            rf"(?:[ \t]*[:：|–—-][ \t]*|[ \t]{{2,}})(.*?)"
            rf"(?=[ \t]+(?:{_LABELS})(?:[ \t]*[:：|]|[ \t]{{2,}})|[|;]|$)",
            re.I,
        )
        exact = re.compile(rf"^(?:{label})[ \t]*[:：]?$", re.I)
        for index, line in enumerate(lines):
            cells = [cell.strip() for cell in line.split("|")]
            next_line = lines[index + 1] if index + 1 < len(lines) else ""
            if len(cells) > 1 and all(not cell or _TABLE_LABEL.fullmatch(cell) for cell in cells):
                values = next_line.split("|")
                value = next(
                    (value for cell, value in zip(cells, values) if exact.fullmatch(cell)), ""
                )
            elif match := pattern.search(line):
                value = match.group(1)
            elif exact.fullmatch(line) and not re.match(
                rf"(?:{_LABELS}|unit|module)\b|\[Page", next_line, re.I
            ):
                value = next_line
            else:
                continue
            value = value.strip(" \t:-–—")
            if value.casefold() in _MISSING:
                continue
            if field == "course_code" and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 ._/-]{0,39}", value):
                continue
            if value:
                metadata[field] = value
                break
    return metadata


def extract_metadata(raw_text: str) -> dict:
    """Read labelled metadata locally, using Gemini to fill any gaps."""
    metadata = _fallback_metadata(raw_text)
    if all(metadata.values()):
        return metadata

    prompt = f"""
Read the syllabus and extract only information explicitly supported by it.
Return a JSON object with string keys subject and course_code.
Use an empty string if a value is missing from the text. Do not invent information.

SYLLABUS:
{raw_text[:24000]}
"""
    try:
        data = json.loads(generate_text(require_client(), prompt, json_output=True))
    except (GeminiError, ValueError):
        return metadata
    if isinstance(data, dict):
        for field in metadata:
            value = data.get(field)
            if not metadata[field] and isinstance(value, str) and value.strip().casefold() not in _MISSING:
                metadata[field] = value.strip()
    return metadata
