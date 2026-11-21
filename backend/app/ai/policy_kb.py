"""Load and check the policy knowledge base (data/policy_kb/*.md).

Each page has YAML front matter (id, title, intents, ...) and Markdown sections.
Day 2 builds the FAISS index from the chunks this module produces.
"""

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import yaml

from app.core.config import ROOT_DIR
from app.services.triage import INTENT_RULES

POLICY_KB_DIR = ROOT_DIR / "data" / "policy_kb"
REQUIRED_FIELDS = ("id", "title", "intents", "version", "effective_date")
REQUIRED_SECTIONS = ("Summary", "Policy", "Customer steps", "Agent actions")
PAGE_ID_PATTERN = re.compile(r"KB-POL-[A-Z]+-\d{2}")

_FRONT_MATTER = re.compile(r"\A---\s*\n(.*?)\n---\s*\n(.*)\Z", re.DOTALL)
_SECTION = re.compile(r"^## (.+)$", re.MULTILINE)


class PolicyKBError(ValueError):
    """A policy page is missing, malformed or inconsistent."""


@dataclass(frozen=True)
class PolicyPage:
    id: str
    title: str
    intents: tuple[str, ...]
    version: str
    effective_date: str
    sections: dict[str, str]  # section heading -> text
    path: Path

    @property
    def policy_facts(self) -> list[str]:
        """The bullet points under '## Policy', one fact each."""
        lines = self.sections.get("Policy", "").splitlines()
        return [line[2:].strip() for line in lines if line.startswith("- ")]


@dataclass(frozen=True)
class PolicyChunk:
    """One searchable piece of a page, e.g. its Policy section."""

    chunk_id: str  # e.g. KB-POL-ATM-01#policy
    page_id: str
    title: str
    section: str
    text: str


def parse_page(path: Path) -> PolicyPage:
    raw = path.read_text(encoding="utf-8")
    match = _FRONT_MATTER.match(raw)
    if not match:
        raise PolicyKBError(f"{path.name}: missing '---' front matter at the top")

    meta = yaml.safe_load(match.group(1)) or {}
    missing = [name for name in REQUIRED_FIELDS if name not in meta]
    if missing:
        raise PolicyKBError(f"{path.name}: missing front matter fields {missing}")
    if meta["id"] != path.stem:
        raise PolicyKBError(f"{path.name}: id '{meta['id']}' must match the file name")

    body = match.group(2)
    parts = _SECTION.split(body)  # [before, heading1, text1, heading2, text2, ...]
    sections = {
        heading.strip(): text.strip()
        for heading, text in zip(parts[1::2], parts[2::2], strict=True)
    }
    missing_sections = [name for name in REQUIRED_SECTIONS if name not in sections]
    if missing_sections:
        raise PolicyKBError(f"{path.name}: missing sections {missing_sections}")

    unknown = [i for i in meta["intents"] if i not in INTENT_RULES]
    if unknown:
        raise PolicyKBError(f"{path.name}: unknown intents {unknown} (see triage.py)")

    return PolicyPage(
        id=meta["id"],
        title=meta["title"],
        intents=tuple(meta["intents"]),
        version=str(meta["version"]),
        effective_date=str(meta["effective_date"]),
        sections=sections,
        path=path,
    )


@lru_cache
def load_policy_pages(directory: Path = POLICY_KB_DIR) -> tuple[PolicyPage, ...]:
    """Read every KB-POL-*.md page, check it, and return them sorted by ID."""
    paths = sorted(directory.glob("KB-POL-*.md"))
    if not paths:
        raise PolicyKBError(f"No policy pages found in {directory}")
    pages = tuple(parse_page(path) for path in paths)

    known_ids = {page.id for page in pages}
    for page in pages:
        for section_text in page.sections.values():
            for ref in PAGE_ID_PATTERN.findall(section_text):
                if ref not in known_ids:
                    raise PolicyKBError(f"{page.id} refers to {ref}, which does not exist")
    return pages


def pages_for_intent(intent: str) -> list[PolicyPage]:
    return [page for page in load_policy_pages() if intent in page.intents]


def build_chunks() -> list[PolicyChunk]:
    """Split pages into searchable chunks (one per section) for the FAISS index."""
    chunks = []
    for page in load_policy_pages():
        for section, text in page.sections.items():
            chunks.append(
                PolicyChunk(
                    chunk_id=f"{page.id}#{section.lower().replace(' ', '-')}",
                    page_id=page.id,
                    title=page.title,
                    section=section,
                    text=f"{page.title} - {section}\n{text}",
                )
            )
    return chunks
