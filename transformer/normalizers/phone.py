"""
transformer/normalizers/phone.py

Normalize phone numbers to E.164 format using the phonenumbers library.
Falls back gracefully if phonenumbers is unavailable or the number is unparseable.
"""

import re
import logging
from typing import Optional, List

logger = logging.getLogger(__name__)

try:
    import phonenumbers
    from phonenumbers import NumberParseException

    _PHONENUMBERS_AVAILABLE = True
except ImportError:
    _PHONENUMBERS_AVAILABLE = False
    logger.warning("phonenumbers library not found; phone normalization will be limited.")


def normalize_phone(raw: str, default_region: str = "US") -> Optional[str]:
    """
    Normalize a phone number string to E.164 format.

    Args:
        raw: Raw phone string (any format).
        default_region: ISO 3166-1 alpha-2 region code for ambiguous numbers.

    Returns:
        E.164 formatted string (e.g. "+14155552671") or None if unparseable.
    """
    if not raw or not isinstance(raw, str):
        return None

    raw = raw.strip()
    if not raw:
        return None

    if _PHONENUMBERS_AVAILABLE:
        try:
            parsed = phonenumbers.parse(raw, default_region)
            if phonenumbers.is_possible_number(parsed) or phonenumbers.is_valid_number(parsed):
                return phonenumbers.format_number(
                    parsed, phonenumbers.PhoneNumberFormat.E164
                )
            # Try without region if with region fails
            parsed = phonenumbers.parse(raw, None)
            if phonenumbers.is_possible_number(parsed) or phonenumbers.is_valid_number(parsed):
                return phonenumbers.format_number(
                    parsed, phonenumbers.PhoneNumberFormat.E164
                )
        except Exception:
            pass  # fall through to regex fallback

    # Regex fallback: strip non-digit chars and prefix +
    digits = re.sub(r"[^\d+]", "", raw)
    if digits.startswith("+"):
        if 7 <= len(digits) <= 16:
            return digits
    elif 10 <= len(digits) <= 15:
        return "+" + digits

    logger.debug("Could not normalize phone: %r", raw)
    return None


def normalize_phones(raw_list: List[str], default_region: str = "US") -> List[str]:
    """
    Normalize a list of phone strings, deduplicating results.
    """
    seen = set()
    result = []
    for raw in raw_list:
        normalized = normalize_phone(raw, default_region)
        if normalized and normalized not in seen:
            seen.add(normalized)
            result.append(normalized)
    return result
