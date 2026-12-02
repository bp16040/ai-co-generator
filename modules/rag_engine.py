import re

from config import MAX_CHARS_PER_UNIT_CHUNK


class SessionRAG:
    """Temporary in-memory retrieval index scoped to one Streamlit session."""

    def __init__(self, session_id: str):
        self.session_id = session_id
        self.chunks = []

    def _split_text(self, text: str, unit_number: int, title: str) -> list:
        text = re.sub(r"\s+", " ", text).strip()
        size = max(400, MAX_CHARS_PER_UNIT_CHUNK)
        result = []
        while text:
            if len(text) <= size:
                piece, text = text, ""
            else:
                cut = text.rfind(" ", 0, size)
                if cut < size // 2:
                    cut = size
                piece, text = text[:cut], text[cut:].strip()
            if piece.strip():
                result.append({
                    "unit_number": unit_number,
                    "title": title,
                    "text": piece.strip(),
                })
        return result

    def build(self, units: list):
        self.close()
        for unit in units:
            self.chunks.extend(self._split_text(
                unit.get("content", ""),
                int(unit.get("unit_number", 0)),
                unit.get("title", ""),
            ))

        return self

    @staticmethod
    def _tokens(text: str) -> set:
        return set(re.findall(r"[a-zA-Z0-9]{3,}", text.lower()))

    def retrieve(self, query: str, top_k: int = 6) -> list:
        if not self.chunks:
            return []

        query_tokens = self._tokens(query)
        scored = []
        positions = {}
        for chunk in self.chunks:
            unit = chunk["unit_number"]
            position = positions.get(unit, 0)
            positions[unit] = position + 1
            tokens = self._tokens(f"{chunk['title']} {chunk['text']}")
            scored.append((len(query_tokens & tokens), -position, chunk))
        ranked = sorted(scored, key=lambda item: item[:2], reverse=True)
        return [chunk for _, _, chunk in ranked[:top_k]]

    def close(self):
        self.chunks = []
