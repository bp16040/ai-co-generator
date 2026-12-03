import re
from difflib import SequenceMatcher

from modules.bloom_taxonomy import BT_CATEGORIES, normalize_level, opening_action


OUTCOME_PREFIX = "Students will be able to"
_PREFIX_WORDS = r"\s+".join(OUTCOME_PREFIX.split())
_PREFIX_PATTERN = re.compile(rf"^(?:{_PREFIX_WORDS}\b[\s:–—-]*)+", re.IGNORECASE)


def outcome_body(statement: str) -> str:
    """Remove the shared opening phrase before formatting or comparing outcomes."""
    return _PREFIX_PATTERN.sub("", statement.strip()).strip()


def bloom_mapping_checks(outcomes: list) -> list:
    levels = [outcome.get("bt_level") for outcome in outcomes]
    progressive = (
        len(levels) == 5
        and all(isinstance(level, str) and level in BT_CATEGORIES for level in levels)
        and levels[0] in ("BT2", "BT3")
        and levels == sorted(levels)
        and levels[0] < levels[-1]
    )
    checks = [{
        "passed": progressive,
        "message": "COs start at BT2 or BT3, never decrease, and end at a higher Bloom level.",
    }]
    for outcome in outcomes:
        action = opening_action(outcome_body(str(outcome.get("statement") or "")))
        level = outcome.get("bt_level")
        declared_action = " ".join(str(outcome.get("action_verb") or "").lower().split())
        checks.append({
            "passed": bool(level) and action == declared_action and normalize_level(action, level) == level,
            "message": (
                f"{outcome.get('co_id')}: The opening action and action_verb must agree "
                "and match the Bloom level in the approved vocabulary."
            ),
        })
    for number in (1, 2, 3):
        mapped = [
            outcome for outcome in outcomes
            if isinstance(outcome.get("mapped_units"), list) and number in outcome["mapped_units"]
        ]
        checks.extend([
            {
                "passed": len(mapped) >= 3,
                "message": f"Unit {number} maps to at least three COs ({len(mapped)} found).",
            },
            {
                "passed": any(outcome.get("bt_level") in ("BT3", "BT4") for outcome in mapped),
                "message": f"Unit {number} maps to at least one BT3 or BT4 outcome.",
            },
        ])
    return checks


def validate_output(result: dict, units: list) -> dict:
    outcomes = result.get("course_outcomes", []) if isinstance(result, dict) else []
    checks = []
    warnings = []

    checks.append({
        "passed": len(outcomes) == 5,
        "message": f"Exactly five Course Outcomes generated ({len(outcomes)} found).",
    })
    checks.append({
        "passed": len(outcomes) == 5 and all(outcome_body(str(x.get("statement") or "")) for x in outcomes),
        "message": "Every CO has a non-empty outcome statement.",
    })
    checks.append({
        "passed": [x.get("co_id") for x in outcomes] == [f"CO{i}" for i in range(1, 6)],
        "message": "CO identifiers are sequential from CO1 to CO5.",
    })

    mapping_valid = all(
        isinstance(x.get("mapped_units"), list)
        and bool(x.get("mapped_units"))
        and all(unit in (1, 2, 3) for unit in x.get("mapped_units", []))
        for x in outcomes
    )
    checks.append({
        "passed": mapping_valid,
        "message": "Each CO maps to at least one of the three syllabus units.",
    })

    levels_valid = all(isinstance(x.get("bt_level"), str) and x["bt_level"] in BT_CATEGORIES for x in outcomes)
    checks.append({
        "passed": levels_valid,
        "message": "All COs use a recognised revised Bloom level (BT1–BT6).",
    })

    checks.extend(bloom_mapping_checks(outcomes))

    bodies = [outcome_body(str(co.get("statement") or "")).lower() for co in outcomes]
    for index, (co, statement) in enumerate(zip(outcomes, bodies)):
        if len(re.findall(r"\b[\w'-]+\b", statement)) < 8:
            warnings.append(
                f"{co.get('co_id')}: the statement is very short; review its specificity and measurability."
            )
        for other, other_body in zip(outcomes[index + 1:], bodies[index + 1:]):
            similarity = SequenceMatcher(None, statement, other_body).ratio()
            if similarity >= 0.78:
                warnings.append(
                    f"{co.get('co_id')} and {other.get('co_id')} may be too similar "
                    f"(text similarity {similarity:.0%})."
                )

    for co in outcomes:
        expected = BT_CATEGORIES.get(str(co.get("bt_level")))
        actual = str(co.get("bt_category", ""))
        if expected and actual and actual.lower() != expected.lower():
            warnings.append(
                f"{co.get('co_id')}: {co.get('bt_level')} should map to {expected}; check the category."
            )

    return {
        "passed": all(item["passed"] for item in checks),
        "checks": checks,
        "warnings": warnings,
    }
