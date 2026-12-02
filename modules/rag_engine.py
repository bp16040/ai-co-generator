import math
import re

from config import GEMINI_EMBEDDING_MODEL, MAX_CHARS_PER_UNIT_CHUNK, get_gemini_client


class SessionRAG:
    """Temporary in-memory retrieval index scoped to one Streamlit session."""

    def __init__(self, session_id: str, client=None):
        self.session_id = session_id
        self.client = client if client is not None else get_gemini_client()
        self.chunks = []
        self.vectors = []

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

        if self.client:
            vectors = []
            try:
                for chunk in self.chunks:
                    result = self.client.models.embed_content(
                        model=GEMINI_EMBEDDING_MODEL,
                        contents=chunk["text"],
                    )
                    vectors.append(list(result.embeddings[0].values))
                self.vectors = vectors
            except Exception:
                self.vectors = []
        return self

    @staticmethod
    def _tokens(text: str) -> set:
        return set(re.findall(r"[a-zA-Z0-9]{3,}", text.lower()))

    def retrieve(self, query: str, top_k: int = 6) -> list:
        if not self.chunks:
            return []

        if self.client and len(self.vectors) == len(self.chunks) and self.vectors:
            try:
                result = self.client.models.embed_content(
                    model=GEMINI_EMBEDDING_MODEL,
                    contents=query,
                )
                q = list(result.embeddings[0].values)
                qnorm = math.sqrt(sum(x * x for x in q)) or 1.0
                scored = []
                for chunk, vector in zip(self.chunks, self.vectors):
                    denom = qnorm * (math.sqrt(sum(x * x for x in vector)) or 1.0)
                    similarity = sum(a * b for a, b in zip(q, vector)) / denom
                    scored.append((similarity, chunk))
                return [item[1] for item in sorted(scored, key=lambda x: x[0], reverse=True)[:top_k]]
            except Exception:
                pass

        query_tokens = self._tokens(query)
        scored = []
        for chunk in self.chunks:
            tokens = self._tokens(chunk["text"])
            score = len(query_tokens & tokens) / max(1, len(query_tokens))
            scored.append((score, chunk))
        return [item[1] for item in sorted(scored, key=lambda x: x[0], reverse=True)[:top_k]]

    def close(self):
        self.chunks = []
        self.vectors = []
