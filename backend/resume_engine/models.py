"""Data models: the master Profile (R1) and the LLM's TailoredResume output."""
from __future__ import annotations

from pydantic import BaseModel, Field


class Link(BaseModel):
    label: str
    url: str


class Header(BaseModel):
    name: str
    email: str = ""
    phone: str = ""
    location: str = ""
    links: list[Link] = Field(default_factory=list)


class Experience(BaseModel):
    id: str
    company: str
    title: str
    start: str
    end: str = "Present"
    location: str = ""
    bullets: list[str] = Field(default_factory=list)
    tech: list[str] = Field(default_factory=list)


class Project(BaseModel):
    id: str
    name: str
    tagline: str = ""
    tech: list[str] = Field(default_factory=list)
    bullets: list[str] = Field(default_factory=list)
    links: list[Link] = Field(default_factory=list)
    priority: int = 0


class Education(BaseModel):
    school: str
    degree: str
    start: str = ""
    end: str = ""
    location: str = ""
    details: str = ""


class Profile(BaseModel):
    header: Header
    summary_seeds: list[str] = Field(default_factory=list)
    experience: list[Experience] = Field(default_factory=list)
    projects: list[Project] = Field(default_factory=list)
    skills: dict[str, list[str]] = Field(default_factory=dict)  # category -> whitelist
    education: list[Education] = Field(default_factory=list)
    achievements: list[str] = Field(default_factory=list)

    def all_skills(self) -> set[str]:
        out = {s for items in self.skills.values() for s in items}
        for e in self.experience:
            out.update(e.tech)
        for p in self.projects:
            out.update(p.tech)
        return out


# ---- LLM output (strict JSON; the LLM never writes LaTeX) ----

class TailoredExperience(BaseModel):
    id: str  # must reference Profile.experience[].id
    bullets: list[str]


class TailoredProject(BaseModel):
    id: str  # must reference Profile.projects[].id
    bullets: list[str]


class TailoredResume(BaseModel):
    summary: str = ""
    skills: dict[str, list[str]] = Field(default_factory=dict)
    experience: list[TailoredExperience] = Field(default_factory=list)
    projects: list[TailoredProject] = Field(default_factory=list)
    achievements: list[str] = Field(default_factory=list)
    jd_keywords: list[str] = Field(default_factory=list)
