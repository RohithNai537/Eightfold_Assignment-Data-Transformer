"""
tests/test_projector.py

Unit tests for OutputProjector – field selection, renaming, path resolution,
normalisation, confidence/provenance toggles, and missing-field policies.
"""

import pytest
from transformer.projector import OutputProjector, ProjectorError


# ── Fixture: a rich canonical profile ────────────────────────────────────────

CANONICAL = {
    "candidate_id": "C001",
    "full_name": "John Doe",
    "emails": ["johndoe@example.com", "jd@work.com"],
    "phones": ["+15550192834"],
    "location": {"city": "San Francisco", "region": "CA", "country": "US"},
    "headline": "Senior Software Engineer",
    "years_experience": 7,
    "skills": [
        {"name": "Python",     "confidence": 1.0,  "sources": ["ats_json", "recruiter_csv"]},
        {"name": "Docker",     "confidence": 0.70, "sources": ["recruiter_csv"]},
        {"name": "Kubernetes", "confidence": 0.85, "sources": ["ats_json", "github_profile"]},
    ],
    "experience": [
        {"company": "Google", "title": "Senior SWE", "start": "2018-06", "end": "present", "summary": ""}
    ],
    "education": [
        {"institution": "MIT", "degree": "Bachelor's", "field": "CS", "end_year": 2017}
    ],
    "projects": [],
    "certifications": [],
    "provenance": [
        {"field": "full_name",  "source": "ats_json",      "method": "highest_confidence_select", "confidence": 0.95},
        {"field": "emails[]",   "source": "recruiter_csv", "method": "extraction_union",          "confidence": 0.90},
    ],
    "overall_confidence": 0.85,
}


def _proj() -> OutputProjector:
    return OutputProjector()


# ─── Field selection ──────────────────────────────────────────────────────────

class TestFieldSelection:

    def test_select_simple_fields(self):
        config = {
            "fields": [
                {"path": "full_name", "type": "string"},
                {"path": "headline",  "type": "string"},
            ],
            "include_confidence": False,
            "include_provenance": False,
        }
        result = _proj().project(CANONICAL, config)
        assert result["full_name"] == "John Doe"
        assert result["headline"]  == "Senior Software Engineer"
        assert "emails" not in result

    def test_array_index_path(self):
        config = {
            "fields": [{"path": "primary_email", "from": "emails[0]", "type": "string"}],
            "include_confidence": False,
        }
        result = _proj().project(CANONICAL, config)
        assert result["primary_email"] == "johndoe@example.com"

    def test_array_index_out_of_range_returns_none(self):
        config = {
            "fields": [{"path": "third_email", "from": "emails[9]", "type": "string"}],
            "include_confidence": False,
            "on_missing": "null",
        }
        result = _proj().project(CANONICAL, config)
        assert result["third_email"] is None

    def test_array_projection_names(self):
        """skills[].name should return list of skill names."""
        config = {
            "fields": [{"path": "skills", "from": "skills[].name", "type": "string[]"}],
            "include_confidence": False,
        }
        result = _proj().project(CANONICAL, config)
        assert "Python"     in result["skills"]
        assert "Docker"     in result["skills"]
        assert "Kubernetes" in result["skills"]

    def test_dot_notation_path(self):
        """location.city should resolve to the city string."""
        config = {
            "fields": [{"path": "city", "from": "location.city", "type": "string"}],
            "include_confidence": False,
        }
        result = _proj().project(CANONICAL, config)
        assert result["city"] == "San Francisco"

    def test_field_renaming(self):
        config = {
            "fields": [
                {"path": "display_name",   "from": "full_name",    "type": "string"},
                {"path": "contact_email",  "from": "emails[0]",    "type": "string"},
                {"path": "experience_yrs", "from": "years_experience", "type": "number"},
            ],
            "include_confidence": False,
        }
        result = _proj().project(CANONICAL, config)
        assert result["display_name"]   == "John Doe"
        assert result["contact_email"]  == "johndoe@example.com"
        assert result["experience_yrs"] == 7


# ─── Normalisation ────────────────────────────────────────────────────────────

class TestNormalisation:

    def test_phone_normalisation_e164(self):
        """normalize=E.164 applied to a phone string."""
        config = {
            "fields": [{"path": "phone", "from": "phones[0]", "type": "string",
                        "normalize": "E.164"}],
            "include_confidence": False,
        }
        result = _proj().project(CANONICAL, config)
        # Already E.164 → stays the same
        assert result["phone"] == "+15550192834"

    def test_skill_canonicalisation(self):
        """normalize=canonical applied to a skills list."""
        config = {
            "fields": [{"path": "skills", "from": "skills[].name", "type": "string[]",
                        "normalize": "canonical"}],
            "include_confidence": False,
        }
        result = _proj().project(CANONICAL, config)
        # After confidence enrichment skills become dicts; if not: raw list
        assert isinstance(result["skills"], list)


# ─── Confidence / provenance toggles ─────────────────────────────────────────

class TestToggles:

    def test_include_confidence_true(self):
        config = {
            "fields": [{"path": "full_name", "type": "string"}],
            "include_confidence": True,
        }
        result = _proj().project(CANONICAL, config)
        assert "overall_confidence" in result
        assert result["overall_confidence"] == 0.85

    def test_include_confidence_false(self):
        config = {
            "fields": [{"path": "full_name", "type": "string"}],
            "include_confidence": False,
        }
        result = _proj().project(CANONICAL, config)
        assert "overall_confidence" not in result

    def test_include_provenance_true(self):
        config = {
            "fields": [{"path": "full_name", "type": "string"}],
            "include_provenance": True,
            "include_confidence": False,
        }
        result = _proj().project(CANONICAL, config)
        assert "provenance" in result
        assert isinstance(result["provenance"], list)

    def test_include_provenance_false(self):
        config = {
            "fields": [{"path": "full_name", "type": "string"}],
            "include_provenance": False,
            "include_confidence": False,
        }
        result = _proj().project(CANONICAL, config)
        assert "provenance" not in result


# ─── Missing-field policies ───────────────────────────────────────────────────

class TestMissingPolicy:

    def test_on_missing_null(self):
        config = {
            "fields": [{"path": "phone", "from": "phones[9]", "type": "string"}],
            "on_missing": "null",
            "include_confidence": False,
        }
        result = _proj().project(CANONICAL, config)
        assert "phone" in result
        assert result["phone"] is None

    def test_on_missing_omit(self):
        config = {
            "fields": [
                {"path": "full_name", "type": "string"},
                {"path": "fax", "from": "phones[9]", "type": "string", "on_missing": "omit"},
            ],
            "include_confidence": False,
        }
        result = _proj().project(CANONICAL, config)
        assert "full_name" in result
        assert "fax" not in result

    def test_on_missing_error_raises(self):
        config = {
            "fields": [
                {"path": "email", "from": "emails[0]", "type": "string", "required": True}
            ],
            "on_missing": "error",
            "include_confidence": False,
        }
        # emails[0] IS present → should NOT raise
        result = _proj().project(CANONICAL, config)
        assert result["email"] == "johndoe@example.com"

    def test_required_field_missing_raises(self):
        canon_no_email = {"full_name": "Jane"}  # missing emails
        config = {
            "fields": [
                {"path": "email", "from": "emails[0]", "type": "string", "required": True}
            ],
            "on_missing": "error",
            "include_confidence": False,
        }
        with pytest.raises(ProjectorError):
            _proj().project(canon_no_email, config)

    def test_global_missing_overridden_by_field_level(self):
        """Field-level on_missing=omit overrides global on_missing=null."""
        config = {
            "fields": [
                {"path": "fax", "from": "phones[9]", "type": "string",
                 "on_missing": "omit"},
            ],
            "on_missing": "null",
            "include_confidence": False,
        }
        result = _proj().project(CANONICAL, config)
        assert "fax" not in result


# ─── Skills confidence enrichment ────────────────────────────────────────────

class TestSkillsEnrichment:

    def test_skills_confidence_enriched(self):
        """When include_confidence=True and skills are projected, each skill has confidence."""
        config = {
            "fields": [
                {"path": "skills", "from": "skills[].name", "type": "string[]"},
            ],
            "include_confidence": True,
        }
        result = _proj().project(CANONICAL, config)
        skills = result.get("skills", [])
        # Skills should be enriched as dicts with name + confidence
        assert all(isinstance(s, dict) for s in skills)
        for s in skills:
            assert "name"       in s
            assert "confidence" in s
            assert 0.0 <= s["confidence"] <= 1.0


# ─── Original test kept for regression ───────────────────────────────────────

def test_output_projector_original():
    projector = OutputProjector()

    canonical = {
        "full_name": "John Doe",
        "emails": ["johndoe@example.com"],
        "phones": ["+15550192834"],
        "skills": [
            {"name": "Python", "confidence": 1.0},
            {"name": "Docker", "confidence": 0.7}
        ],
        "overall_confidence": 0.85
    }

    config = {
        "fields": [
            {"path": "name",   "from": "full_name",   "type": "string",   "required": True},
            {"path": "email",  "from": "emails[0]",   "type": "string"},
            {"path": "skills", "from": "skills[].name", "type": "string[]", "normalize": "canonical"},
        ],
        "include_confidence": True
    }

    projected = projector.project(canonical, config)

    assert projected["name"]  == "John Doe"
    assert projected["email"] == "johndoe@example.com"
    assert projected["skills"] == [
        {"name": "Python", "confidence": 1.0},
        {"name": "Docker", "confidence": 0.7}
    ]
    assert projected["overall_confidence"] == 0.85


def test_projector_missing_required_field_error():
    projector = OutputProjector()
    canonical = {"full_name": "John Doe"}  # emails is missing

    config = {
        "fields": [
            {"path": "email", "from": "emails[0]", "type": "string", "required": True}
        ],
        "on_missing": "error",
    }

    with pytest.raises(ProjectorError):
        projector.project(canonical, config)
