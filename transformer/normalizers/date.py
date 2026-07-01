"""
transformer/normalizers/date.py

Normalize date strings to YYYY-MM format.
Handles many common formats using python-dateutil with explicit fallbacks.
"""

import re
import logging
from typing import Optional, Tuple

logger = logging.getLogger(__name__)

try:
    from dateutil import parser as dateutil_parser
    from dateutil.parser import ParserError
    _DATEUTIL_AVAILABLE = True
except ImportError:
    _DATEUTIL_AVAILABLE = False
    logger.warning("python-dateutil not found; date normalization will use regex only.")


# Patterns for known date-like strings
_YEAR_ONLY = re.compile(r"^\s*(\d{4})\s*$")
_YEAR_MONTH = re.compile(r"^\s*(\d{4})[-/\s](\d{1,2})\s*$")
_MONTH_YEAR_WORD = re.compile(
    r"^\s*(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
    r"jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
    r"[\s,\-]+(\d{4})\s*$",
    re.IGNORECASE,
)
_PRESENT_WORDS = re.compile(
    r"^\s*(present|current|now|ongoing|till date|to date|today)\s*$", re.IGNORECASE
)

_MONTH_MAP = {
    "jan": "01", "january": "01",
    "feb": "02", "february": "02",
    "mar": "03", "march": "03",
    "apr": "04", "april": "04",
    "may": "05",
    "jun": "06", "june": "06",
    "jul": "07", "july": "07",
    "aug": "08", "august": "08",
    "sep": "09", "september": "09",
    "oct": "10", "october": "10",
    "nov": "11", "november": "11",
    "dec": "12", "december": "12",
}


def normalize_date(raw: str) -> Optional[str]:
    """
    Normalize a date string to YYYY-MM format.

    Args:
        raw: Any date-like string.

    Returns:
        "YYYY-MM" string or None if unparseable.
        Returns "present" for current/ongoing values.
    """
    if not raw or not isinstance(raw, str):
        return None

    raw = raw.strip()
    if not raw:
        return None

    # Handle "present" keywords
    if _PRESENT_WORDS.match(raw):
        return "present"

    # Year only → YYYY-01
    m = _YEAR_ONLY.match(raw)
    if m:
        return f"{m.group(1)}-01"

    # YYYY-MM or YYYY/MM
    m = _YEAR_MONTH.match(raw)
    if m:
        year, month = m.group(1), m.group(2).zfill(2)
        return f"{year}-{month}"

    # "Jan 2022" or "January, 2022"
    m = _MONTH_YEAR_WORD.match(raw)
    if m:
        month_str = m.group(1).lower()
        year = m.group(2)
        month = _MONTH_MAP.get(month_str, "01")
        return f"{year}-{month}"

    # dateutil fallback for full dates
    if _DATEUTIL_AVAILABLE:
        try:
            dt = dateutil_parser.parse(raw, fuzzy=True)
            return f"{dt.year}-{str(dt.month).zfill(2)}"
        except (ParserError, OverflowError, ValueError):
            pass

    logger.debug("Could not normalize date: %r", raw)
    return None


def normalize_date_range(start_raw: str, end_raw: str) -> Tuple[Optional[str], Optional[str]]:
    """
    Normalize a date range (start, end) pair.

    Returns:
        Tuple of (normalized_start, normalized_end).
        End may be "present".
    """
    return normalize_date(start_raw), normalize_date(end_raw)
