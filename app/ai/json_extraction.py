"""Shared helper for pulling a JSON object out of an LLM's raw text response.

Models sometimes wrap a requested JSON object in a fenced code block or add
stray text around it despite being asked for "ONLY a JSON object" — this
finds the first balanced `{...}` regardless.
"""

from __future__ import annotations

import re


def extract_json_object(raw: str) -> str | None:
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\n?", "", text)
        text = re.sub(r"\n?```$", "", text).strip()
    start = text.find("{")
    if start == -1:
        return None
    depth = 0
    for i in range(start, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return text[start : i + 1]
    return None
