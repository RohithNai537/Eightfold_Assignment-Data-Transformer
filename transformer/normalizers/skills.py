"""
transformer/normalizers/skills.py

Canonicalize skill names using a curated synonym map.
Unknown skills are kept as-is (lowercased, stripped).
"""

import re
import logging
from typing import Optional, List

logger = logging.getLogger(__name__)

# Canonical skill name → list of known synonyms / aliases (all lowercase)
_SKILL_SYNONYMS: dict[str, list[str]] = {
    "Python": ["python", "python3", "py", "python 3", "python2", "python 2"],
    "JavaScript": ["javascript", "js", "java script", "ecmascript", "es6", "es2015"],
    "TypeScript": ["typescript", "ts"],
    "Java": ["java", "java8", "java 8", "java11", "java 11", "java17"],
    "C++": ["c++", "cpp", "c plus plus"],
    "C#": ["c#", "csharp", "c sharp", ".net c#"],
    "Go": ["go", "golang"],
    "Rust": ["rust", "rust-lang"],
    "Ruby": ["ruby", "ruby on rails", "ror", "rails"],
    "PHP": ["php", "php7", "php8"],
    "Swift": ["swift", "swift 5"],
    "Kotlin": ["kotlin"],
    "Scala": ["scala"],
    "R": ["r language", "r programming", "rlang"],
    "SQL": ["sql", "structured query language", "t-sql", "pl/sql", "plsql"],
    "PostgreSQL": ["postgresql", "postgres", "psql"],
    "MySQL": ["mysql", "my sql"],
    "MongoDB": ["mongodb", "mongo"],
    "Redis": ["redis"],
    "Elasticsearch": ["elasticsearch", "elastic search", "es"],
    "React": ["react", "reactjs", "react.js", "react js"],
    "Angular": ["angular", "angularjs", "angular.js", "angular 2+"],
    "Vue.js": ["vue", "vuejs", "vue.js"],
    "Node.js": ["node", "nodejs", "node.js"],
    "Django": ["django"],
    "Flask": ["flask"],
    "FastAPI": ["fastapi", "fast api"],
    "Spring Boot": ["spring boot", "spring", "springboot"],
    "Docker": ["docker", "dockerfile", "docker container"],
    "Kubernetes": ["kubernetes", "k8s", "kube"],
    "AWS": ["aws", "amazon web services", "amazon aws"],
    "GCP": ["gcp", "google cloud", "google cloud platform"],
    "Azure": ["azure", "microsoft azure"],
    "Terraform": ["terraform", "tf"],
    "Git": ["git", "github", "gitlab", "gitflow"],
    "Linux": ["linux", "unix", "ubuntu", "debian", "centos"],
    "Machine Learning": [
        "machine learning", "ml", "supervised learning", "unsupervised learning",
    ],
    "Deep Learning": ["deep learning", "dl", "neural networks", "neural network"],
    "TensorFlow": ["tensorflow", "tf", "tensor flow"],
    "PyTorch": ["pytorch", "torch"],
    "NLP": ["nlp", "natural language processing", "text mining"],
    "Computer Vision": ["computer vision", "cv", "image recognition"],
    "Data Science": ["data science", "data scientist"],
    "Data Engineering": ["data engineering", "data engineer"],
    "REST API": ["rest api", "rest", "restful", "restful api", "api design"],
    "GraphQL": ["graphql", "graph ql"],
    "Microservices": ["microservices", "micro services", "microservice architecture"],
    "CI/CD": ["ci/cd", "cicd", "continuous integration", "continuous deployment"],
    "Agile": ["agile", "scrum", "kanban"],
    "HTML": ["html", "html5"],
    "CSS": ["css", "css3", "scss", "sass"],
    "Excel": ["excel", "microsoft excel", "ms excel"],
    "Tableau": ["tableau"],
    "Power BI": ["power bi", "powerbi"],
    "Hadoop": ["hadoop", "hdfs", "mapreduce"],
    "Spark": ["apache spark", "spark", "pyspark"],
    "Kafka": ["kafka", "apache kafka"],
    "Airflow": ["airflow", "apache airflow"],
}

# Build reverse lookup: alias → canonical
_ALIAS_TO_CANONICAL: dict[str, str] = {}
for canonical, aliases in _SKILL_SYNONYMS.items():
    for alias in aliases:
        _ALIAS_TO_CANONICAL[alias.lower().strip()] = canonical
    # Also map the canonical itself
    _ALIAS_TO_CANONICAL[canonical.lower().strip()] = canonical


def normalize_skill(raw: str) -> str:
    """
    Return the canonical skill name for a raw skill string.
    If unknown, return a cleaned version of the raw input (title-cased).
    """
    if not raw or not isinstance(raw, str):
        return raw
    cleaned = raw.strip()
    key = cleaned.lower().strip()
    canonical = _ALIAS_TO_CANONICAL.get(key)
    if canonical:
        return canonical
    # Unknown skill: clean and title-case
    return re.sub(r"\s+", " ", cleaned).strip().title()


def canonicalize_skills(raw_skills: List[str]) -> List[str]:
    """
    Normalize a list of skill strings and deduplicate by canonical form.
    """
    seen = set()
    result = []
    for s in raw_skills:
        canonical = normalize_skill(s)
        if canonical and canonical.lower() not in seen:
            seen.add(canonical.lower())
            result.append(canonical)
    return result
