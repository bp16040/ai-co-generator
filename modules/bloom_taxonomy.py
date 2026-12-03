"""Revised Bloom levels and action verbs from the supplied reference chart."""

import re


TAXONOMY = {
    "BT1": (
        "Remembering", "Recall previously learned facts, terms, and basic concepts.",
        "choose|define|find|identify|label|list|match|name|omit|recall|relate|select|show|spell|tell",
    ),
    "BT2": (
        "Understanding", "Demonstrate understanding by organizing, interpreting, or explaining ideas.",
        "classify|compare|contrast|demonstrate|explain|extend|illustrate|infer|interpret|outline|"
        "relate|rephrase|show|summarize|translate",
    ),
    "BT3": (
        "Applying", "Use acquired knowledge, techniques, or rules to solve problems in new situations.",
        "apply|build|choose|construct|develop|experiment with|identify|interview|make use of|"
        "model|organize|plan|select|solve|utilize",
    ),
    "BT4": (
        "Analyzing", "Break information into parts, identify causes, and use evidence to draw inferences.",
        "analyze|assume|categorize|classify|compare|contrast|discover|dissect|distinguish|divide|"
        "examine|function|inspect|list|simplify|survey|take part in|test for",
    ),
    "BT5": (
        "Evaluating", "Make and defend judgments about ideas or work using criteria.",
        "agree|appraise|assess|award|choose|compare|conclude|criticize|decide|deduct|defend|"
        "determine|disprove|estimate|evaluate|explain|influence|interpret|judge|justify|mark|"
        "measure|perceive|prioritize|prove|rate|recommend|rule on|select|support|value",
    ),
    "BT6": (
        "Creating", "Combine elements into a new pattern or propose an original solution.",
        "adapt|build|change|choose|combine|compile|compose|construct|create|delete|design|develop|"
        "discuss|elaborate|estimate|formulate|happen|imagine|improve|invent|make up|maximize|"
        "minimize|modify|originate|plan|predict|propose|suppose|test",
    ),
}
# The chart lists Solve under Applying and Creating. Use Applying for CO mapping.
BT_CATEGORIES = {level: category for level, (category, _, _) in TAXONOMY.items()}
_VERB_LEVELS: dict[str, set[str]] = {}
for level, (_, _, verbs) in TAXONOMY.items():
    for verb in verbs.split("|"):
        _VERB_LEVELS.setdefault(verb, set()).add(level)

# Retain spellings used in existing outcomes.
_VERB_LEVELS["analyse"] = _VERB_LEVELS["analyze"]
_VERB_LEVELS["summarise"] = _VERB_LEVELS["summarize"]
_VERB_LEVELS["utilise"] = _VERB_LEVELS["utilize"]

_ACTION_PATTERN = re.compile(
    r"^(?:" + "|".join(
        re.escape(verb).replace(r"\ ", r"\s+")
        for verb in sorted(_VERB_LEVELS, key=len, reverse=True)
    ) + r")\b",
    re.IGNORECASE,
)
_LEVEL_PATTERN = re.compile(r"\bBT\s*([1-6])\b", re.IGNORECASE)


def opening_action(body: str) -> str:
    """Read the longest approved verb phrase at the start of an outcome."""
    match = _ACTION_PATTERN.match(body)
    return " ".join(match[0].lower().split()) if match else ""


def normalize_level(action: str, reported_level: object) -> str:
    """Correct unique mappings and retain a compatible level for shared verbs."""
    allowed = _VERB_LEVELS.get(action, set())
    if len(allowed) == 1:
        return next(iter(allowed))
    reported = {f"BT{number}" for number in _LEVEL_PATTERN.findall(str(reported_level))}
    return max(allowed & reported, default="")


def taxonomy_prompt() -> str:
    return "\n".join(
        f"  {level} {category}: {definition} Actions: {verbs.replace('|', ', ')}."
        for level, (category, definition, verbs) in TAXONOMY.items()
    )
