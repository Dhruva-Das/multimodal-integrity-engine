import math


def format_ts(seconds: float, ceil: bool = False) -> str:
    total = math.ceil(seconds) if ceil else math.floor(seconds)
    total = max(total, 0)
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    return f"{h:02d}:{m:02d}:{s:02d}"


def format_span(start: float, end: float) -> str:
    """'00:00:24 - 00:00:36' — start rounded down, end rounded up."""
    return f"{format_ts(start)} - {format_ts(end, ceil=True)}"
