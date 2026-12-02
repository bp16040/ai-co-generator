import re
from difflib import SequenceMatcher


OUTCOME_PREFIX = "Students will be able to"
_PREFIX_WORDS = r"\s+".join(OUTCOME_PREFIX.split())
_PREFIX_PATTERN = re.compile(rf"^(?:{_PREFIX_WORDS}\b[\s:–—-]*)+", re.IGNORECASE)

_BT_CATEGORIES = {
    "BT1": "Remember", "BT2": "Understand", "BT3": "Apply",
    "BT4": "Analyse", "BT5": "Evaluate", "BT6": "Create",
}


def outcome_body(statement: str) -> str:
    """Remove the shared opening phrase before formatting or comparing outcomes."""
    return _PREFIX_PATTERN.sub("", statement.strip()).strip()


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

    levels_valid = all(x.get("bt_level") in _BT_CATEGORIES for x in outcomes)
    checks.append({
        "passed": levels_valid,
        "message": "All COs use a recognised revised Bloom level (BT1–BT6).",
    })

    coverage = {
        n: any(n in x.get("mapped_units", []) for x in outcomes)
        for n in (1, 2, 3)
    }
    checks.append({
        "passed": all(coverage.values()),
        "message": "All three syllabus units are represented in the CO–Unit mapping.",
    })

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
        expected = _BT_CATEGORIES.get(co.get("bt_level"))
        actual = str(co.get("bt_category", ""))
        if expected and actual and actual.lower() != expected.lower():
            warnings.append(
                f"{co.get('co_id')}: {co.get('bt_level')} should map to {expected}; check the category."
            )

    for unit_no, covered in coverage.items():
        if not covered:
            warnings.append(f"Unit {unit_no} has no mapped CO.")

    return {
        "passed": all(item["passed"] for item in checks),
        "checks": checks,
        "warnings": warnings,
    }
