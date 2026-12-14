"""Grounding check: every data number in an answer must come from tool results.

The assistant may only restate figures that the tools returned. This module
extracts every number from a drafted answer (Western and Arabic-Indic digits,
thousands separators, Arabic decimal and thousands signs), and accepts it only
when a tool result holds the same value up to reasonable rounding or formatting.

Two kinds of number are accepted without an exact match:

* non-data numbers — the fixed 5/10/15-minute walking thresholds, list numbering
  and the ends of a "0 to 100" scale;
* a sum or difference of two numbers that appear in one and the same tool result,
  which is how a before/after change is written ("the share rose by 6.7 points").
  Nothing else is ever derived: no products, no cross-result arithmetic.

Nothing here logs answer text.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Iterable, Sequence

#: Fixed walking thresholds that may appear in any answer.
THRESHOLD_NUMBERS = frozenset({5.0, 10.0, 15.0})

#: The ends of a "0 to 100" scale; allowed only in a scale phrase (see below).
SCALE_NUMBERS = frozenset({0.0, 100.0})

_TRANSLATION = str.maketrans(
    "٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹٫٬،",
    "01234567890123456789.,,",
)

_NUMBER_PATTERN = re.compile(r"\d+(?:[.,]\d+)*")

_THRESHOLD_SUFFIXES = ("min", "-min", "minute", " دقيق", "دقيقة", "دقائق")

#: "44 out of 100", "44/100", "44 من 100" — a scale, not a measured value.
_SCALE_CONTEXT = re.compile(
    r"(?:out\s+of(?:\s+(?:a|the))?(?:\s+(?:possible|maximum|total|full))?|of|/"
    r"|من\s+أصل|من|في)\s*$",
    re.IGNORECASE,
)

_GROUPED_THOUSANDS = re.compile(r"^\d{1,3}(?:,\d{3})+$")

#: Typographic spaces models use to group thousands ("10 222" with U+202F).
_GROUP_SPACES = re.compile(
    "(?<=\\d)[\u00a0\u2007\u2009\u202f](?=\\d{3}(?!\\d))"
)


def normalise_text(text: str) -> str:
    """Map Arabic-Indic digits and separators onto ASCII, character for character."""
    return _GROUP_SPACES.sub(",", text.translate(_TRANSLATION))


@dataclass(frozen=True)
class ExtractedNumber:
    """One number found in a text, with its precision and normalised offsets."""

    value: float
    decimals: int
    raw: str
    start: int = 0
    end: int = 0


def _to_float(token: str, start: int, end: int) -> ExtractedNumber | None:
    """Parse a matched token into a value plus its written precision."""
    token = token.strip(".,")
    if not token:
        return None
    if token.count(",") and token.count("."):
        # "1,240.5" — commas group thousands, the dot is the decimal point.
        normalised = token.replace(",", "")
    elif _GROUPED_THOUSANDS.match(token):
        # "1,240" — grouped thousands, not a decimal comma.
        normalised = token.replace(",", "")
    else:
        # "15,2" or "15.21" — a single decimal separator.
        normalised = token.replace(",", ".")
    if normalised.count(".") > 1:
        return None
    try:
        value = float(normalised)
    except ValueError:
        return None
    decimals = len(normalised.split(".", 1)[1]) if "." in normalised else 0
    return ExtractedNumber(value=value, decimals=decimals, raw=token, start=start, end=end)


def extract_numbers(text: str) -> list[ExtractedNumber]:
    """Return every number written in ``text``, Arabic-Indic digits included."""
    if not text:
        return []
    normalised_text = normalise_text(text)
    found: list[ExtractedNumber] = []
    for match in _NUMBER_PATTERN.finditer(normalised_text):
        parsed = _to_float(match.group(0), match.start(), match.end())
        if parsed is not None:
            found.append(parsed)
    return found


def _is_list_numbering(text: str, start: int, end: int) -> bool:
    """True for a leading "1." / "2)" list marker at the start of a line."""
    tail = text[end : end + 1]
    if tail not in {".", ")"}:
        return False
    line_start = text.rfind("\n", 0, start) + 1
    return text[line_start:start].strip() == ""


def _is_threshold_mention(text: str, start: int, end: int) -> bool:
    tail = text[end : end + 14].lower()
    return any(tail.startswith(suffix) for suffix in _THRESHOLD_SUFFIXES)


def _is_scale_mention(text: str, start: int, end: int) -> bool:
    """True for the 0 or 100 of a scale phrase, e.g. "out of 100"."""
    del end
    if start == 0:
        return False
    return bool(_SCALE_CONTEXT.search(text[max(0, start - 26) : start]))


def collect_numbers(payload: Any) -> list[float]:
    """Flatten every number reachable from a JSON-like tool result."""
    collected: list[float] = []

    def walk(node: Any) -> None:
        if isinstance(node, bool) or node is None:
            return
        if isinstance(node, (int, float)):
            collected.append(float(node))
            return
        if isinstance(node, str):
            collected.extend(number.value for number in extract_numbers(node))
            return
        if isinstance(node, dict):
            for value in node.values():
                walk(value)
            return
        if isinstance(node, (list, tuple)):
            for value in node:
                walk(value)

    walk(payload)
    return collected


def derived_numbers(tool_results: Iterable[Any]) -> list[float]:
    """Sums and differences of two numbers taken from the same tool result.

    The tools already return the changes they computed, and the model is told to
    quote them. This keeps a drafted difference ("it rises by 6.7 points") from
    being rejected, without allowing arithmetic the tools never did: the pair
    must come from one and the same result, and only ``a + b`` and ``|a - b|``
    are allowed. Threshold numbers are left out of the pool, since adding 15 to a
    figure is not a calculation about the data.
    """
    values: list[float] = []
    for result in tool_results:
        pool = [
            number
            for number in collect_numbers(result)
            if number not in THRESHOLD_NUMBERS
        ]
        for index, first in enumerate(pool):
            for second in pool[index + 1 :]:
                values.append(abs(first - second))
                values.append(first + second)
    return values


def _matches(value: float, decimals: int, candidate: float) -> bool:
    """True when ``candidate`` equals ``value`` up to rounding or formatting."""
    if value == candidate:
        return True
    rounding_tolerance = 0.5 * (10 ** -decimals) + 1e-9
    relative_tolerance = 0.01 * abs(candidate)
    return abs(candidate - value) <= max(rounding_tolerance, relative_tolerance)


def ungrounded_numbers(
    answer: str,
    tool_numbers: Iterable[float],
    derived: Sequence[float] = (),
) -> list[str]:
    """Return the numbers in ``answer`` that no tool result supports.

    ``derived`` holds the sums and differences produced by :func:`derived_numbers`.
    """
    candidates = [*tool_numbers, *derived]
    normalised = normalise_text(answer or "")
    missing: list[str] = []
    for number in extract_numbers(answer or ""):
        if number.value in THRESHOLD_NUMBERS:
            continue
        if _is_list_numbering(normalised, number.start, number.end):
            continue
        if _is_threshold_mention(normalised, number.start, number.end):
            continue
        if number.value in SCALE_NUMBERS and _is_scale_mention(
            normalised, number.start, number.end
        ):
            continue
        if any(
            _matches(number.value, number.decimals, candidate)
            for candidate in candidates
        ):
            continue
        missing.append(number.raw)
    return missing


def is_grounded(answer: str, tool_results: Iterable[Any]) -> bool:
    """True when every data number in ``answer`` appears in the tool results."""
    results = list(tool_results)
    numbers = collect_numbers(results)
    return not ungrounded_numbers(answer, numbers, derived_numbers(results))


def with_tool_numbers(*tool_results: Any) -> list[float]:
    """Convenience helper for tests and callers that already have results."""
    return collect_numbers(list(tool_results))
