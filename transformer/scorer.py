"""
transformer/scorer.py

Calculates confidence scores for candidate profile fields and overall record.
Provides explanations or ratings (Low, Medium, High).
"""

import logging
from typing import Any, Dict, List

logger = logging.getLogger(__name__)


class ConfidenceScorer:
    """
    Computes per-field, skill-specific, and overall profile confidence scores.
    """

    def compute_scores(self, canonical_record: Dict[str, Any], raw_records: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Calculates confidence score for skills and overall profile.
        Modifies canonical_record in-place.
        """
        # 1. Score Skills
        scored_skills = []
        for skill_entry in canonical_record.get("skills", []):
            name = skill_entry["name"]
            sources = skill_entry.get("sources", [])
            
            # Confidence logic based on cross-source verification
            num_sources = len(sources)
            if num_sources >= 3:
                confidence = 1.0
            elif num_sources == 2:
                confidence = 0.85
            else:
                # Only 1 source
                src = sources[0] if sources else "unknown"
                if src in ("ats_json", "recruiter_csv"):
                    confidence = 0.70
                elif src == "github_profile":
                    confidence = 0.60
                else:
                    confidence = 0.40  # unstructured_text or recruiter_notes

            scored_skills.append({
                "name": name,
                "confidence": confidence,
                "sources": sources
            })
            
        canonical_record["skills"] = scored_skills

        # 2. Compute Overall Confidence Score (scale of 0.0 to 1.0)
        # Weight distributions:
        # - Source Verification & Multiplicity (50%)
        # - Data Completeness (30%)
        # - Skills Trustworthiness (20%)
        
        # --- Multiplicity / Source Agreement (50% max) ---
        agreement_points = 0.0
        
        # Track matches across sources for key identity traits
        names_found = []
        emails_found = []
        phones_found = []
        
        for r in raw_records:
            src_type = r.get("source_metadata", {}).get("type")
            if r.get("full_name"):
                names_found.append((src_type, r["full_name"].lower().strip()))
            if r.get("emails"):
                for e in r["emails"]:
                    emails_found.append((src_type, e.lower().strip()))
            if r.get("phones"):
                for p in r["phones"]:
                    phones_found.append((src_type, p.strip()))

        # Check name agreement
        unique_names = set(n[1] for n in names_found)
        unique_name_sources = set(n[0] for n in names_found)
        if len(unique_names) == 1 and len(unique_name_sources) >= 2:
            agreement_points += 0.20  # Name matches across multiple sources
        elif len(unique_name_sources) == 1:
            agreement_points += 0.10  # Name found in single source

        # Check email agreement
        unique_emails = set(e[1] for e in emails_found)
        unique_email_sources = set(e[0] for e in emails_found)
        if len(unique_emails) >= 1 and len(unique_email_sources) >= 2:
            agreement_points += 0.20  # Email matches across multiple sources
        elif len(unique_email_sources) == 1:
            agreement_points += 0.10

        # Check phone agreement
        unique_phones = set(p[1] for p in phones_found)
        unique_phone_sources = set(p[0] for p in phones_found)
        if len(unique_phones) >= 1 and len(unique_phone_sources) >= 2:
            agreement_points += 0.10
        elif len(unique_phone_sources) == 1:
            agreement_points += 0.05

        # --- Data Completeness (30% max) ---
        completeness_points = 0.0
        if canonical_record.get("full_name"):
            completeness_points += 0.05
        if canonical_record.get("emails"):
            completeness_points += 0.05
        if canonical_record.get("phones"):
            completeness_points += 0.05
        if canonical_record.get("location"):
            completeness_points += 0.05
        if canonical_record.get("experience"):
            completeness_points += 0.05
        if canonical_record.get("education"):
            completeness_points += 0.05

        # --- Skills Score (20% max) ---
        skills_points = 0.0
        if scored_skills:
            avg_skill_conf = sum(s["confidence"] for s in scored_skills) / len(scored_skills)
            skills_points = avg_skill_conf * 0.20
        else:
            skills_points = 0.10  # neutral default if no skills listed

        overall_score = round(agreement_points + completeness_points + skills_points, 2)
        # Cap overall score between 0.1 (minimum for existence) and 1.0
        overall_score = max(0.1, min(1.0, overall_score))
        
        canonical_record["overall_confidence"] = overall_score
        
        return canonical_record
