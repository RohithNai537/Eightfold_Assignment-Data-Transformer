"""
transformer/merger.py

Merges multiple normalized candidate records into a single canonical record.
Resolves conflicts using source confidences:
- Chosen value is taken from the source with the highest confidence score.
- Every field contains a provenance entry recording: field, source, method, confidence.
- Deduplicates lists (emails, phones, links, skills, experience, education, projects, certifications).

Source Confidence Scores:
1. ats_json (0.95)
2. recruiter_csv (0.90)
3. github_profile (0.75)
4. unstructured_text (0.50)
5. recruiter_notes (0.40)
"""

import logging
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# Source priority score / confidence rating
SOURCE_CONFIDENCES = {
    "ats_json": 0.95,
    "recruiter_csv": 0.90,
    "github_profile": 0.75,
    "linkedin_profile": 0.70,
    "unstructured_text": 0.50,
    "recruiter_notes": 0.40,
}


class CandidateMerger:
    """
    Merges candidate profiles with provenance tracking and conflict resolution.
    """

    def merge(self, records: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Merge list of normalized candidate records into a single profile.
        """
        if not records:
            return {}

        canonical = {
            "candidate_id": None,
            "full_name": None,
            "emails": [],
            "phones": [],
            "location": None,
            "links": {"linkedin": None, "github": None, "portfolio": None, "other": []},
            "headline": None,
            "years_experience": None,
            "skills": [],
            "experience": [],
            "education": [],
            "projects": [],
            "certifications": [],
            "provenance": [],
        }

        # Provenance tracks: { "field": str, "source": str, "method": str, "confidence": float }
        provenance_log = []

        def get_source_confidence(rec: Dict[str, Any]) -> float:
            src_type = rec.get("source_metadata", {}).get("type", "unknown")
            return SOURCE_CONFIDENCES.get(src_type, 0.30)

        def get_source_type(rec: Dict[str, Any]) -> str:
            return rec.get("source_metadata", {}).get("type", "unknown")

        # --- Conflict Resolution for Single-Value Fields ---
        def resolve_single_field(field_name: str, method: str = "highest_confidence_select"):
            best_value = None
            best_conf = -1.0
            best_source = "unknown"

            for r in records:
                val = r.get(field_name)
                # Skip empty/None
                if val is None or val == "":
                    continue
                conf = get_source_confidence(r)
                if conf > best_conf:
                    best_conf = conf
                    best_value = val
                    best_source = get_source_type(r)

            if best_value is not None:
                canonical[field_name] = best_value
                provenance_log.append({
                    "field": field_name,
                    "source": best_source,
                    "method": method,
                    "confidence": best_conf
                })

        # Resolve single-value fields
        resolve_single_field("candidate_id", "primary_id_select")
        resolve_single_field("full_name", "highest_confidence_select")
        resolve_single_field("location", "highest_confidence_select")
        resolve_single_field("headline", "highest_confidence_select")
        resolve_single_field("years_experience", "highest_confidence_select")

        # --- Aggregate and Deduplicate List Fields ---
        def merge_list_field(field_name: str):
            seen = set()
            for r in records:
                items = r.get(field_name)
                if not items:
                    continue
                src_type = get_source_type(r)
                conf = get_source_confidence(r)
                for item in items:
                    if not item:
                        continue
                    # Standard clean for uniqueness
                    item_clean = str(item).strip().lower()
                    if item_clean not in seen:
                        seen.add(item_clean)
                        canonical[field_name].append(item)
                        provenance_log.append({
                            "field": f"{field_name}[]",
                            "source": src_type,
                            "method": "extraction_union",
                            "confidence": conf
                        })

        merge_list_field("emails")
        merge_list_field("phones")
        merge_list_field("certifications")

        # --- Merge Links ---
        for r in records:
            links_data = r.get("links")
            if not links_data:
                continue
            src_type = get_source_type(r)
            conf = get_source_confidence(r)

            # Resolve conflicting specific links based on highest confidence
            for link_type in ["linkedin", "github", "portfolio"]:
                val = links_data.get(link_type)
                if val:
                    # If currently empty or if this source has higher confidence
                    current_val = canonical["links"].get(link_type)
                    # Find current confidence from provenance log
                    current_conf = -1.0
                    for p in provenance_log:
                        if p["field"] == f"links.{link_type}":
                            current_conf = p["confidence"]
                            break

                    if not current_val or conf > current_conf:
                        canonical["links"][link_type] = val
                        # Update provenance entry
                        provenance_log = [p for p in provenance_log if p["field"] != f"links.{link_type}"]
                        provenance_log.append({
                            "field": f"links.{link_type}",
                            "source": src_type,
                            "method": "link_priority_select",
                            "confidence": conf
                        })

            if links_data.get("other"):
                for other_link in links_data["other"]:
                    if other_link not in canonical["links"]["other"]:
                        canonical["links"]["other"].append(other_link)
                        provenance_log.append({
                            "field": "links.other[]",
                            "source": src_type,
                            "method": "extraction_union",
                            "confidence": conf
                        })

        # --- Merge Skills ---
        for r in records:
            skills = r.get("skills")
            if not skills:
                continue
            src_type = get_source_type(r)
            conf = get_source_confidence(r)
            for skill_name in skills:
                existing_skill = next((s for s in canonical["skills"] if s["name"].lower() == skill_name.lower()), None)
                if not existing_skill:
                    canonical["skills"].append({
                        "name": skill_name,
                        "sources": [src_type]
                    })
                    provenance_log.append({
                        "field": f"skills[{skill_name}]",
                        "source": src_type,
                        "method": "canonicalization",
                        "confidence": conf
                    })
                else:
                    if src_type not in existing_skill["sources"]:
                        existing_skill["sources"].append(src_type)

        # --- Merge Experience (deduplicate by company + title) ---
        for r in records:
            experience_list = r.get("experience")
            if not experience_list:
                continue
            src_type = get_source_type(r)
            conf = get_source_confidence(r)
            for exp in experience_list:
                comp = exp.get("company")
                tit = exp.get("title")
                if not comp and not tit:
                    continue

                dup = False
                for existing_exp in canonical["experience"]:
                    if (existing_exp.get("company") or "").lower() == (comp or "").lower() and \
                       (existing_exp.get("title") or "").lower() == (tit or "").lower():
                        dup = True
                        # Merge summaries or start/end dates if missing
                        if not existing_exp.get("summary") and exp.get("summary"):
                            existing_exp["summary"] = exp["summary"]
                        if not existing_exp.get("start") and exp.get("start"):
                            existing_exp["start"] = exp["start"]
                        break

                if not dup:
                    canonical["experience"].append(exp)
                    provenance_log.append({
                        "field": "experience[]",
                        "source": src_type,
                        "method": "nested_extraction",
                        "confidence": conf
                    })

        # --- Merge Education (deduplicate by institution) ---
        for r in records:
            education_list = r.get("education")
            if not education_list:
                continue
            src_type = get_source_type(r)
            conf = get_source_confidence(r)
            for edu in education_list:
                inst = edu.get("institution")
                if not inst:
                    continue

                dup = False
                for existing_edu in canonical["education"]:
                    if (existing_edu.get("institution") or "").lower() == inst.lower():
                        dup = True
                        # Merge degree/field if missing
                        if not existing_edu.get("degree") and edu.get("degree"):
                            existing_edu["degree"] = edu["degree"]
                        if not existing_edu.get("field") and edu.get("field"):
                            existing_edu["field"] = edu["field"]
                        break

                if not dup:
                    canonical["education"].append(edu)
                    provenance_log.append({
                        "field": "education[]",
                        "source": src_type,
                        "method": "nested_extraction",
                        "confidence": conf
                    })

        # --- Merge Projects (deduplicate by name) ---
        for r in records:
            projects_list = r.get("projects")
            if not projects_list:
                continue
            src_type = get_source_type(r)
            conf = get_source_confidence(r)
            for proj in projects_list:
                p_name = proj.get("name")
                if not p_name:
                    continue

                dup = False
                for existing_proj in canonical["projects"]:
                    if existing_proj.get("name", "").lower() == p_name.lower():
                        dup = True
                        if not existing_proj.get("description") and proj.get("description"):
                            existing_proj["description"] = proj["description"]
                        break

                if not dup:
                    canonical["projects"].append(proj)
                    provenance_log.append({
                        "field": "projects[]",
                        "source": src_type,
                        "method": "nested_extraction",
                        "confidence": conf
                    })

        # Generate Candidate ID from name and email if still None
        if not canonical["candidate_id"]:
            primary_email = canonical["emails"][0] if canonical["emails"] else None
            if primary_email:
                canonical["candidate_id"] = f"cand_{primary_email.split('@')[0]}"
            elif canonical["full_name"]:
                canonical["candidate_id"] = f"cand_{canonical['full_name'].lower().replace(' ', '_')}"
            else:
                canonical["candidate_id"] = "cand_unknown"

            provenance_log.insert(0, {
                "field": "candidate_id",
                "source": "system",
                "method": "deterministic_fallback_hash",
                "confidence": 1.0
            })

        # Add comments from Recruiter Notes to source_metadata or provenance if needed
        comments = []
        for r in records:
            if r.get("comments"):
                comments.append(r["comments"])
        if comments:
            canonical["comments"] = "\n".join(comments)

        canonical["provenance"] = provenance_log
        return canonical
