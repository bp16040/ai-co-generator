import json
import re

from config import GEMINI_MODEL, get_gemini_client


def _decode_json(text: str) -> dict:
    text = (text or "").strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.I)
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("No JSON object was returned.")
    return json.loads(text[start:end + 1])


def generate_cos(metadata: dict, units: list, rag) -> dict:
    """Generate five draft COs using the verified syllabus as the only content source."""
    client = get_gemini_client()
    if client is None:
        raise RuntimeError(
            "Gemini API key is not configured. Add GEMINI_API_KEY under "
            "Streamlit app settings > Secrets."
        )

    unit_text = "\n\n".join(
        f"{u.get('title', '')}\n{u.get('content', '')}" for u in units
    )
    retrieved = rag.retrieve(
        "Key concepts, skills, methods and assessable learning tasks in the syllabus",
        top_k=8,
    )
    retrieved_text = "\n\n".join(
        f"[Unit {x['unit_number']} | {x['title']}]\n{x['text']}" for x in retrieved
    )

    prompt = f"""
Act as an academic curriculum specialist. Draft exactly FIVE measurable Course Outcomes.
Use only concepts and skills explicitly supported by the verified syllabus. Do not add
external topics, tools, methods or knowledge.

METADATA:
{json.dumps(metadata, ensure_ascii=False)}

VERIFIED SYLLABUS:
{unit_text[:22000]}

RETRIEVED EXCERPTS:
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

Requirements:
- Exactly five outcomes, CO1 through CO5.
- Each statement describes one assessable student capability.
- Use revised Bloom levels BT1 to BT6 and their matching categories:
  BT1 Remember, BT2 Understand, BT3 Apply, BT4 Analyse, BT5 Evaluate, BT6 Create.
- mapped_units must contain one or more integers from 1, 2, 3 and reflect actual syllabus coverage.
- Avoid duplicate or near-duplicate outcomes and distribute coverage across the units.
- Return JSON only. Do not add markdown or commentary.
"""
    response = client.models.generate_content(model=GEMINI_MODEL, contents=prompt)
    try:
        result = _decode_json(response.text)
    except Exception as exc:
        raise RuntimeError(f"Could not read Gemini's response as JSON. Please retry. ({exc})")

    outcomes = result.get("course_outcomes")
    if not isinstance(outcomes, list) or len(outcomes) != 5:
        raise RuntimeError("The model did not return exactly five outcomes. Please retry.")

    valid_levels = {
        "BT1": "Remember", "BT2": "Understand", "BT3": "Apply",
        "BT4": "Analyse", "BT5": "Evaluate", "BT6": "Create",
    }
    for index, co in enumerate(outcomes, start=1):
        co["co_id"] = f"CO{index}"
        co["statement"] = str(co.get("statement", "")).strip()
        level = str(co.get("bt_level", "BT2")).upper()
        co["bt_level"] = level if level in valid_levels else "BT2"
        co["bt_category"] = valid_levels[co["bt_level"]]
        co["action_verb"] = str(co.get("action_verb", "")).strip()
        mapped = co.get("mapped_units", [])
        if not isinstance(mapped, list):
            mapped = [mapped]
        co["mapped_units"] = sorted({
            int(value) for value in mapped
            if str(value).isdigit() and int(value) in (1, 2, 3)
        })
    return {"course_outcomes": outcomes}
