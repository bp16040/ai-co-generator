import json
import re

from modules.bloom_taxonomy import BT_CATEGORIES, normalize_level, opening_action, taxonomy_prompt
from modules.gemini import GeminiError, generate_text, require_client
from modules.quality_checker import OUTCOME_PREFIX, bloom_mapping_checks, outcome_body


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
        "Key concepts, skills, methods, final practical experiments, case studies, assignments and mini-projects in the syllabus",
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
      "statement": "{OUTCOME_PREFIX} explain the relationship between two syllabus concepts.",
      "bt_level": "BT2",
      "bt_category": "{BT_CATEGORIES['BT2']}",
      "action_verb": "Explain",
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
- Use one opening action from this revised Bloom vocabulary. For actions listed at multiple
  levels, use the definition that fits the assessed task. Use the complete opening action
  phrase in action_verb, including all words of an approved multiword action.
{taxonomy_prompt()}
- Start CO1 at BT2 or BT3, as supported by the syllabus. Order CO1 to
  CO5 from lower to higher cognitive demand. Allow ties where appropriate and make CO5
  higher than CO1. CO5 can end at BT4 when the syllabus supports that ceiling.
- Assign one Bloom level per CO. If more than one level fits, keep the highest level
  that the assessable capability and syllabus support. Align the verb and category with it.
- Use BT5 only for judgement against criteria and BT6 only for producing an original
  design, plan, or artefact. Theory courses do not require BT5 or BT6. In practical courses,
  check the ninth, tenth, or final experiment for a genuine design or creation task.
  Following a prescribed lab procedure is typically BT3, even late in the course.
- For syllabus-backed PBL case studies, assignments, and mini-projects, use BT5
  when learners evaluate alternatives against criteria and BT6 when they create an
  original solution or artefact. The presence of a PBL activity alone does not justify either level.
- For written question-paper coverage, emphasise BT3 and BT4 across the units.
  Use higher-order levels where the assessed activity warrants them.
- Map every CO to one or more of Units 1, 2, and 3. Each unit must map to at least three
  distinct COs, including at least one at BT3 or BT4. A CO may map to several units when
  its capability genuinely draws on each of them. Use syllabus evidence for every mapping.
- Avoid repetitive or near-identical outcomes.
- Use language suitable for formal university curriculum documentation.
- Return JSON only, without markdown fences or explanatory text.
"""
    for attempt in range(2):
        response = generate_text(client, prompt, json_output=True, retry=True)
        outcomes = _clean_outcomes(response)
        failures = [check["message"] for check in bloom_mapping_checks(outcomes) if not check["passed"]]
        if all(outcome["mapped_units"] for outcome in outcomes) and not failures:
            return {"course_outcomes": outcomes}
        if any(not outcome["mapped_units"] for outcome in outcomes):
            failures.append("Every CO must map to at least one of Units 1, 2, and 3.")
        if attempt == 0:
            prompt += (
                "\nThe previous attempt failed these checks. Generate a corrected set using the syllabus:\n- "
                + "\n- ".join(failures)
            )

    raise GeminiError("Gemini could not satisfy the Bloom and unit mapping requirements. " + " ".join(failures))


def _clean_outcomes(response: str) -> list:
    try:
        result = _decode_json(response)
    except ValueError:
        raise GeminiError("Gemini returned invalid JSON. Please try again.") from None

    outcomes = result.get("course_outcomes")
    if not isinstance(outcomes, list) or len(outcomes) != 5:
        raise GeminiError("Gemini did not return exactly five Course Outcomes. Please try again.")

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
        action = opening_action(body)
        level = normalize_level(action, outcome.get("bt_level"))
        mapped = outcome.get("mapped_units", [])
        if not isinstance(mapped, list):
            mapped = [mapped]
        cleaned.append({
            "statement": statement,
            "bt_level": level,
            "bt_category": BT_CATEGORIES.get(level, ""),
            "action_verb": action.capitalize(),
            "mapped_units": sorted({
                int(value) for value in mapped
                if str(value) in ("1", "2", "3")
            }),
        })
    cleaned.sort(key=lambda outcome: outcome["bt_level"])
    for index, outcome in enumerate(cleaned, start=1):
        outcome["co_id"] = f"CO{index}"
    return cleaned
