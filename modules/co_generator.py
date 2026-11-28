import json
import re
import time

from config import GEMINI_MODEL, get_gemini_client


def _decode_json(text: str) -> dict:
    text = (text or "").strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.I)
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("No JSON object was returned.")
    return json.loads(text[start:end + 1])


def _generate_with_retry(client, prompt: str, max_attempts: int = 4):
    """Retry temporary Gemini overload/rate-limit errors with exponential backoff."""
    delays = [3, 8, 15]
    for attempt in range(max_attempts):
        try:
            return client.models.generate_content(model=GEMINI_MODEL, contents=prompt)
        except Exception as exc:
            message = str(exc).lower()
            retryable = any(token in message for token in (
                "503", "unavailable", "high demand", "429",
                "resource_exhausted", "rate limit", "500", "502", "504",
            ))
            if not retryable or attempt >= max_attempts - 1:
                if retryable:
                    raise RuntimeError(
                        "Gemini is temporarily busy or rate-limited. "
                        "Please wait briefly and try again. "
                        f"Last API response: {exc}"
                    ) from exc
                raise
            time.sleep(delays[attempt])


def generate_cos(metadata: dict, units: list, rag) -> dict:
    """Generate five syllabus-grounded Course Outcomes for the selected programme."""
    client = get_gemini_client()
    if client is None:
        raise RuntimeError(
            "Gemini API key is not configured. Add GEMINI_API_KEY under "
            "Streamlit app settings > Secrets."
        )

    missing = [
        key for key in ("programme", "subject")
        if not str(metadata.get(key, "")).strip()
    ]
    if missing:
        raise ValueError("Missing required course information: " + ", ".join(missing))

    unit_text = "\n\n".join(
        f"{unit.get('title', '')}\n{unit.get('content', '')}" for unit in units
    )
    retrieved = rag.retrieve(
        "Key concepts, skills, methods and assessable learning tasks in the syllabus",
        top_k=8,
    )
    retrieved_text = "\n\n".join(
        f"[Unit {item['unit_number']} | {item['title']}]\n{item['text']}"
        for item in retrieved
    )

    prompt = f"""
You are an academic curriculum specialist. Generate exactly FIVE measurable Course
Outcomes for the selected programme and subject. Treat the verified syllabus as the
authoritative source for course content. Do not add topics, tools, methods or knowledge
that are not supported by the syllabus.

SELECTED PROGRAMME:
{metadata.get("programme", "")}

SUBJECT / COURSE NAME EXTRACTED FROM THE FILE:
{metadata.get("subject", "")}

COURSE CODE EXTRACTED FROM THE FILE:
{metadata.get("course_code", "") or "Not identified in the source file"}

VERIFIED SYLLABUS:
{unit_text[:22000]}

RETRIEVED SYLLABUS EXCERPTS:
{retrieved_text[:9000]}

Return ONLY valid JSON in this structure:
{{
  "course_outcomes": [
    {{
      "co_id": "CO1",
      "statement": "A single measurable outcome beginning with an action verb.",
      "bt_level": "BT1",
      "bt_category": "Remember",
      "action_verb": "Identify",
      "mapped_units": [1]
    }}
  ]
}}

Academic requirements:
- Exactly five outcomes, labelled CO1 through CO5.
- Each outcome describes one assessable student capability.
- Begin each statement with an appropriate measurable action verb.
- Use revised Bloom levels BT1 to BT6 with these categories:
  BT1 Remember, BT2 Understand, BT3 Apply, BT4 Analyse, BT5 Evaluate, BT6 Create.
- Map each CO to one or more actual syllabus units using integers 1, 2 and 3 only.
- Ensure all three units receive appropriate coverage.
- Avoid repetitive or near-identical outcomes.
- Use language suitable for formal university curriculum documentation.
- Return JSON only, without markdown fences or explanatory text.
"""
    response = _generate_with_retry(client, prompt)
    try:
        result = _decode_json(response.text)
    except Exception as exc:
        raise RuntimeError(
            f"Gemini returned a response that could not be read as JSON. Please retry. ({exc})"
        ) from exc

    outcomes = result.get("course_outcomes")
    if not isinstance(outcomes, list) or len(outcomes) != 5:
        raise RuntimeError("Gemini did not return exactly five Course Outcomes. Please try again.")

    categories = {
        "BT1": "Remember", "BT2": "Understand", "BT3": "Apply",
        "BT4": "Analyse", "BT5": "Evaluate", "BT6": "Create",
    }
    cleaned = []
    for index, outcome in enumerate(outcomes, start=1):
        if not isinstance(outcome, dict):
            raise RuntimeError(f"CO{index} was returned in an invalid format.")
        level = str(outcome.get("bt_level", "BT2")).upper()
        if level not in categories:
            level = "BT2"
        mapped = outcome.get("mapped_units", [])
        if not isinstance(mapped, list):
            mapped = [mapped]
        cleaned.append({
            "co_id": f"CO{index}",
            "statement": str(outcome.get("statement", "")).strip(),
            "bt_level": level,
            "bt_category": categories[level],
            "action_verb": str(outcome.get("action_verb", "")).strip(),
            "mapped_units": sorted({
                int(value) for value in mapped
                if str(value).isdigit() and int(value) in (1, 2, 3)
            }),
        })
    return {"course_outcomes": cleaned}
