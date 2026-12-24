import json
import re

from app.core.logging import logger
from app.core.masking import mask_for_log

_COMMON_FIXES = [
    (re.compile(r"}\s*,\s*([}\]])"), r"}\1"),
    (re.compile(r",\s*(?=[}\]])"), r""),
    (re.compile(r"\u201c|\u201d"), '"'),
    (re.compile(r"\u2018|\u2019"), "'"),
]


def _repair_json(text: str) -> str:
    for pattern, replacement in _COMMON_FIXES:
        text = pattern.sub(replacement, text)
    return text


def parse_json_object(raw: str, *, required_keys: tuple[str, ...] = (), outer_only: bool = False) -> dict | None:
    text = raw.strip()
    if required_keys or outer_only:
        # Recover complete outer objects only; a truncated verdict must not yield an inner finding.
        matches = []
        depth, start, quoted, escaped = 0, 0, False, False
        for index, char in enumerate(text):
            if depth and quoted:
                if escaped:
                    escaped = False
                elif char == "\\":
                    escaped = True
                elif char == '"':
                    quoted = False
                continue
            if depth and char == '"':
                quoted = True
            elif char == "{":
                if not depth:
                    start = index
                depth += 1
            elif char == "}" and depth:
                depth -= 1
                if not depth:
                    result = _try_parse(text[start:index + 1])
                    if result is not None and all(key in result for key in required_keys):
                        matches.append(result)
        return matches[0] if len(matches) == 1 and not depth else None
    fenced = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
    if fenced:
        text = fenced.group(1).strip()

    result = _try_parse(text)
    if result is not None:
        return result

    json_block = re.search(r"\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}", text, re.DOTALL)
    if json_block:
        result = _try_parse(json_block.group(0))
        if result is not None:
            return result

    logger.warning("QA JSON parse failed. Raw LLM output (first 500 chars): %s", mask_for_log(raw))
    return None


def _try_parse(text: str) -> dict | None:
    try:
        result = json.loads(text)
    except (json.JSONDecodeError, TypeError):
        pass
    else:
        return result if isinstance(result, dict) else None

    repaired = _repair_json(text)
    try:
        result = json.loads(repaired)
    except (json.JSONDecodeError, TypeError):
        return None
    return result if isinstance(result, dict) else None
