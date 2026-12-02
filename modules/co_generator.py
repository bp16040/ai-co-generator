import json
import re

from modules.gemini import GeminiError, generate_text, require_client
from modules.quality_checker import OUTCOME_PREFIX, outcome_body


def _decode_json(text: str) -> dict:
    text = (text or "").strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.I)
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("No JSON object was returned.")
    return json.loads(text[start:end + 1])


def generate_cos(metadata: dict, units: list, rag) -> dict:
    """Generate five syllabus-grounded Course Outcomes for the subject."""
    if not str(metadata.get("subject", "")).strip():
        raise ValueError("Enter a subject name.")
    client = rag.client or require_client()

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
Outcomes for the verified subject. Treat the verified syllabus as the
authoritative source for course content. Do not add topics, tools, methods or knowledge
that are not supported by the syllabus.

SUBJECT NAME:
{metadata.get("subject", "")}

OPTIONAL COURSE CODE:
{metadata.get("course_code", "") or "Not provided"}

VERIFIED SYLLABUS:
{unit_text[:22000]}

RETRIEVED SYLLABUS EXCERPTS:
{retrieved_text[:9000]}

Return ONLY valid JSON in this structure:
{{
  "course_outcomes": [
    {{
      "co_id": "CO1",
      "statement": "{OUTCOME_PREFIX} identify key concepts in Unit 1.",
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
- Begin every statement with the exact phrase "{OUTCOME_PREFIX}".
- Follow that phrase immediately with a measurable action verb in its base form.
- Set action_verb to the verb immediately after the opening phrase.
- Use revised Bloom levels BT1 to BT6 with these categories:
  BT1 Remember, BT2 Understand, BT3 Apply, BT4 Analyse, BT5 Evaluate, BT6 Create.
- Map each CO to one or more actual syllabus units using integers 1, 2 and 3 only.
- Map at least one BT3 (Apply) or BT4 (Analyse) outcome to each of the three units.
- Choose Bloom levels that fit the syllabus and the action verb. Use varied levels where academically appropriate.
- Avoid repetitive or near-identical outcomes.
- Use language suitable for formal university curriculum documentation.
- Return JSON only, without markdown fences or explanatory text.
"""
    response = generate_text(client, prompt, json_output=True, retry=True)
    try:
        result = _decode_json(response)
    except ValueError:
        raise GeminiError("Gemini returned invalid JSON. Please try again.") from None

    outcomes = result.get("course_outcomes")
    if not isinstance(outcomes, list) or len(outcomes) != 5:
        raise GeminiError("Gemini did not return exactly five Course Outcomes. Please try again.")

    categories = {
        "BT1": "Remember", "BT2": "Understand", "BT3": "Apply",
        "BT4": "Analyse", "BT5": "Evaluate", "BT6": "Create",
    }
    cleaned = []
    for index, outcome in enumerate(outcomes, start=1):
        if not isinstance(outcome, dict):
            raise GeminiError(f"CO{index} was returned in an invalid format.")
        raw_statement = outcome.get("statement")
        body = outcome_body(raw_statement) if isinstance(raw_statement, str) else ""
        if not body:
            raise GeminiError(f"CO{index} has no assessable statement. Please try again.")
        verb, *remainder = body.split(maxsplit=1)
        statement = " ".join([OUTCOME_PREFIX, verb.lower(), *remainder])
        level = str(outcome.get("bt_level", "BT2")).upper()
        if level not in categories:
            level = "BT2"
        mapped = outcome.get("mapped_units", [])
        if not isinstance(mapped, list):
            mapped = [mapped]
        cleaned.append({
            "co_id": f"CO{index}",
            "statement": statement,
            "bt_level": level,
            "bt_category": categories[level],
            "action_verb": str(outcome.get("action_verb", "")).strip(),
            "mapped_units": sorted({
                int(value) for value in mapped
                if str(value) in ("1", "2", "3")
            }),
        })
    return {"course_outcomes": cleaned}
