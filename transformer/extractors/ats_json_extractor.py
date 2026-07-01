"""
transformer/extractors/ats_json_extractor.py

Extracts candidate details from semi-structured ATS JSON blobs.
ATS JSON blobs typically have custom keys (e.g. "contactInfo", "jobHistory", "technologies") 
that do not match our canonical schema keys.
"""

import json
import logging
from typing import Any, Dict, List

logger = logging.getLogger(__name__)


class ATSJsonExtractor:
    """
    Extracts candidate information from ATS JSON payloads.
    Provides standard path resolution and flexible mapping.
    """

    def __init__(self, mapping_rules: Dict[str, str] = None):
        """
        Args:
            mapping_rules: Optional map overriding how ATS fields map to canonical ones.
        """
        self.mapping_rules = mapping_rules or {}

    def extract(self, content_or_path: str) -> List[Dict[str, Any]]:
        """
        Parses JSON and extracts candidate details.
        """
        content = content_or_path
        if "\n" not in content_or_path and (content_or_path.endswith(".json") or len(content_or_path) < 255):
            try:
                with open(content_or_path, mode="r", encoding="utf-8") as f:
                    content = f.read()
            except Exception as e:
                logger.error(f"Failed to read ATS JSON file {content_or_path}: {e}")
                return []

        try:
            data = json.loads(content)
        except json.JSONDecodeError as e:
            logger.error(f"Failed to decode ATS JSON: {e}")
            return []

        # If data is a list of candidates, extract each; if a single candidate dictionary, wrap in a list
        if isinstance(data, list):
            return [self._parse_candidate(item) for item in data]
        elif isinstance(data, dict):
            # Check if it has a nested "candidates" or similar list
            for key in ["candidates", "results", "data", "records"]:
                if key in data and isinstance(data[key], list):
                    return [self._parse_candidate(item) for item in data[key]]
            return [self._parse_candidate(data)]
        
        return []

    def _parse_candidate(self, raw: Dict[str, Any]) -> Dict[str, Any]:
        """
        Interpret the raw dictionary keys of the ATS schema.
        Handles flat structures as well as deeply nested ones.
        """
        # --- Candidate ID Extraction ---
        candidate_id = raw.get("candidate_id") or raw.get("id") or raw.get("candidateId")

        # --- Name Extraction ---
        full_name = raw.get("full_name") or raw.get("fullName") or raw.get("name")
        if not full_name:
            first = raw.get("first_name") or raw.get("firstName") or raw.get("first") or ""
            last = raw.get("last_name") or raw.get("lastName") or raw.get("last") or ""
            full_name = f"{first} {last}".strip() or None

        # --- Contact Extraction ---
        emails = []
        email_val = raw.get("email") or raw.get("email_address") or raw.get("emailAddress") or raw.get("contact", {}).get("email")
        if email_val:
            emails = [email_val] if isinstance(email_val, str) else list(email_val)

        phones = []
        phone_val = raw.get("phone") or raw.get("phoneNumber") or raw.get("phone_number") or raw.get("contact", {}).get("phone")
        if phone_val:
            phones = [phone_val] if isinstance(phone_val, str) else list(phone_val)

        # --- Location Extraction ---
        location_raw = raw.get("location") or raw.get("address") or raw.get("contact", {}).get("location")
        if isinstance(location_raw, dict):
            # e.g., { "city": "San Francisco", "state": "CA", "country": "US" }
            city = location_raw.get("city") or location_raw.get("town")
            region = location_raw.get("region") or location_raw.get("state") or location_raw.get("province")
            country = location_raw.get("country") or location_raw.get("country_code")
            parts = [p for p in [city, region, country] if p]
            location = ", ".join(parts) if parts else None
        else:
            location = location_raw

        # --- Links Extraction ---
        links = {}
        links_val = raw.get("links") or raw.get("profiles") or raw.get("social") or raw.get("websites")
        if isinstance(links_val, dict):
            for k, v in links_val.items():
                k_lower = k.lower()
                if "linkedin" in k_lower:
                    links["linkedin"] = v
                elif "github" in k_lower:
                    links["github"] = v
                elif "portfolio" in k_lower or "personal" in k_lower:
                    links["portfolio"] = v
                else:
                    if "other" not in links:
                        links["other"] = []
                    links["other"].append(v)
        elif isinstance(links_val, list):
            for l in links_val:
                if isinstance(l, str):
                    if "linkedin.com" in l:
                        links["linkedin"] = l
                    elif "github.com" in l:
                        links["github"] = l
                    else:
                        if "other" not in links:
                            links["other"] = []
                        links["other"].append(l)

        # --- Headline Extraction ---
        headline = raw.get("headline") or raw.get("title") or raw.get("current_title") or raw.get("tagline")

        # --- Years of Experience ---
        years_exp = raw.get("years_experience") or raw.get("yearsExperience") or raw.get("experience_years") or raw.get("total_exp")
        if years_exp is not None:
            try:
                years_exp = float(years_exp)
            except ValueError:
                years_exp = None

        # --- Skills Extraction ---
        skills = []
        skills_val = raw.get("skills") or raw.get("technologies") or raw.get("tech_stack") or raw.get("competencies")
        if isinstance(skills_val, list):
            for s in skills_val:
                if isinstance(s, dict) and "name" in s:
                    skills.append(s["name"])
                elif isinstance(s, str):
                    skills.append(s)
        elif isinstance(skills_val, str):
            skills = [s.strip() for s in skills_val.split(",") if s.strip()]

        # --- Experience Extraction ---
        experience = []
        exp_list = raw.get("experience") or raw.get("work_history") or raw.get("positions") or raw.get("history")
        if isinstance(exp_list, list):
            for exp in exp_list:
                if isinstance(exp, dict):
                    experience.append({
                        "company": exp.get("company") or exp.get("employer"),
                        "title": exp.get("title") or exp.get("role") or exp.get("designation"),
                        "start": exp.get("start_date") or exp.get("startDate") or exp.get("start"),
                        "end": exp.get("end_date") or exp.get("endDate") or exp.get("end") or "present",
                        "summary": exp.get("description") or exp.get("summary") or exp.get("details") or ""
                    })

        # --- Education Extraction ---
        education = []
        edu_list = raw.get("education") or raw.get("schooling") or raw.get("academic") or raw.get("schools")
        if isinstance(edu_list, list):
            for edu in edu_list:
                if isinstance(edu, dict):
                    education.append({
                        "institution": edu.get("institution") or edu.get("school") or edu.get("university"),
                        "degree": edu.get("degree") or edu.get("qualification"),
                        "field": edu.get("field") or edu.get("field_of_study") or edu.get("major") or edu.get("subject"),
                        "end_year": edu.get("end_year") or edu.get("graduation_year") or edu.get("year")
                    })

        return {
            "candidate_id": candidate_id,
            "full_name": full_name,
            "emails": emails,
            "phones": phones,
            "location": location,
            "links": links,
            "headline": headline,
            "years_experience": years_exp,
            "skills": skills,
            "experience": experience,
            "education": education,
            "source_metadata": {
                "type": "ats_json",
                "raw_keys": list(raw.keys())
            }
        }
