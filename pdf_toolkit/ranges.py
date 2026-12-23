"""Parse user-visible, 1-based PDF queue positions without evaluating input."""
import re

_PART = re.compile(r"([0-9]+)(?:\s*[-\u2013]\s*([0-9]+))?\Z")


def parse_queue_range(text: str, count: int) -> list[int]:
    """Return sorted unique 0-based positions, in current queue order."""
    if type(count) is not int or count < 1:
        raise ValueError("Add PDF pages to the queue first.")
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Enter queue positions, for example 1, 3-5, 8.")
    if len(text) > 4096:
        raise ValueError("The selection is too long. Use short ranges.")
    spans = []
    for part in text.split(","):
        match = _PART.fullmatch(part.strip())
        if match is None:
            raise ValueError("Use comma-separated positions or ranges, for example 1, 3-5, 8.")
        try:
            start = int(match[1])
            end = int(match[2] or match[1])
        except ValueError as exc:
            raise ValueError(f"Queue positions must be from 1 to {count}.") from exc
        if not 1 <= start <= count or not 1 <= end <= count:
            raise ValueError(f"Queue positions must be from 1 to {count}.")
        if end < start:
            raise ValueError("Write each range from its first to last position, like 3-5.")
        spans.append((start - 1, end))
    merged = []
    for lo, hi in sorted(spans):
        if merged and lo <= merged[-1][1]:
            left, right = merged[-1]
            merged[-1] = (left, max(right, hi))
        else:
            merged.append((lo, hi))
    return [i for lo, hi in merged for i in range(lo, hi)]
