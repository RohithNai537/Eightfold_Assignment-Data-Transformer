"""
transformer/extractors/linkedin_extractor.py

Extracts candidate details from a LinkedIn profile URL.
Since the LinkedIn public API requires OAuth, this extractor:
  1. Uses curated offline mocks for known profile slugs (fast, for demos/tests).
  2. Falls back to a lightweight heuristic profile derived from the URL slug.

The returned record follows the same internal schema as all other extractors.
"""

import re
import logging
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


class LinkedInExtractor:
    """
    Extracts candidate information from LinkedIn profile URLs.
    Uses offline mocks for known profiles; falls back to slug-based placeholder data.
    """

    def __init__(self):
        # Curated offline mocks for well-known or demo profiles
        self._offline_mocks: Dict[str, Dict[str, Any]] = {
            "johndoe": {
                "full_name": "John Doe",
                "headline": "Senior Software Engineer at Google",
                "location": "San Francisco, CA, US",
                "emails": ["johndoe@example.com"],
                "phones": [],
                "skills": [
                    "Python", "Django", "Docker", "Kubernetes",
                    "Redis", "AWS", "Microservices",
                ],
                "experience": [
                    {
                        "company": "Google",
                        "title": "Senior Software Engineer",
                        "start": "2018-06",
                        "end": "present",
                        "summary": "Led backend microservices infrastructure.",
                    }
                ],
                "education": [
                    {
                        "institution": "MIT",
                        "degree": "Bachelor's",
                        "field": "Computer Science",
                        "end_year": 2017,
                    }
                ],
                "links": {
                    "linkedin": None,   # filled in dynamically from the URL
                    "github": "https://github.com/johndoe",
                },
            },
            "priyasharma": {
                "full_name": "Priya Sharma",
                "headline": "Senior Data Scientist at Microsoft",
                "location": "Bangalore, KA, IN",
                "emails": ["priya.sharma@techcorp.io"],
                "phones": [],
                "skills": ["Python", "TensorFlow", "PyTorch", "SQL", "Spark", "NLP"],
                "experience": [
                    {
                        "company": "Microsoft",
                        "title": "Data Scientist",
                        "start": "2019-03",
                        "end": "present",
                        "summary": "Built recommendation and NLP pipelines.",
                    }
                ],
                "education": [
                    {
                        "institution": "IIT Bombay",
                        "degree": "Master's",
                        "field": "Data Science",
                        "end_year": 2019,
                    }
                ],
                "links": {
                    "linkedin": None,
                    "github": "https://github.com/priyasharma",
                },
            },
        }

    # ──────────────────────────────────────────────────────────────────────────

    def extract(self, url: str) -> List[Dict[str, Any]]:
        """
        Extract candidate data from a LinkedIn profile URL.

        Args:
            url: Full LinkedIn profile URL, e.g. https://linkedin.com/in/johndoe

        Returns:
            A list with a single internal-format candidate dict, or [] on failure.
        """
        slug = self._parse_slug(url)
        if not slug:
            logger.warning("Could not parse LinkedIn slug from URL: %s", url)
            return []

        mock_key = slug.lower().replace("-", "")  # normalise hyphens
        if mock_key in self._offline_mocks:
            logger.info("Using offline mock for LinkedIn profile: %s", slug)
            record = self._build_record(self._offline_mocks[mock_key], url)
            return [record]

        # Fall back to slug-derived placeholder
        logger.info("No offline mock for '%s'; using fallback placeholder.", slug)
        return [self._fallback_record(slug, url)]

    # ──────────────────────────────────────────────────────────────────────────

    def _parse_slug(self, url: str) -> Optional[str]:
        """Extract the profile slug from a LinkedIn URL."""
        m = re.search(r"linkedin\.com/in/([\w\-]+)/?", url.strip(), re.IGNORECASE)
        return m.group(1) if m else None

    def _build_record(self, mock: Dict[str, Any], url: str) -> Dict[str, Any]:
        """Build an internal-format record from a mock dict."""
        links = dict(mock.get("links") or {})
        links["linkedin"] = url  # always stamp the actual URL

        return {
            "full_name": mock.get("full_name"),
            "emails": list(mock.get("emails") or []),
            "phones": list(mock.get("phones") or []),
            "location": mock.get("location"),
            "links": links,
            "headline": mock.get("headline"),
            "years_experience": mock.get("years_experience"),
            "skills": list(mock.get("skills") or []),
            "experience": [dict(e) for e in (mock.get("experience") or [])],
            "education": [dict(e) for e in (mock.get("education") or [])],
            "source_metadata": {
                "type": "linkedin_profile",
                "url": url,
            },
        }

    def _fallback_record(self, slug: str, url: str) -> Dict[str, Any]:
        """Generate a minimal placeholder when no mock is available."""
        inferred_name = slug.replace("-", " ").title()
        return {
            "full_name": inferred_name,
            "emails": [],
            "phones": [],
            "location": None,
            "links": {"linkedin": url},
            "headline": f"LinkedIn profile: {inferred_name}",
            "years_experience": None,
            "skills": [],
            "experience": [],
            "education": [],
            "source_metadata": {
                "type": "linkedin_profile",
                "url": url,
                "note": "Fallback: no mock data available for this slug.",
            },
        }
