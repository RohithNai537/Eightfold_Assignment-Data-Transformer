"""
transformer/normalizers/email.py

Normalize email addresses by converting them to lowercase, stripping whitespace,
and validating standard patterns.
"""

import re
from typing import Optional, List

_EMAIL_PATTERN = re.compile(
    r"^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$"
)


def normalize_email(raw: str) -> Optional[str]:
    """
    Normalizes a raw email address.
    """
    if not raw or not isinstance(raw, str):
        return None

    # Lowercase, clean whitespace, and strip punctuation
    clean = raw.strip().lower()
    # Strip any trailing period
    clean = clean.rstrip(".")

    if _EMAIL_PATTERN.match(clean):
        return clean
        
    return None


def normalize_emails(raw_list: List[str]) -> List[str]:
    """
    Normalizes a list of emails, deduplicating them.
    """
    seen = set()
    result = []
    for raw in raw_list:
        norm = normalize_email(raw)
        if norm and norm not in seen:
            seen.add(norm)
            result.append(norm)
    return result
