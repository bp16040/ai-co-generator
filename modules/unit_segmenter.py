import re


_HEADING = re.compile(
    r"(?im)^[ \t]*(?:UNIT|MODULE)[ \t]*[-:.–—]?[ \t]*"
    r"(VIII|VII|III|VI|IV|IX|II|X|V|I|[0-9]+)\b"
    r"[ \t]*(?:[-:.–—|][ \t]*)?([^\n]*)$"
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
        title_suffix, separator, inline_content = match.group(2).partition("|")
        title_suffix = title_suffix.strip()
        title = f"Unit {number}" + (f": {title_suffix}" if title_suffix else "")
        body = re.sub(r"(?m)^\[Page \d+\][ \t]*$", "", raw_text[start:end]).strip()
        if separator and inline_content.strip():
            body = "\n".join(part for part in (inline_content.strip(), body) if part)
        found[number] = {"title": title, "content": body}

    return [
        found.get(n, {"title": f"Unit {n}", "content": ""})
        for n in (1, 2, 3)
    ]
