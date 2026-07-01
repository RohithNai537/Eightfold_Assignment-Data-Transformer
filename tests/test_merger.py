"""
tests/test_merger.py

Unit tests for CandidateMerger – conflict resolution, deduplication,
provenance tracking, and candidate ID generation.
"""

from transformer.merger import CandidateMerger, SOURCE_CONFIDENCES


def _csv_rec(**kwargs):
    base = {
        "full_name": None, "emails": [], "phones": [],
        "location": None, "links": {},
        "headline": None, "years_experience": None,
        "skills": [], "experience": [], "education": [],
        "source_metadata": {"type": "recruiter_csv"},
    }
    base.update(kwargs)
    return base


def _ats_rec(**kwargs):
    base = {
        "full_name": None, "emails": [], "phones": [],
        "location": None, "links": {},
        "headline": None, "years_experience": None,
        "skills": [], "experience": [], "education": [],
        "source_metadata": {"type": "ats_json"},
    }
    base.update(kwargs)
    return base


def _text_rec(**kwargs):
    base = {
        "full_name": None, "emails": [], "phones": [],
        "location": None, "links": {},
        "headline": None, "years_experience": None,
        "skills": [], "experience": [], "education": [],
        "source_metadata": {"type": "unstructured_text"},
    }
    base.update(kwargs)
    return base


# ─── Basic merge ──────────────────────────────────────────────────────────────

def test_merge_single_record():
    """Merging a single record should preserve all its fields."""
    merger = CandidateMerger()
    rec = _csv_rec(
        full_name="Alice Smith",
        emails=["alice@example.com"],
        phones=["+14155551234"],
        skills=["Python", "SQL"],
    )
    merged = merger.merge([rec])
    assert merged["full_name"] == "Alice Smith"
    assert "alice@example.com" in merged["emails"]
    assert "+14155551234" in merged["phones"]
    assert len(merged["provenance"]) > 0


def test_merge_empty_list_returns_empty():
    merger = CandidateMerger()
    assert merger.merge([]) == {}


# ─── Conflict resolution ──────────────────────────────────────────────────────

def test_ats_wins_over_csv_on_name():
    """ATS (conf 0.95) beats CSV (conf 0.90) when names differ."""
    merger = CandidateMerger()
    rec1 = _csv_rec(full_name="John Doe",   emails=["j@example.com"])
    rec2 = _ats_rec(full_name="John Doe Jr", emails=["j@example.com"])
    merged = merger.merge([rec1, rec2])
    assert merged["full_name"] == "John Doe Jr"


def test_ats_wins_over_csv_on_headline():
    merger = CandidateMerger()
    rec1 = _csv_rec(headline="Senior Dev",   emails=["j@example.com"])
    rec2 = _ats_rec(headline="Principal Eng", emails=["j@example.com"])
    merged = merger.merge([rec1, rec2])
    assert merged["headline"] == "Principal Eng"


def test_ats_wins_on_years_experience():
    merger = CandidateMerger()
    rec1 = _csv_rec(years_experience=5, emails=["j@example.com"])
    rec2 = _ats_rec(years_experience=7, emails=["j@example.com"])
    merged = merger.merge([rec1, rec2])
    assert merged["years_experience"] == 7


def test_text_loses_to_ats_on_location():
    """Lower-confidence text source loses to ATS on location."""
    merger = CandidateMerger()
    rec1 = _text_rec(
        location={"city": "Unknown City", "region": None, "country": None},
        emails=["j@example.com"],
    )
    rec2 = _ats_rec(
        location={"city": "San Francisco", "region": "CA", "country": "US"},
        emails=["j@example.com"],
    )
    merged = merger.merge([rec1, rec2])
    assert merged["location"]["city"] == "San Francisco"


# ─── List deduplication ───────────────────────────────────────────────────────

def test_emails_union_and_deduplicated():
    merger = CandidateMerger()
    rec1 = _csv_rec(emails=["a@example.com"])
    rec2 = _ats_rec(emails=["a@example.com", "b@example.com"])
    merged = merger.merge([rec1, rec2])
    assert set(merged["emails"]) == {"a@example.com", "b@example.com"}


def test_phones_deduplicated():
    merger = CandidateMerger()
    rec1 = _csv_rec(phones=["+15550192834"])
    rec2 = _ats_rec(phones=["+15550192834"])
    merged = merger.merge([rec1, rec2])
    assert merged["phones"].count("+15550192834") == 1


def test_skills_deduplicated_case_insensitive():
    merger = CandidateMerger()
    rec1 = _csv_rec(skills=["python", "Docker"])
    rec2 = _ats_rec(skills=["Python", "docker", "AWS"])
    merged = merger.merge([rec1, rec2])
    skill_names_lower = [s["name"].lower() for s in merged["skills"]]
    assert skill_names_lower.count("python") == 1
    assert skill_names_lower.count("docker") == 1
    assert "aws" in skill_names_lower


def test_experience_deduplicated_by_company_title():
    merger = CandidateMerger()
    exp = {"company": "Google", "title": "SWE", "start": "2020-01", "end": "present", "summary": ""}
    rec1 = _csv_rec(experience=[exp])
    rec2 = _ats_rec(experience=[exp])
    merged = merger.merge([rec1, rec2])
    assert len(merged["experience"]) == 1


def test_education_deduplicated_by_institution():
    merger = CandidateMerger()
    edu = {"institution": "MIT", "degree": "Bachelor's", "field": "CS", "end_year": 2017}
    rec1 = _csv_rec(education=[edu])
    rec2 = _ats_rec(education=[edu])
    merged = merger.merge([rec1, rec2])
    assert len(merged["education"]) == 1


# ─── Links merge ─────────────────────────────────────────────────────────────

def test_links_merged_from_multiple_sources():
    merger = CandidateMerger()
    rec1 = _csv_rec(links={"github": "https://github.com/johndoe"}, emails=["j@example.com"])
    rec2 = _ats_rec(links={"linkedin": "https://linkedin.com/in/johndoe"}, emails=["j@example.com"])
    merged = merger.merge([rec1, rec2])
    assert merged["links"]["github"]   == "https://github.com/johndoe"
    assert merged["links"]["linkedin"] == "https://linkedin.com/in/johndoe"


def test_link_conflict_higher_confidence_wins():
    """When both sources have LinkedIn, ATS (higher conf) should win."""
    merger = CandidateMerger()
    rec1 = _csv_rec(links={"linkedin": "https://linkedin.com/in/csv-version"}, emails=["j@example.com"])
    rec2 = _ats_rec(links={"linkedin": "https://linkedin.com/in/ats-version"}, emails=["j@example.com"])
    merged = merger.merge([rec1, rec2])
    assert merged["links"]["linkedin"] == "https://linkedin.com/in/ats-version"


# ─── Candidate ID generation ──────────────────────────────────────────────────

def test_candidate_id_from_existing_field():
    merger = CandidateMerger()
    rec = _csv_rec(candidate_id="C001", emails=["j@example.com"])
    merged = merger.merge([rec])
    assert merged["candidate_id"] == "C001"


def test_candidate_id_generated_from_email():
    merger = CandidateMerger()
    rec = _csv_rec(emails=["johndoe@example.com"])   # no candidate_id
    merged = merger.merge([rec])
    assert merged["candidate_id"] == "cand_johndoe"


def test_candidate_id_generated_from_name():
    merger = CandidateMerger()
    rec = _csv_rec(full_name="Alice Smith")  # no id, no email
    merged = merger.merge([rec])
    assert merged["candidate_id"] == "cand_alice_smith"


def test_candidate_id_fallback():
    merger = CandidateMerger()
    merged = merger.merge([{}])          # completely empty
    assert merged["candidate_id"] == "cand_unknown"


# ─── Provenance ───────────────────────────────────────────────────────────────

def test_provenance_populated(self=None):
    merger = CandidateMerger()
    rec = _csv_rec(full_name="Bob", emails=["bob@example.com"], skills=["Python"])
    merged = merger.merge([rec])
    assert len(merged["provenance"]) > 0
    for entry in merged["provenance"]:
        assert "field"      in entry
        assert "source"     in entry
        assert "method"     in entry
        assert "confidence" in entry


def test_provenance_confidence_matches_source():
    merger = CandidateMerger()
    rec = _ats_rec(full_name="Bob", emails=["bob@example.com"])
    merged = merger.merge([rec])
    ats_entries = [p for p in merged["provenance"] if p["source"] == "ats_json"]
    assert len(ats_entries) > 0
    for e in ats_entries:
        assert e["confidence"] == SOURCE_CONFIDENCES["ats_json"]


# ─── Full merge scenario (original test kept + extended) ─────────────────────

def test_full_merge_two_records():
    merger = CandidateMerger()

    rec1 = _csv_rec(
        full_name="John Doe",
        emails=["johndoe@example.com"],
        phones=["+15550192834"],
        location={"city": "San Francisco", "region": "CA", "country": "US"},
        links={"github": "https://github.com/johndoe"},
        headline="Senior Dev",
        years_experience=5,
        skills=["Python", "Docker"],
    )

    rec2 = _ats_rec(
        full_name="John Doe Jr",
        emails=["johndoe@example.com", "johndoe.secondary@example.com"],
        phones=[],
        location={"city": "Oakland", "region": "CA", "country": "US"},
        links={"linkedin": "https://linkedin.com/in/johndoe"},
        headline="Tech Lead",
        years_experience=6,
        skills=["Python", "Kubernetes"],
    )

    merged = merger.merge([rec1, rec2])

    # ATS wins on single-value fields
    assert merged["full_name"]       == "John Doe Jr"
    assert merged["headline"]        == "Tech Lead"
    assert merged["location"]["city"] == "Oakland"

    # Lists are union-deduplicated
    assert set(merged["emails"]) == {"johndoe@example.com", "johndoe.secondary@example.com"}
    assert merged["phones"] == ["+15550192834"]

    # Links merged from both sources
    assert merged["links"]["github"]   == "https://github.com/johndoe"
    assert merged["links"]["linkedin"] == "https://linkedin.com/in/johndoe"

    # Skills combined
    skill_names = [s["name"] for s in merged["skills"]]
    assert set(skill_names) == {"Python", "Docker", "Kubernetes"}

    # Provenance populated
    assert len(merged["provenance"]) > 0

    # Candidate ID from email
    assert merged["candidate_id"] == "cand_johndoe"
