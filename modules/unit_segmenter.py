import re


_HEADING = re.compile(
    r"(?im)^\s*(?:UNIT|MODULE)\s*[-:.\u2013]?\s*"
    r"(I{1,3}|IV|V|[1-9])\s*(?:[-:.\u2013]\s*)?([^\n]*)$"
)


def detect_units(raw_text: str) -> list:
    """Detect the first three explicitly labelled units; never fabricate unit content."""
    matches = list(_HEADING.finditer(raw_text))
    found = {}

    roman = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5}
    for index, match in enumerate(matches):
        marker = match.group(1).upper()
        number = int(marker) if marker.isdigit() else roman.get(marker)
        if number not in (1, 2, 3) or number in found:
            continue

        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(raw_text)
        title_suffix = match.group(2).strip()
        title = f"Unit {number}" + (f": {title_suffix}" if title_suffix else "")
        found[number] = {"title": title, "content": raw_text[start:end].strip()}

    return [
        found.get(n, {"title": f"Unit {n}", "content": ""})
        for n in (1, 2, 3)
    ]
