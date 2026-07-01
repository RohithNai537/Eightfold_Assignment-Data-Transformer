"""
transformer/pipeline.py

Orchestrates the entire Multi-Source Candidate Data Transformer pipeline:
Ingest -> Detect -> Extract -> Normalize -> Match/Cluster -> Merge -> Score -> Project -> Validate -> Output
Supports multiple candidates, matching criteria (ID, Email, Phone, Name),
and graceful error handling.
"""

import os
import re
import logging
from typing import Any, Dict, List, Optional, Tuple

from transformer.detectors import detect_source_type, SourceType
from transformer.extractors.csv_extractor import CSVExtractor
from transformer.extractors.ats_json_extractor import ATSJsonExtractor
from transformer.extractors.github_extractor import GitHubExtractor
from transformer.extractors.linkedin_extractor import LinkedInExtractor
from transformer.extractors.text_extractor import TextExtractor

from transformer.normalizers.phone import normalize_phones
from transformer.normalizers.date import normalize_date_range
from transformer.normalizers.skills import canonicalize_skills
from transformer.normalizers.location import normalize_location
from transformer.normalizers.company import normalize_company
from transformer.normalizers.email import normalize_emails

from transformer.merger import CandidateMerger
from transformer.scorer import ConfidenceScorer
from transformer.projector import OutputProjector
from transformer.validator import SchemaValidator

logger = logging.getLogger(__name__)


def clean_matching_string(s: Optional[str]) -> str:
    """Helper to clean string for loose matching (lowercase, alphanumeric only)."""
    if not s or not isinstance(s, str):
        return ""
    return "".join(c for c in s.lower() if c.isalnum())


def records_match(r1: Dict[str, Any], r2: Dict[str, Any]) -> bool:
    """
    Checks if two candidate records represent the same candidate.
    Matching priority (per assignment spec):
      1. Candidate ID
      2. Email
      3. Phone
      4. LinkedIn URL
      5. GitHub URL
      6. Full Name
    """
    # 1. Candidate ID
    id1 = r1.get("candidate_id")
    id2 = r2.get("candidate_id")
    if id1 and id2 and str(id1).strip() == str(id2).strip():
        return True

    # 2. Email overlap (normalised lowercase)
    emails1 = {e.lower().strip() for e in (r1.get("emails") or []) if e}
    emails2 = {e.lower().strip() for e in (r2.get("emails") or []) if e}
    if emails1 & emails2:
        return True

    # 3. Phone overlap
    phones1 = set(r1.get("phones") or [])
    phones2 = set(r2.get("phones") or [])
    if phones1 & phones2:
        return True

    # 4. LinkedIn URL match (strip trailing slash, case-insensitive)
    li1 = (r1.get("links") or {}).get("linkedin") or ""
    li2 = (r2.get("links") or {}).get("linkedin") or ""
    if li1 and li2 and li1.lower().rstrip("/") == li2.lower().rstrip("/"):
        return True

    # 5. GitHub URL match
    gh1 = (r1.get("links") or {}).get("github") or ""
    gh2 = (r2.get("links") or {}).get("github") or ""
    if gh1 and gh2 and gh1.lower().rstrip("/") == gh2.lower().rstrip("/"):
        return True

    # 6. Full Name match (alphanumeric, lowercase)
    name1 = clean_matching_string(r1.get("full_name"))
    name2 = clean_matching_string(r2.get("full_name"))
    if name1 and name2 and name1 == name2:
        return True

    return False


class CandidateTransformerPipeline:
    """
    Main pipeline to transform multi-source candidate inputs into canonical profiles.
    """

    def __init__(self, github_token: Optional[str] = None):
        self.csv_extractor = CSVExtractor()
        self.ats_extractor = ATSJsonExtractor()
        self.github_extractor = GitHubExtractor(token=github_token)
        self.linkedin_extractor = LinkedInExtractor()
        self.text_extractor = TextExtractor()

        self.merger = CandidateMerger()
        self.scorer = ConfidenceScorer()
        self.projector = OutputProjector()
        self.validator = SchemaValidator()

    def process(
        self, 
        sources: List[str], 
        output_config: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """
        Runs the full end-to-end pipeline.
        Clusters extracted records by candidate, merges them separately, and returns a list of results.
        """
        raw_records = []

        # --- Ingest & Extract Stage ---
        for src in sources:
            src = src.strip()
            if not src:
                continue

            src_type = detect_source_type(src)
            logger.info(f"Processing source: {src} (Detected: {src_type.name})")

            extracted = []
            try:
                if src_type == SourceType.CSV:
                    extracted = self.csv_extractor.extract(src)
                elif src_type == SourceType.ATS_JSON:
                    extracted = self.ats_extractor.extract(src)
                elif src_type == SourceType.GITHUB_URL:
                    extracted = self.github_extractor.extract(src)
                elif src_type == SourceType.LINKEDIN_URL:
                    extracted = self.linkedin_extractor.extract(src)
                elif src_type in (SourceType.RESUME_TEXT, SourceType.RECRUITER_NOTES):
                    extracted = self.text_extractor.extract(src)
                else:
                    # Fallback: try text extraction for any local file
                    if os.path.exists(src):
                        extracted = self.text_extractor.extract(src)
                    else:
                        logger.warning(f"Skipping source {src}: Unknown format/path")
                        continue
            except Exception as e:
                logger.error(f"Error extracting from source {src}: {e}", exc_info=True)
                continue

            # Update source metadata
            for rec in extracted:
                if "source_metadata" not in rec:
                    rec["source_metadata"] = {}
                rec["source_metadata"]["source"] = src
                if "type" not in rec["source_metadata"]:
                    rec["source_metadata"]["type"] = src_type.name.lower()
                raw_records.append(rec)

        if not raw_records:
            logger.warning("No candidate records were extracted.")
            return []

        # --- Normalize Stage ---
        normalized_records = []
        for rec in raw_records:
            normalized_records.append(self._normalize_record(rec))

        # --- Match & Group (Clustering) Stage ---
        # Group records that match into the same bucket representing a single candidate.
        candidate_buckets: List[List[Dict[str, Any]]] = []
        for rec in normalized_records:
            matched_bucket = None
            for bucket in candidate_buckets:
                if any(records_match(rec, existing_rec) for existing_rec in bucket):
                    matched_bucket = bucket
                    break
            if matched_bucket is not None:
                matched_bucket.append(rec)
            else:
                candidate_buckets.append([rec])

        results = []

        # --- Merge, Score, Project & Validate Stage per Candidate ---
        for bucket in candidate_buckets:
            # 1. Merge bucket records into single canonical profile
            canonical_record = self.merger.merge(bucket)

            # 2. Score skills & overall confidence
            canonical_record = self.scorer.compute_scores(canonical_record, bucket)

            # 3. Project output if requested
            custom_result = None
            if output_config:
                try:
                    custom_result = self.projector.project(canonical_record, output_config)
                except Exception as e:
                    logger.error(f"Failed to project output for candidate {canonical_record.get('full_name')}: {e}")
                    custom_result = {"error": f"Projection error: {e}"}

            # 4. Schema Validate
            is_valid, errors = self.validator.validate(canonical_record)

            # Compile candidate entry
            candidate_name = canonical_record.get("full_name") or "Unknown Candidate"
            results.append({
                "name": candidate_name,
                "default_output": canonical_record,
                "custom_output": custom_result,
                "schema_valid": is_valid,
                "validation_errors": errors
            })

        return results

    def _normalize_record(self, rec: Dict[str, Any]) -> Dict[str, Any]:
        """
        Normalize fields within a single record.
        """
        norm = rec.copy()
        
        # Normalize name (clean whitespace and format to Title Case)
        if rec.get("full_name"):
            clean_name = " ".join(rec["full_name"].split()).strip()
            norm["full_name"] = clean_name.title() if clean_name else None

        # Normalize Emails
        if rec.get("emails"):
            norm["emails"] = normalize_emails(rec["emails"])

        # Normalize Phones
        if rec.get("phones"):
            norm["phones"] = normalize_phones(rec["phones"])

        # Normalize Skills
        if rec.get("skills"):
            norm["skills"] = canonicalize_skills(rec["skills"])

        # Normalize Location
        # Guard: if the location is already a structured dict (e.g. from a prior
        # normalisation pass or from a test fixture), keep it as-is.
        if rec.get("location"):
            loc = rec["location"]
            if isinstance(loc, dict):
                norm["location"] = loc
            else:
                norm["location"] = normalize_location(str(loc))

        # Normalize Company name in experience list
        if rec.get("experience"):
            normalized_exp = []
            for exp in rec["experience"]:
                start_raw = exp.get("start")
                end_raw = exp.get("end") or "present"
                norm_start, norm_end = normalize_date_range(start_raw, end_raw)
                
                exp_norm = exp.copy()
                exp_norm["start"] = norm_start
                exp_norm["end"] = norm_end
                if exp.get("company"):
                    exp_norm["company"] = normalize_company(exp["company"])
                if exp.get("title"):
                    exp_norm["title"] = " ".join(exp["title"].split()).strip().title()
                normalized_exp.append(exp_norm)
            norm["experience"] = normalized_exp

        # Education normalization
        if rec.get("education"):
            normalized_edu = []
            for edu in rec["education"]:
                edu_norm = edu.copy()
                end_yr = edu.get("end_year")
                if end_yr:
                    try:
                        edu_norm["end_year"] = int(end_yr)
                    except (ValueError, TypeError):
                        edu_norm["end_year"] = None
                if edu.get("institution"):
                    edu_norm["institution"] = " ".join(edu["institution"].split()).strip().title()
                if edu.get("degree"):
                    edu_norm["degree"] = " ".join(edu["degree"].split()).strip().title()
                normalized_edu.append(edu_norm)
            norm["education"] = normalized_edu

        # Certifications capitalization and whitespace cleanup
        if rec.get("certifications"):
            norm["certifications"] = [
                " ".join(cert.split()).strip().title()
                for cert in rec["certifications"]
                if cert and isinstance(cert, str)
            ]

        # Projects name/description cleanup
        if rec.get("projects"):
            normalized_proj = []
            for proj in rec["projects"]:
                proj_norm = proj.copy()
                if proj.get("name"):
                    proj_norm["name"] = " ".join(proj["name"].split()).strip().title()
                if proj.get("description"):
                    proj_norm["description"] = " ".join(proj["description"].split()).strip()
                normalized_proj.append(proj_norm)
            norm["projects"] = normalized_proj

        return norm
