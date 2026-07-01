"""
transformer/extractors/csv_extractor.py

Extracts candidate details from a Recruiter CSV export format.
The CSV is expected to have structured rows with fields such as:
name, email, phone, current_company, title, etc.
"""

import csv
import io
import re
import logging
from typing import Any, Dict, List

logger = logging.getLogger(__name__)


class CSVExtractor:
    """
    Extracts candidate information from CSV sources.
    Handles field mappings, missing headers, and cleanups.
    """

    def __init__(self, field_mapping: Dict[str, str] = None):
        """
        Args:
            field_mapping: A dict mapping CSV headers to canonical field names.
                           If None, default mappings are used.
        """
        # Default mapping of lowercase csv header -> canonical field
        self.field_mapping = field_mapping or {
            "candidate_id": "candidate_id",
            "candidate id": "candidate_id",
            "id": "candidate_id",
            "name": "full_name",
            "fullname": "full_name",
            "candidate name": "full_name",
            "candidate_name": "full_name",
            "email": "emails",
            "email_address": "emails",
            "email address": "emails",
            "emails": "emails",
            "phone": "phones",
            "phone_number": "phones",
            "phone number": "phones",
            "phones": "phones",
            "current_company": "current_company",
            "current company": "current_company",
            "company": "current_company",
            "title": "current_title",
            "current_title": "current_title",
            "job_title": "current_title",
            "job title": "current_title",
            "location": "location",
            "address": "location",
            "skills": "skills",
            "experience": "years_experience",
            "years of experience": "years_experience",
            "years_experience": "years_experience",
            "linkedin": "linkedin",
            "github": "github",
        }

    def extract(self, content_or_path: str) -> List[Dict[str, Any]]:
        """
        Parses CSV and returns a list of candidate records.
        """
        records = []
        
        # Read file if it looks like a filepath, otherwise treat as content string
        content = content_or_path
        if "\n" not in content_or_path and (content_or_path.endswith(".csv") or len(content_or_path) < 255):
            try:
                with open(content_or_path, mode="r", encoding="utf-8-sig") as f:
                    content = f.read()
            except Exception as e:
                logger.error(f"Failed to read CSV file {content_or_path}: {e}")
                return []

        f = io.StringIO(content.strip())
        reader = csv.reader(f)
        try:
            headers = next(reader)
        except StopIteration:
            return []

        # Lowercase headers to improve match reliability
        header_map = {}
        for idx, h in enumerate(headers):
            clean_h = h.strip().lower()
            mapped = self.field_mapping.get(clean_h)
            if mapped:
                header_map[idx] = mapped
            else:
                # Keep original header mapping for fallback
                header_map[idx] = clean_h

        for row in reader:
            if not row:
                continue
            
            raw_rec = {}
            for idx, val in enumerate(row):
                if idx < len(headers):
                    field_name = header_map.get(idx)
                    if field_name:
                        raw_rec[field_name] = val.strip() if val else None

            # Reshape into a structured candidate dictionary
            candidate = self._transform_record(raw_rec)
            records.append(candidate)

        return records

    def _transform_record(self, raw: Dict[str, Any]) -> Dict[str, Any]:
        """
        Convert row dict to standard candidate format structure (with list conversions where appropriate)
        before normalizers process it.
        """
        emails = []
        if raw.get("emails"):
            emails = [e.strip() for e in raw["emails"].split(",") if e.strip()]

        phones = []
        if raw.get("phones"):
            phones = [p.strip() for p in raw["phones"].split(",") if p.strip()]

        skills = []
        if raw.get("skills"):
            skills = [s.strip() for s in raw["skills"].split(",") if s.strip()]

        links = {}
        if raw.get("linkedin"):
            links["linkedin"] = raw["linkedin"]
        if raw.get("github"):
            links["github"] = raw["github"]

        years_exp = None
        if raw.get("years_experience"):
            try:
                # Parse number out of something like "5 years" or "3.5"
                num_str = re.findall(r"[-+]?\d*\.\d+|\d+", raw["years_experience"])
                if num_str:
                    years_exp = float(num_str[0])
            except ValueError:
                pass

        # Create experiences entry if current_company or current_title exists
        experience_list = []
        if raw.get("current_company") or raw.get("current_title"):
            experience_list.append({
                "company": raw.get("current_company"),
                "title": raw.get("current_title"),
                "start": None,
                "end": "present",
                "summary": "Current role extracted from CSV"
            })

        return {
            "candidate_id": raw.get("candidate_id"),
            "full_name": raw.get("full_name"),
            "emails": emails,
            "phones": phones,
            "location": raw.get("location"),
            "links": links,
            "headline": raw.get("current_title"),
            "years_experience": years_exp,
            "skills": skills,
            "experience": experience_list,
            "education": [],
            "source_metadata": {
                "type": "recruiter_csv",
                "raw_keys": list(raw.keys())
            }
        }
