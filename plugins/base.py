"""
plugins/base.py

Defines the core data structures and abstract base class for the UJAP plugin architecture.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, AsyncIterator


class ApplyType(str, Enum):
    """Supported application pathways for job listings."""
    IN_PLATFORM = "in_platform"       # Applied directly through the portal (e.g., LinkedIn Easy Apply)
    EMAIL = "email"                   # Applied by sending an email to a recruiter (e.g., Technopark/Infopark)
    HYBRID = "hybrid"                 # Requires platform action and email (portal-specific orchestration)
    EXTERNAL_LINK = "external_link"   # Leads to external portal (Greenhouse, Lever, company site); redirect only
    UNSUPPORTED = "unsupported"       # Portal or job type cannot be automated in this version


@dataclass
class Job:
    """Dataclass representing a standardized job listing across all portals."""
    external_id: str                   # Unique identifier provided by the source portal
    portal: str                        # Name of the source portal (e.g., 'technopark')
    url: str                           # Canonical URL directly pointing to the job listing
    title: str                         # Title of the job posting
    company: str                       # Name of the hiring organization
    location: str | None = None        # Job location (remote, city, etc.)
    description: str | None = None     # Full plain text / HTML job description
    skills: list[str] = field(default_factory=list)  # Extracted key skills / keywords
    experience: str | None = None      # Required experience description or years
    posted_at: str | None = None       # Job posting date or relative timestamp
    apply_type: ApplyType = ApplyType.UNSUPPORTED
    hr_email: str | None = None        # Extracted recruiter contact email
    apply_url: str | None = None       # External direct apply link (if applicable)

    def to_dict(self) -> dict[str, Any]:
        """
        Serializes the Job instance into a standard JSON-compatible dictionary.
        Enums are resolved to their string values.
        """
        return {
            "external_id": self.external_id,
            "portal": self.portal,
            "url": self.url,
            "title": self.title,
            "company": self.company,
            "location": self.location,
            "description": self.description,
            "skills": self.skills,
            "experience": self.experience,
            "posted_at": self.posted_at,
            "apply_type": self.apply_type.value,
            "hr_email": self.hr_email,
            "apply_url": self.apply_url,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Job":
        """
        De-serializes a dictionary into a Job instance.
        """
        apply_type_val = data.get("apply_type", "unsupported")
        try:
            apply_type = ApplyType(apply_type_val)
        except ValueError:
            apply_type = ApplyType.UNSUPPORTED

        return cls(
            external_id=data["external_id"],
            portal=data["portal"],
            url=data["url"],
            title=data["title"],
            company=data["company"],
            location=data.get("location"),
            description=data.get("description"),
            skills=list(data.get("skills") or []),
            experience=data.get("experience"),
            posted_at=data.get("posted_at"),
            apply_type=apply_type,
            hr_email=data.get("hr_email"),
            apply_url=data.get("apply_url"),
        )


class PluginError(Exception):
    """Base exception class for all plugin-related errors."""
    pass


class LoginError(PluginError):
    """Raised when authentication fails."""
    pass


class SearchError(PluginError):
    """Raised when search operation fails."""
    pass


class ApplyError(PluginError):
    """Raised when applying for a job fails."""
    pass


class JobSourcePlugin(ABC):
    """
    Abstract Base Class representing a portal-specific automation plugin.
    Every job source plugin (LinkedIn, Technopark, etc.) must subclass this.
    """
    name: str
    DEFAULT_BASE_URL: str = ""

    def __init__(self, base_url: str | None = None, **kwargs: Any) -> None:
        """
        Initializes the plugin.
        
        Args:
            base_url: Optional base URL override. Essential for testing against a local mock server.
            **kwargs: Flexible keyword arguments for downstream configurations or browser state.
        """
        self.base_url = base_url if base_url is not None else self.DEFAULT_BASE_URL

    @abstractmethod
    async def login(self) -> None:
        """
        Executes login actions for portals that require authentication before crawling.
        """
        pass

    @abstractmethod
    def search(self, query: dict) -> AsyncIterator[Job]:
        """
        Executes a job search query and returns an AsyncIterator of Job details.
        Consumption: async for job in plugin.search(query): ...
        """
        pass

    @abstractmethod
    async def fetch_details(self, job: Job) -> Job:
        """
        Navigates to the details page of a job and populates extensive fields.
        """
        pass

    @abstractmethod
    async def apply_in_platform(self, job: Job, profile: dict) -> str:
        """
        Executes portal-native application flows.
        """
        pass
