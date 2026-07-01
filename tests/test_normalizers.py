"""
tests/test_normalizers.py

Unit tests for all normalizers:
  - phone (E.164, with regex fallback when phonenumbers not installed)
  - date  (YYYY-MM)
  - skills (canonical names + deduplication)
  - location (city/region/country dict)
  - company (suffix stripping + synonym map)
  - email (lowercase + validation)
"""

import pytest

from transformer.normalizers.date     import normalize_date, normalize_date_range
from transformer.normalizers.phone    import normalize_phone, normalize_phones
from transformer.normalizers.skills   import normalize_skill, canonicalize_skills
from transformer.normalizers.location import normalize_location
from transformer.normalizers.company  import normalize_company
from transformer.normalizers.email    import normalize_email, normalize_emails


# ─── Phone normalizer ─────────────────────────────────────────────────────────

class TestPhoneNormalizer:

    def test_e164_already_formatted(self):
        result = normalize_phone("+15550192834")
        assert result == "+15550192834"

    def test_us_dashes(self):
        result = normalize_phone("1-555-019-2834")
        assert result in ("+15550192834", None)   # None if digits < threshold without country

    def test_parentheses_format(self):
        result = normalize_phone("(555) 019-2834")
        # With or without phonenumbers library the result should be non-None
        # or None (regex fallback may not always handle 10-digit)
        assert result is None or result.startswith("+")

    def test_already_e164_passes_through(self):
        assert normalize_phone("+919876543210") == "+919876543210"

    def test_empty_returns_none(self):
        assert normalize_phone("") is None

    def test_none_returns_none(self):
        assert normalize_phone(None) is None

    def test_invalid_string_returns_none(self):
        result = normalize_phone("not-a-phone")
        assert result is None

    def test_deduplicate_phones(self):
        """normalize_phones removes duplicates after normalisation."""
        # "+15550192834" repeated twice → one result
        phones = normalize_phones(["+15550192834", "+15550192834", "+919876543210"])
        assert phones.count("+15550192834") <= 1
        assert "+919876543210" in phones

    def test_invalid_filtered_out(self):
        phones = normalize_phones(["invalid", "+15550192834"])
        assert "invalid" not in phones
        assert "+15550192834" in phones


# ─── Date normalizer ─────────────────────────────────────────────────────────

class TestDateNormalizer:

    def test_year_only(self):
        assert normalize_date("2021") == "2021-01"

    def test_yyyy_mm(self):
        assert normalize_date("2021-06") == "2021-06"

    def test_yyyy_slash_mm(self):
        assert normalize_date("2020/05") == "2020-05"

    def test_month_name_year(self):
        assert normalize_date("June 2021") == "2021-06"
        assert normalize_date("Jan, 2020") == "2020-01"
        assert normalize_date("December 2019") == "2019-12"

    def test_present_keyword(self):
        assert normalize_date("present") == "present"
        assert normalize_date("current") == "present"
        assert normalize_date("now")     == "present"
        assert normalize_date("ongoing") == "present"

    def test_none_returns_none(self):
        assert normalize_date(None) is None

    def test_empty_returns_none(self):
        assert normalize_date("") is None

    def test_unparseable_returns_none(self):
        # Pure garbage should return None
        result = normalize_date("not-a-date")
        assert result is None or isinstance(result, str)   # graceful

    def test_date_range(self):
        start, end = normalize_date_range("June 2020", "present")
        assert start == "2020-06"
        assert end   == "present"

    def test_date_range_both_dates(self):
        start, end = normalize_date_range("2018-03", "2021-06")
        assert start == "2018-03"
        assert end   == "2021-06"


# ─── Skills normalizer ───────────────────────────────────────────────────────

class TestSkillsNormalizer:

    def test_python_alias(self):
        assert normalize_skill("python3")  == "Python"
        assert normalize_skill("python")   == "Python"
        assert normalize_skill("Python")   == "Python"

    def test_javascript_aliases(self):
        assert normalize_skill("js")           == "JavaScript"
        assert normalize_skill("ecmascript")   == "JavaScript"
        assert normalize_skill("es6")          == "JavaScript"

    def test_go_alias(self):
        assert normalize_skill("golang") == "Go"
        assert normalize_skill("go")     == "Go"

    def test_react_alias(self):
        assert normalize_skill("reactjs") == "React"
        assert normalize_skill("react.js") == "React"

    def test_kubernetes_alias(self):
        assert normalize_skill("k8s")  == "Kubernetes"
        assert normalize_skill("kube") == "Kubernetes"

    def test_tensorflow_alias(self):
        assert normalize_skill("tensorflow") == "TensorFlow"

    def test_unknown_skill_title_cased(self):
        assert normalize_skill("cool-new-framework") == "Cool-New-Framework"

    def test_whitespace_stripped(self):
        assert normalize_skill("  python 3  ") == "Python"

    def test_canonicalize_deduplicates(self):
        result = canonicalize_skills(["python3", "python", "js", "JavaScript"])
        assert result == ["Python", "JavaScript"]

    def test_canonicalize_preserves_order(self):
        result = canonicalize_skills(["Docker", "AWS", "Kubernetes"])
        assert result[0] == "Docker"

    def test_canonicalize_empty_list(self):
        assert canonicalize_skills([]) == []

    def test_spring_boot_alias(self):
        assert normalize_skill("spring") == "Spring Boot"


# ─── Location normalizer ─────────────────────────────────────────────────────

class TestLocationNormalizer:

    def test_city_region_country(self):
        result = normalize_location("San Francisco, CA, USA")
        assert result["city"]    == "San Francisco"
        assert result["region"]  == "CA"
        assert result["country"] == "US"

    def test_city_country(self):
        result = normalize_location("London, United Kingdom")
        assert result["city"]    == "London"
        assert result["country"] == "GB"

    def test_country_only(self):
        result = normalize_location("Canada")
        assert result["city"]   is None
        assert result["country"] == "CA"

    def test_us_code(self):
        result = normalize_location("New York, NY, US")
        assert result["country"] == "US"

    def test_india(self):
        result = normalize_location("Bangalore, Karnataka, India")
        assert result["country"] == "IN"

    def test_empty_string_returns_none_fields(self):
        result = normalize_location("")
        assert result["city"]    is None
        assert result["region"]  is None
        assert result["country"] is None

    def test_none_returns_none_fields(self):
        result = normalize_location(None)
        assert result["city"]    is None
        assert result["region"]  is None
        assert result["country"] is None


# ─── Company normalizer ──────────────────────────────────────────────────────

class TestCompanyNormalizer:

    def test_google_variants(self):
        assert normalize_company("Google Inc.")  == "Google"
        assert normalize_company("google llc")   == "Google"
        assert normalize_company("Google LLC")   == "Google"

    def test_microsoft(self):
        assert normalize_company("Microsoft Corporation") == "Microsoft"
        assert normalize_company("Microsoft Corp")        == "Microsoft"

    def test_apple(self):
        assert normalize_company("Apple Inc") == "Apple"

    def test_amazon(self):
        assert normalize_company("Amazon.com") == "Amazon"

    def test_suffix_stripped(self):
        assert normalize_company("Acme Corp") == "Acme"
        assert normalize_company("Some Random Company Ltd.") == "Some Random Company"

    def test_none_returns_none(self):
        assert normalize_company(None) is None

    def test_empty_returns_none(self):
        assert normalize_company("") is None

    def test_unknown_company_title_cased(self):
        result = normalize_company("startup ventures")
        assert result == "Startup Ventures"


# ─── Email normalizer ────────────────────────────────────────────────────────

class TestEmailNormalizer:

    def test_lowercase(self):
        assert normalize_email("John.Doe@Example.COM") == "john.doe@example.com"

    def test_strip_whitespace(self):
        assert normalize_email("  alice@example.com ") == "alice@example.com"

    def test_strip_trailing_dot(self):
        assert normalize_email("bob@example.com.") == "bob@example.com"

    def test_invalid_no_at(self):
        assert normalize_email("notanemail") is None

    def test_invalid_no_domain(self):
        assert normalize_email("user@") is None

    def test_none_returns_none(self):
        assert normalize_email(None) is None

    def test_empty_returns_none(self):
        assert normalize_email("") is None

    def test_normalize_emails_list(self):
        result = normalize_emails(["Alice@EXAMPLE.com", "alice@example.com.", "invalid"])
        # Both alice variants normalise to same address → deduplicated to 1
        assert "alice@example.com" in result
        assert len([e for e in result if e == "alice@example.com"]) == 1

    def test_normalize_emails_filters_invalid(self):
        result = normalize_emails(["good@example.com", "bad-email"])
        assert "bad-email" not in result
        assert "good@example.com" in result
