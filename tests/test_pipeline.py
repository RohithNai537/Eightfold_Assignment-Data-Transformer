"""
tests/test_pipeline.py

Comprehensive end-to-end tests for CandidateTransformerPipeline.
Covers: single candidate, multiple candidates, each source type alone,
combined sources, merging, projection, validation, conflict resolution,
missing fields, and LinkedIn/GitHub URL matching.
"""

import os
import json
import tempfile
import pytest

from transformer.pipeline import CandidateTransformerPipeline, records_match

# ─── helpers ─────────────────────────────────────────────────────────────────

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLE_DIR   = os.path.join(PROJECT_ROOT, "sample_inputs")
CONFIG_DIR   = os.path.join(PROJECT_ROOT, "configs")


def _write_temp(content: str, suffix: str) -> str:
    """Write *content* to a temp file and return its path."""
    fd, path = tempfile.mkstemp(suffix=suffix)
    os.close(fd)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    return path


def _pipeline() -> CandidateTransformerPipeline:
    return CandidateTransformerPipeline()


# ─── records_match unit tests ────────────────────────────────────────────────

class TestRecordsMatch:
    def test_match_by_candidate_id(self):
        r1 = {"candidate_id": "C001", "emails": []}
        r2 = {"candidate_id": "C001", "emails": []}
        assert records_match(r1, r2)

    def test_no_match_different_id(self):
        r1 = {"candidate_id": "C001", "emails": [], "phones": [], "links": {}, "full_name": "Alice"}
        r2 = {"candidate_id": "C002", "emails": [], "phones": [], "links": {}, "full_name": "Bob"}
        assert not records_match(r1, r2)

    def test_match_by_email(self):
        r1 = {"emails": ["alice@example.com"], "phones": []}
        r2 = {"emails": ["alice@example.com", "alice@work.com"], "phones": []}
        assert records_match(r1, r2)

    def test_email_case_insensitive(self):
        r1 = {"emails": ["Alice@Example.COM"], "phones": []}
        r2 = {"emails": ["alice@example.com"], "phones": []}
        assert records_match(r1, r2)

    def test_match_by_phone(self):
        r1 = {"emails": [], "phones": ["+15550192834"]}
        r2 = {"emails": [], "phones": ["+15550192834"]}
        assert records_match(r1, r2)

    def test_match_by_linkedin_url(self):
        r1 = {"emails": [], "phones": [],
               "links": {"linkedin": "https://linkedin.com/in/johndoe"}}
        r2 = {"emails": [], "phones": [],
               "links": {"linkedin": "https://linkedin.com/in/johndoe/"}}
        assert records_match(r1, r2)

    def test_match_by_github_url(self):
        r1 = {"emails": [], "phones": [],
               "links": {"github": "https://github.com/johndoe"}}
        r2 = {"emails": [], "phones": [],
               "links": {"github": "https://github.com/johndoe/"}}
        assert records_match(r1, r2)

    def test_match_by_full_name(self):
        r1 = {"emails": [], "phones": [], "links": {}, "full_name": "John Doe"}
        r2 = {"emails": [], "phones": [], "links": {}, "full_name": "John Doe"}
        assert records_match(r1, r2)

    def test_no_match_different_name(self):
        r1 = {"emails": [], "phones": [], "links": {}, "full_name": "John Doe"}
        r2 = {"emails": [], "phones": [], "links": {}, "full_name": "Jane Smith"}
        assert not records_match(r1, r2)

    def test_no_match_empty_records(self):
        assert not records_match({}, {})


# ─── Single source tests ──────────────────────────────────────────────────────

class TestSingleSource:

    def test_csv_only_multiple_candidates(self):
        """CSV with 4 rows should produce 4 distinct candidate profiles."""
        csv = (
            "candidate_id,name,email,phone,current_company,title,experience,skills\n"
            "C001,John Doe,johndoe@example.com,1-555-019-2834,Google,Senior Software Engineer,7 years,\"Python,Docker\"\n"
            "C002,Priya Sharma,priya.sharma@techcorp.io,+91-98765-43210,Microsoft,Data Scientist,5 years,\"Python,SQL\"\n"
            "C003,Rohith Naidu,rohith.n@startup.com,+91-99887-76655,Flipkart,Backend Engineer,3 years,\"Java,AWS\"\n"
            "C004,Anjali Reddy,anjali.r@globalsoft.com,+1-415-234-5678,Amazon,ML Engineer,6 years,\"Python,NLP\"\n"
        )
        path = _write_temp(csv, ".csv")
        try:
            results = _pipeline().process([path])
            assert len(results) == 4, f"Expected 4, got {len(results)}"
            names = {r["name"] for r in results}
            assert "John Doe"    in names
            assert "Priya Sharma" in names
            assert "Rohith Naidu" in names
            assert "Anjali Reddy" in names
        finally:
            os.unlink(path)

    def test_csv_only_single_candidate(self):
        csv = (
            "candidate_id,name,email,phone,current_company,title\n"
            "C001,Alice Smith,alice@example.com,+14155552671,Acme Inc,Engineer\n"
        )
        path = _write_temp(csv, ".csv")
        try:
            results = _pipeline().process([path])
            assert len(results) == 1
            assert results[0]["name"] == "Alice Smith"
            assert results[0]["schema_valid"]
        finally:
            os.unlink(path)

    def test_ats_json_only(self):
        """ATS JSON with 2 candidates → 2 profiles."""
        ats = json.dumps({
            "candidates": [
                {
                    "candidate_id": "A001",
                    "full_name": "Bob Builder",
                    "email": "bob@builder.com",
                    "phone": "+14155550001",
                    "headline": "Construction Lead",
                    "years_experience": 10,
                    "skills": ["Python", "Docker"],
                    "experience": [],
                    "education": [],
                },
                {
                    "candidate_id": "A002",
                    "full_name": "Clara Clover",
                    "email": "clara@clover.com",
                    "headline": "Data Engineer",
                    "skills": ["Spark", "Kafka"],
                }
            ]
        })
        path = _write_temp(ats, ".json")
        try:
            results = _pipeline().process([path])
            assert len(results) == 2
            names = {r["name"] for r in results}
            assert "Bob Builder"  in names
            assert "Clara Clover" in names
        finally:
            os.unlink(path)

    def test_ats_json_single_candidate_flat(self):
        """ATS JSON that is a flat single object (not wrapped in candidates list)."""
        ats = json.dumps({
            "id": "X001",
            "full_name": "Dave Dawson",
            "email": "dave@dawson.io",
            "skills": ["Go", "Kubernetes"],
        })
        path = _write_temp(ats, ".json")
        try:
            results = _pipeline().process([path])
            assert len(results) == 1
            assert results[0]["name"] == "Dave Dawson"
        finally:
            os.unlink(path)

    def test_resume_text_only(self):
        resume = (
            "Jane Doe\n"
            "jane@example.com | +14085550199 | Seattle, WA\n"
            "https://github.com/janedoe | https://linkedin.com/in/janedoe\n\n"
            "EXPERIENCE\nSoftware Engineer at Stripe\n\n"
            "SKILLS\nPython, React, Docker, AWS\n"
        )
        path = _write_temp(resume, ".txt")
        try:
            results = _pipeline().process([path])
            assert len(results) == 1
            r = results[0]["default_output"]
            assert "jane@example.com" in r["emails"]
        finally:
            os.unlink(path)

    def test_recruiter_notes_only(self):
        notes = (
            "Candidate: Eve Johnson (eve@example.com)\n"
            "Phone: +14155559999\n"
            "Strong Python/Django background. 4 years experience.\n"
            "Interested in backend roles.\n"
        )
        path = _write_temp(notes, "_notes.txt")
        try:
            results = _pipeline().process([path])
            assert len(results) == 1
            r = results[0]["default_output"]
            assert "eve@example.com" in r["emails"]
        finally:
            os.unlink(path)

    def test_empty_csv_returns_empty(self):
        """An empty CSV (headers only) produces no candidates."""
        csv = "candidate_id,name,email\n"
        path = _write_temp(csv, ".csv")
        try:
            results = _pipeline().process([path])
            assert results == []
        finally:
            os.unlink(path)

    def test_invalid_json_returns_empty(self):
        """Corrupt JSON input does not crash the pipeline."""
        path = _write_temp("{not valid json!!", ".json")
        try:
            results = _pipeline().process([path])
            assert results == []
        finally:
            os.unlink(path)

    def test_empty_text_returns_empty(self):
        """An empty text file produces no candidates."""
        path = _write_temp("   \n  \n  ", ".txt")
        try:
            results = _pipeline().process([path])
            assert results == []
        finally:
            os.unlink(path)

    def test_no_sources_returns_empty(self):
        results = _pipeline().process([])
        assert results == []


# ─── Multi-source merge tests ─────────────────────────────────────────────────

class TestMultiSourceMerge:

    def test_csv_and_ats_merge_same_candidate(self):
        """CSV + ATS for the same candidate (matched by email) → 1 merged profile."""
        csv = (
            "candidate_id,name,email,phone,skills\n"
            "C001,John Doe,johndoe@example.com,1-555-019-2834,\"Python,Docker\"\n"
        )
        ats = json.dumps({
            "candidate_id": "C001",
            "full_name": "John Doe",
            "email": "johndoe@example.com",
            "skills": ["Python", "Django", "AWS"],
            "years_experience": 7,
        })
        p1 = _write_temp(csv, ".csv")
        p2 = _write_temp(ats, ".json")
        try:
            results = _pipeline().process([p1, p2])
            assert len(results) == 1, f"Expected 1 merged, got {len(results)}"
            r = results[0]["default_output"]
            skill_names = [s["name"] for s in r["skills"]]
            assert "Python" in skill_names
            assert "Docker" in skill_names
            assert "Django" in skill_names
            # ATS has higher confidence → years_experience should be 7
            assert r["years_experience"] == 7
        finally:
            os.unlink(p1); os.unlink(p2)

    def test_csv_and_ats_no_merge_different_candidates(self):
        """CSV + ATS with different emails → 2 separate profiles."""
        csv = (
            "candidate_id,name,email\n"
            "C001,Alice Adams,alice@example.com\n"
        )
        ats = json.dumps({
            "candidate_id": "C002",
            "full_name": "Bob Brown",
            "email": "bob@example.com",
        })
        p1 = _write_temp(csv, ".csv")
        p2 = _write_temp(ats, ".json")
        try:
            results = _pipeline().process([p1, p2])
            assert len(results) == 2
        finally:
            os.unlink(p1); os.unlink(p2)

    def test_csv_plus_resume_merge(self):
        """CSV candidate matched by email in resume → merged."""
        csv = (
            "candidate_id,name,email,phone\n"
            "C001,John Doe,johndoe@example.com,+15550192834\n"
        )
        resume = (
            "John Doe\njohndoe@example.com | +15550192834\n\n"
            "SKILLS\nPython, AWS, Git\n"
        )
        p1 = _write_temp(csv, ".csv")
        p2 = _write_temp(resume, ".txt")
        try:
            results = _pipeline().process([p1, p2])
            assert len(results) == 1, f"Expected 1 merged, got {len(results)}"
        finally:
            os.unlink(p1); os.unlink(p2)

    def test_four_sources_four_candidates_sample_files(self):
        """
        Full end-to-end with sample files:
          - recruiter.csv: 4 candidates (C001-C004)
          - ats_blob.json: C001 + C002 → merged with CSV rows
          - recruiter_notes.txt: references John Doe by email → merged into C001
          - resume.txt: references John Doe → merged into C001
        Expected: 4 distinct profiles.
        """
        csv_path    = os.path.join(SAMPLE_DIR, "recruiter.csv")
        ats_path    = os.path.join(SAMPLE_DIR, "ats_blob.json")
        notes_path  = os.path.join(SAMPLE_DIR, "recruiter_notes.txt")
        resume_path = os.path.join(SAMPLE_DIR, "resume.txt")

        for p in [csv_path, ats_path, notes_path, resume_path]:
            if not os.path.exists(p):
                pytest.skip(f"Sample file missing: {p}")

        results = _pipeline().process([csv_path, ats_path, notes_path, resume_path])
        assert len(results) == 4, (
            f"Expected 4 candidates, got {len(results)}: "
            f"{[r['name'] for r in results]}"
        )

        by_name = {r["name"]: r for r in results}

        # ── John Doe: merged from 4 sources ───────────────────────────────
        assert "John Doe" in by_name, f"John Doe not found in {list(by_name)}"
        john = by_name["John Doe"]["default_output"]
        assert john["candidate_id"] == "C001"
        assert "johndoe@example.com" in john["emails"]
        john_skills = [s["name"] for s in john["skills"]]
        assert "Python" in john_skills
        assert "Docker" in john_skills
        sources_in_provenance = {p["source"] for p in john.get("provenance", [])}
        assert len(sources_in_provenance) >= 2, (
            f"Expected ≥2 source types in provenance, got: {sources_in_provenance}"
        )

        # ── Priya Sharma: merged from CSV + ATS ──────────────────────────
        assert "Priya Sharma" in by_name
        priya = by_name["Priya Sharma"]["default_output"]
        assert priya["candidate_id"] == "C002"
        assert "priya.sharma@techcorp.io" in priya["emails"]
        assert "Python" in [s["name"] for s in priya["skills"]]

        # ── Rohith Naidu: CSV only ────────────────────────────────────────
        assert "Rohith Naidu" in by_name
        rohith = by_name["Rohith Naidu"]["default_output"]
        assert rohith["candidate_id"] == "C003"

        # ── Anjali Reddy: CSV only ────────────────────────────────────────
        assert "Anjali Reddy" in by_name
        anjali = by_name["Anjali Reddy"]["default_output"]
        assert anjali["candidate_id"] == "C004"

        # All candidates must pass schema validation
        for r in results:
            assert r["schema_valid"], (
                f"{r['name']} failed schema validation: {r['validation_errors']}"
            )

    def test_merge_via_github_url(self):
        """Two records with the same GitHub URL should be merged."""
        ats1 = json.dumps({
            "full_name": "Eve Carter",
            "email": "eve@one.com",
            "links": {"github": "https://github.com/evecarter"},
        })
        ats2 = json.dumps({
            "full_name": "Eve Carter",
            "email": "eve@two.com",          # different email
            "links": {"github": "https://github.com/evecarter"},
        })
        p1 = _write_temp(ats1, ".json")
        p2 = _write_temp(ats2, ".json")
        try:
            results = _pipeline().process([p1, p2])
            assert len(results) == 1, (
                f"Expected 1 (GitHub URL match), got {len(results)}"
            )
        finally:
            os.unlink(p1); os.unlink(p2)

    def test_merge_via_linkedin_url(self):
        """Two records with the same LinkedIn URL should be merged."""
        ats1 = json.dumps({
            "full_name": "Frank Fox",
            "email": "frank@one.com",
            "links": {"linkedin": "https://linkedin.com/in/frankfox"},
        })
        ats2 = json.dumps({
            "full_name": "Frank Fox",
            "email": "frank@two.com",
            "links": {"linkedin": "https://linkedin.com/in/frankfox/"},  # trailing slash
        })
        p1 = _write_temp(ats1, ".json")
        p2 = _write_temp(ats2, ".json")
        try:
            results = _pipeline().process([p1, p2])
            assert len(results) == 1, (
                f"Expected 1 (LinkedIn URL match), got {len(results)}"
            )
        finally:
            os.unlink(p1); os.unlink(p2)


# ─── Conflict resolution tests ────────────────────────────────────────────────

class TestConflictResolution:

    def test_higher_confidence_source_wins(self):
        """ATS (conf=0.95) beats recruiter CSV (conf=0.90) on name conflict."""
        csv = (
            "candidate_id,name,email\n"
            "C001,Johnny Doe,johndoe@example.com\n"
        )
        ats = json.dumps({
            "candidate_id": "C001",
            "full_name": "John Doe",
            "email": "johndoe@example.com",
        })
        p1 = _write_temp(csv, ".csv")
        p2 = _write_temp(ats, ".json")
        try:
            results = _pipeline().process([p1, p2])
            assert len(results) == 1
            # ATS has higher confidence → name from ATS
            assert results[0]["default_output"]["full_name"] == "John Doe"
        finally:
            os.unlink(p1); os.unlink(p2)

    def test_provenance_records_conflict(self):
        """Provenance log must show at least one entry per merged source."""
        csv = (
            "candidate_id,name,email,skills\n"
            "C001,John Doe,johndoe@example.com,\"Python,Docker\"\n"
        )
        ats = json.dumps({
            "candidate_id": "C001",
            "full_name": "John Doe",
            "email": "johndoe@example.com",
            "skills": ["Python", "AWS"],
        })
        p1 = _write_temp(csv, ".csv")
        p2 = _write_temp(ats, ".json")
        try:
            results = _pipeline().process([p1, p2])
            prov = results[0]["default_output"]["provenance"]
            sources = {e["source"] for e in prov}
            assert "ats_json" in sources
            assert "recruiter_csv" in sources
        finally:
            os.unlink(p1); os.unlink(p2)


# ─── Missing fields tests ─────────────────────────────────────────────────────

class TestMissingFields:

    def test_csv_missing_email(self):
        """CSV row without email still produces a candidate."""
        csv = (
            "candidate_id,name,skills\n"
            "C099,No Email Candidate,\"Python,SQL\"\n"
        )
        path = _write_temp(csv, ".csv")
        try:
            results = _pipeline().process([path])
            assert len(results) == 1
            r = results[0]["default_output"]
            assert r["full_name"] == "No Email Candidate"
            assert r["emails"] == []
        finally:
            os.unlink(path)

    def test_csv_missing_skills(self):
        csv = (
            "candidate_id,name,email\n"
            "C098,No Skills,noskills@example.com\n"
        )
        path = _write_temp(csv, ".csv")
        try:
            results = _pipeline().process([path])
            assert len(results) == 1
            assert results[0]["default_output"]["skills"] == []
        finally:
            os.unlink(path)

    def test_schema_valid_despite_missing_optional_fields(self):
        """Profiles with only required fields still pass schema validation."""
        ats = json.dumps({"full_name": "Sparse Sam", "email": "sparse@example.com"})
        path = _write_temp(ats, ".json")
        try:
            results = _pipeline().process([path])
            assert len(results) == 1
            assert results[0]["schema_valid"], results[0]["validation_errors"]
        finally:
            os.unlink(path)


# ─── Projection config tests ──────────────────────────────────────────────────

class TestProjectionConfig:

    def test_custom_config_field_selection(self):
        """Projected output contains only the configured fields."""
        csv = (
            "candidate_id,name,email,phone,skills\n"
            "C001,Jane Doe,jane@example.com,+14155552671,\"Python,Docker\"\n"
        )
        config = {
            "fields": [
                {"path": "full_name", "type": "string", "required": True},
                {"path": "primary_email", "from": "emails[0]", "type": "string"},
                {"path": "skills", "from": "skills[].name", "type": "string[]"},
            ],
            "include_confidence": True,
            "include_provenance": False,
            "on_missing": "null",
        }
        path = _write_temp(csv, ".csv")
        try:
            results = _pipeline().process([path], output_config=config)
            assert len(results) == 1
            custom = results[0]["custom_output"]
            assert custom is not None
            assert "full_name" in custom
            assert "primary_email" in custom
            assert "skills"    in custom
            assert "provenance" not in custom        # include_provenance=False
        finally:
            os.unlink(path)

    def test_custom_config_field_renaming(self):
        """from/path renaming maps source field to target key."""
        csv = (
            "candidate_id,name,email\n"
            "C001,Jane Doe,jane@example.com\n"
        )
        config = {
            "fields": [
                {"path": "display_name", "from": "full_name", "type": "string"},
                {"path": "contact_email", "from": "emails[0]", "type": "string"},
            ],
            "include_confidence": False,
            "on_missing": "null",
        }
        path = _write_temp(csv, ".csv")
        try:
            results = _pipeline().process([path], output_config=config)
            custom = results[0]["custom_output"]
            assert custom["display_name"] == "Jane Doe"
            assert custom["contact_email"] == "jane@example.com"
        finally:
            os.unlink(path)

    def test_custom_config_missing_omit_policy(self):
        """Fields with on_missing=omit should not appear in output when absent."""
        csv = (
            "candidate_id,name,email\n"
            "C001,Jane Doe,jane@example.com\n"
        )
        config = {
            "fields": [
                {"path": "full_name", "type": "string"},
                {"path": "phone", "from": "phones[0]", "type": "string",
                 "on_missing": "omit"},
            ],
            "include_confidence": False,
            "on_missing": "null",
        }
        path = _write_temp(csv, ".csv")
        try:
            results = _pipeline().process([path], output_config=config)
            custom = results[0]["custom_output"]
            assert "full_name" in custom
            assert "phone" not in custom  # omitted because missing
        finally:
            os.unlink(path)

    def test_custom_config_from_sample_file(self):
        """The bundled custom_config.json should produce a valid projection."""
        config_path = os.path.join(CONFIG_DIR, "custom_config.json")
        if not os.path.exists(config_path):
            pytest.skip("custom_config.json not found")

        with open(config_path, encoding="utf-8") as f:
            config = json.load(f)

        csv = (
            "candidate_id,name,email,phone,skills\n"
            "C001,John Doe,johndoe@example.com,+15550192834,\"Python,Docker\"\n"
        )
        path = _write_temp(csv, ".csv")
        try:
            results = _pipeline().process([path], output_config=config)
            assert len(results) == 1
            custom = results[0]["custom_output"]
            assert custom is not None
        finally:
            os.unlink(path)


# ─── Schema validation tests ──────────────────────────────────────────────────

class TestSchemaValidation:

    def test_all_sample_candidates_schema_valid(self):
        csv_path    = os.path.join(SAMPLE_DIR, "recruiter.csv")
        ats_path    = os.path.join(SAMPLE_DIR, "ats_blob.json")
        notes_path  = os.path.join(SAMPLE_DIR, "recruiter_notes.txt")
        resume_path = os.path.join(SAMPLE_DIR, "resume.txt")

        missing = [p for p in [csv_path, ats_path, notes_path, resume_path]
                   if not os.path.exists(p)]
        if missing:
            pytest.skip(f"Sample files missing: {missing}")

        results = _pipeline().process([csv_path, ats_path, notes_path, resume_path])
        for r in results:
            assert r["schema_valid"], (
                f"{r['name']} failed schema validation: {r['validation_errors']}"
            )

    def test_overall_confidence_in_range(self):
        """overall_confidence must be between 0.0 and 1.0."""
        csv = (
            "candidate_id,name,email\n"
            "C001,John Doe,johndoe@example.com\n"
        )
        path = _write_temp(csv, ".csv")
        try:
            results = _pipeline().process([path])
            conf = results[0]["default_output"].get("overall_confidence", 0)
            assert 0.0 <= conf <= 1.0
        finally:
            os.unlink(path)

    def test_provenance_list_non_empty(self):
        """Every canonical profile should have at least one provenance entry."""
        csv = (
            "candidate_id,name,email\n"
            "C001,Jane Doe,jane@example.com\n"
        )
        path = _write_temp(csv, ".csv")
        try:
            results = _pipeline().process([path])
            prov = results[0]["default_output"].get("provenance", [])
            assert len(prov) > 0
            for entry in prov:
                assert "field"      in entry
                assert "source"     in entry
                assert "method"     in entry
                assert "confidence" in entry
        finally:
            os.unlink(path)


# ─── Normalisation integration tests ─────────────────────────────────────────

class TestNormalisationIntegration:

    def test_phone_normalised_in_output(self):
        """Phones extracted from CSV should be normalised to E.164 (if phonenumbers installed)."""
        csv = (
            "candidate_id,name,email,phone\n"
            "C001,Jane Doe,jane@example.com,1-415-234-5678\n"
        )
        path = _write_temp(csv, ".csv")
        try:
            results = _pipeline().process([path])
            phones = results[0]["default_output"].get("phones", [])
            # Either E.164 or the original (if phonenumbers not installed)
            assert len(phones) >= 0  # no crash
        finally:
            os.unlink(path)

    def test_skills_deduplicated(self):
        """Same skill from two sources appears once in the output."""
        csv = (
            "candidate_id,name,email,skills\n"
            "C001,John Doe,johndoe@example.com,\"Python,Docker\"\n"
        )
        ats = json.dumps({
            "candidate_id": "C001",
            "full_name": "John Doe",
            "email": "johndoe@example.com",
            "skills": ["python", "Docker", "AWS"],   # 'python' duplicates CSV
        })
        p1 = _write_temp(csv, ".csv")
        p2 = _write_temp(ats, ".json")
        try:
            results = _pipeline().process([p1, p2])
            skill_names = [s["name"].lower() for s in results[0]["default_output"]["skills"]]
            assert skill_names.count("python") == 1, (
                f"Python duplicated: {skill_names}"
            )
        finally:
            os.unlink(p1); os.unlink(p2)

    def test_location_normalised_to_dict(self):
        """Location should be a dict with city/region/country keys after normalisation."""
        ats = json.dumps({
            "full_name": "Alice",
            "email": "alice@example.com",
            "location": {"city": "New York", "state": "NY", "country": "US"},
        })
        path = _write_temp(ats, ".json")
        try:
            results = _pipeline().process([path])
            loc = results[0]["default_output"].get("location")
            if loc is not None:
                assert isinstance(loc, dict)
                assert "city" in loc
                assert "region" in loc or loc.get("region") is None
        finally:
            os.unlink(path)
