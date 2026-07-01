"""
transformer/normalizers/location.py

Normalize location strings using pycountry or simple heuristic fallbacks.
Maps country names/codes to ISO-3166-1 alpha-2 format.
Extracts city, region, and country from typical string formats like "San Francisco, CA, United States".
"""

import re
import logging
from typing import Dict, Optional

logger = logging.getLogger(__name__)

try:
    import pycountry
    _PYCOUNTRY_AVAILABLE = True
except ImportError:
    _PYCOUNTRY_AVAILABLE = False
    logger.warning("pycountry library not found; location country normalization will be limited.")


# Hardcoded fallback mappings for common country names to ISO alpha-2 codes
_COUNTRY_FALLBACKS = {
    "united states": "US",
    "united states of america": "US",
    "usa": "US",
    "united kingdom": "GB",
    "uk": "GB",
    "great britain": "GB",
    "india": "IN",
    "canada": "CA",
    "germany": "DE",
    "deutschland": "DE",
    "france": "FR",
    "australia": "AU",
    "china": "CN",
    "japan": "JP",
    "netherlands": "NL",
    "holland": "NL",
    "singapore": "SG",
    "switzerland": "CH",
}


def lookup_country_code(name_or_code: str) -> Optional[str]:
    """
    Look up ISO 3166-1 alpha-2 country code.
    """
    if not name_or_code:
        return None
    
    clean = name_or_code.strip().lower()
    
    # Check fallback map first
    if clean in _COUNTRY_FALLBACKS:
        return _COUNTRY_FALLBACKS[clean]
        
    # Standard 2-letter code check
    if len(clean) == 2:
        return clean.upper()

    if _PYCOUNTRY_AVAILABLE:
        try:
            # Try by code first
            country = pycountry.countries.get(alpha_2=clean.upper())
            if country:
                return country.alpha_2
                
            country = pycountry.countries.get(alpha_3=clean.upper())
            if country:
                return country.alpha_2
                
            # Try fuzzy lookup
            country = pycountry.countries.lookup(clean)
            if country:
                return country.alpha_2
        except LookupError:
            pass

    return None


def normalize_location(raw: str) -> Dict[str, Optional[str]]:
    """
    Normalize location string to { "city": str or None, "region": str or None, "country": ISO-3166-2-like }
    
    Example:
    "San Francisco, CA, USA" -> { "city": "San Francisco", "region": "CA", "country": "US" }
    "London, UK" -> { "city": "London", "region": None, "country": "GB" }
    "Bengaluru, Karnataka, India" -> { "city": "Bengaluru", "region": "Karnataka", "country": "IN" }
    """
    result = {"city": None, "region": None, "country": None}
    
    if not raw or not isinstance(raw, str):
        return result
        
    raw = raw.strip()
    if not raw:
        return result
        
    # Split by comma
    parts = [p.strip() for p in raw.split(",") if p.strip()]
    
    if len(parts) == 1:
        # Check if it's a country
        cc = lookup_country_code(parts[0])
        if cc:
            result["country"] = cc
        else:
            result["city"] = parts[0]
            
    elif len(parts) == 2:
        # Try if second part is country
        cc = lookup_country_code(parts[1])
        if cc:
            result["city"] = parts[0]
            result["country"] = cc
        else:
            result["city"] = parts[0]
            result["region"] = parts[1]
            
    elif len(parts) >= 3:
        # e.g. City, Region, Country
        cc = lookup_country_code(parts[-1])
        if cc:
            result["country"] = cc
            result["region"] = parts[-2]
            result["city"] = ", ".join(parts[:-2])
        else:
            result["region"] = parts[-1]
            result["city"] = ", ".join(parts[:-1])
            
    return result
