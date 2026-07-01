"""
transformer/normalizers/company.py

Standardizes and normalizes company names.
Removes corporate suffixes (LLC, Inc, Ltd, Corp) and resolves synonyms.
Converts to clean title-case with standard spacing.
"""

import re
from typing import Optional

# Predefined mappings for common corporations to avoid duplicates
_COMPANY_SYNONYMS = {
    "google": "Google",
    "google inc": "Google",
    "google llc": "Google",
    "alphabet": "Google",
    "facebook": "Meta",
    "facebook inc": "Meta",
    "meta": "Meta",
    "meta platforms": "Meta",
    "meta platforms inc": "Meta",
    "microsoft": "Microsoft",
    "microsoft corp": "Microsoft",
    "microsoft corporation": "Microsoft",
    "amazon": "Amazon",
    "amazon.com": "Amazon",
    "netflix": "Netflix",
    "netflix inc": "Netflix",
    "apple": "Apple",
    "apple inc": "Apple",
    "twitter": "X (Twitter)",
    "twitter inc": "X (Twitter)",
}

# Corporate suffixes to strip (only at the end of the string)
_SUFFIXES_PATTERN = re.compile(
    r"\b(inc|llc|ltd|corp|corporation|incorporated|gmbh|sa|pvt|private)\b\.?$",
    re.IGNORECASE
)


def normalize_company(raw: str) -> Optional[str]:
    """
    Standardize a company name.
    """
    if not raw or not isinstance(raw, str):
        return None

    # Clean whitespace
    clean = " ".join(raw.split()).strip()
    if not clean:
        return None

    # Try mapping exact lowercase
    key = clean.lower()
    if key in _COMPANY_SYNONYMS:
        return _COMPANY_SYNONYMS[key]

    # Clean suffixes
    cleaned = _SUFFIXES_PATTERN.sub("", clean)
    # Strip any trailing commas or spaces
    cleaned = re.sub(r"[\s,.\-]+$", "", cleaned).strip()
    cleaned = re.sub(r"^[\s,.\-]+", "", cleaned).strip()

    # Clean whitespace again after replacement
    cleaned = " ".join(cleaned.split()).strip()

    if not cleaned:
        # Fall back to original clean if empty after suffix stripping
        cleaned = clean

    # Final map check on suffix-stripped version
    key_stripped = cleaned.lower()
    if key_stripped in _COMPANY_SYNONYMS:
        return _COMPANY_SYNONYMS[key_stripped]

    # Standardize capitalization: Title Case
    return cleaned.title()
