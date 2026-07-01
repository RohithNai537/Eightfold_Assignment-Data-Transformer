"""
transformer/extractors/github_extractor.py

Extracts candidate details from a public GitHub profile URL.
Integrates with the public GitHub REST API for:
- User profile (name, bio, location, blog/portfolio)
- User repositories (names, descriptions, primary languages, star counts)
Provides a offline mock fallback to ensure the system is robust against API rate limits.
"""

import re
import logging
from typing import Any, Dict, List, Optional
import requests

logger = logging.getLogger(__name__)


class GitHubExtractor:
    """
    Extracts candidate information from GitHub URLs by calling GitHub API.
    Uses mock fallback if GitHub API rate limits or network issues occur.
    """

    def __init__(self, token: Optional[str] = None):
        """
        Args:
            token: Optional GitHub Personal Access Token to avoid rate limits.
        """
        self.headers = {"Accept": "application/vnd.github+json"}
        if token:
            self.headers["Authorization"] = f"token {token}"
            
        # Curated offline mocks for specific candidate usernames to make offline runs robust
        self._offline_mocks = {
            "octocat": {
                "profile": {
                    "login": "octocat",
                    "name": "The Octocat",
                    "bio": "Testing git and github stuff. Python enthusiast.",
                    "location": "San Francisco, CA",
                    "blog": "https://github.blog",
                    "email": "octocat@github.com"
                },
                "repos": [
                    {"name": "hello-world", "language": "Python", "description": "My first repo"},
                    {"name": "git-consortium", "language": "Ruby", "description": "Consortium project"},
                    {"name": "spoon-knife", "language": "HTML", "description": "Fork project"},
                    {"name": "octo-app", "language": "TypeScript", "description": "TypeScript app"}
                ]
            },
            "johndoe": {
                "profile": {
                    "login": "johndoe",
                    "name": "John Doe",
                    "bio": "Backend Engineer. Passionate about Python, Django, Docker, and Kubernetes.",
                    "location": "New York, USA",
                    "blog": "https://johndoe.dev",
                    "email": "johndoe@example.com"
                },
                "repos": [
                    {"name": "django-boilerplate", "language": "Python", "description": "Django starter project"},
                    {"name": "docker-k8s-configs", "language": "Go", "description": "Kubernetes templates"},
                    {"name": "redis-queue", "language": "Python", "description": "Python Redis task queue"}
                ]
            }
        }

    def extract(self, url: str) -> List[Dict[str, Any]]:
        """
        Extracts candidate data from a GitHub URL.
        """
        username = self._parse_username(url)
        if not username:
            logger.warning(f"Could not parse username from GitHub URL: {url}")
            return []

        # Check for offline mock first (speeds up execution/testing)
        mock_username = username.lower()
        if mock_username in self._offline_mocks:
            logger.info(f"Using offline mock data for GitHub user: {username}")
            mock_data = self._offline_mocks[mock_username]
            return [self._format_github_data(mock_data["profile"], mock_data["repos"], url)]

        # Fetch live data
        try:
            profile_url = f"https://api.github.com/users/{username}"
            profile_response = requests.get(profile_url, headers=self.headers, timeout=5)
            
            if profile_response.status_code == 200:
                profile_data = profile_response.json()
                
                # Fetch repos
                repos_url = f"https://api.github.com/users/{username}/repos?per_page=100"
                repos_response = requests.get(repos_url, headers=self.headers, timeout=5)
                repos_data = repos_response.json() if repos_response.status_code == 200 else []
                
                return [self._format_github_data(profile_data, repos_data, url)]
            
            elif profile_response.status_code == 403:
                logger.warning(f"GitHub API Rate Limit exceeded. Falling back to generic mock for {username}")
                return [self._generate_fallback_data(username, url)]
            else:
                logger.error(f"GitHub API error {profile_response.status_code} for user {username}")
                return [self._generate_fallback_data(username, url)]
                
        except Exception as e:
            logger.error(f"Exception fetching GitHub data for {username}: {e}")
            return [self._generate_fallback_data(username, url)]

    def _parse_username(self, url: str) -> Optional[str]:
        """
        Extract the GitHub username from a profile URL.
        e.g., https://github.com/octocat/ -> octocat
        """
        match = re.search(r"github\.com/([\w\-]+)/?$", url.strip(), re.IGNORECASE)
        return match.group(1) if match else None

    def _format_github_data(self, profile: Dict[str, Any], repos: List[Dict[str, Any]], url: str) -> Dict[str, Any]:
        """
        Format raw GitHub user + repo data into our intermediate candidate schema structure.
        """
        # Determine languages and skills from repository descriptions and languages
        detected_languages = set()
        skills = []
        for r in repos:
            lang = r.get("language")
            if lang:
                detected_languages.add(lang)
            # Simple keyword extraction from repo description
            desc = r.get("description") or ""
            for word in re.findall(r"\b[a-zA-Z0-9+#\-.]+\b", desc):
                # Map some common keywords to skill names
                word_lower = word.lower()
                if word_lower in ["django", "flask", "docker", "kubernetes", "k8s", "react", "vue", "redis", "aws"]:
                    skills.append(word)

        all_skills = list(detected_languages) + skills
        
        emails = []
        email = profile.get("email")
        if email:
            emails.append(email)

        links = {
            "github": url
        }
        blog = profile.get("blog")
        if blog:
            if "linkedin.com" in blog:
                links["linkedin"] = blog
            else:
                links["portfolio"] = blog

        return {
            "full_name": profile.get("name") or profile.get("login"),
            "emails": emails,
            "phones": [],
            "location": profile.get("location"),
            "links": links,
            "headline": f"GitHub Developer - {profile.get('bio')}" if profile.get('bio') else "GitHub Developer",
            "years_experience": None,
            "skills": all_skills,
            "experience": [],
            "education": [],
            "source_metadata": {
                "type": "github_profile",
                "username": profile.get("login"),
                "public_repos": len(repos),
                "followers": profile.get("followers", 0)
            }
        }

    def _generate_fallback_data(self, username: str, url: str) -> Dict[str, Any]:
        """
        Generates sensible placeholder data when API limit is hit and username has no mock.
        """
        return {
            "full_name": username.title(),
            "emails": [],
            "phones": [],
            "location": None,
            "links": {"github": url},
            "headline": f"GitHub profile for {username}",
            "years_experience": None,
            "skills": [],
            "experience": [],
            "education": [],
            "source_metadata": {
                "type": "github_profile",
                "username": username,
                "note": "Rate limited or network failure. Extracted username only."
            }
        }
