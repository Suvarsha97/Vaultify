"""The Help Centre: one category per product (Cards, Payments, ...), loaded from
data/help_center/*.yaml.

Every FAQ answer lists the policy pages that support it, and loading fails if a page
does not exist, so the Help Centre can never drift away from the policy knowledge base
that Penny and the AI drafts use.
"""

from functools import lru_cache

import yaml

from app.ai.policy_kb import load_policy_pages
from app.core.config import ROOT_DIR
from app.schemas.help import (
    FaqOut,
    HelpCategoryFile,
    HelpCategoryOut,
    HelpCategorySummary,
    SourceOut,
)

HELP_DIR = ROOT_DIR / "data" / "help_center"


class HelpCenterError(ValueError):
    """A help file is malformed or cites a policy page that does not exist."""


@lru_cache
def load_categories() -> tuple[HelpCategoryOut, ...]:
    titles = {page.id: page.title for page in load_policy_pages()}
    categories = []
    for path in sorted(HELP_DIR.glob("*.yaml")):
        data = HelpCategoryFile.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
        if data.id != path.stem:
            raise HelpCenterError(f"{path.name}: id '{data.id}' must match the file name")
        faqs = []
        for faq in data.faqs:
            unknown = [source for source in faq.sources if source not in titles]
            if unknown:
                raise HelpCenterError(f"{path.name}: unknown policy pages {unknown}")
            faqs.append(
                FaqOut(
                    question=faq.question,
                    answer=faq.answer,
                    sources=[SourceOut(id=s, title=titles[s]) for s in faq.sources],
                )
            )
        categories.append(
            (
                data.order,
                HelpCategoryOut(
                    id=data.id,
                    title=data.title,
                    product=data.product,
                    tagline=data.tagline,
                    faq_count=len(faqs),
                    intro=data.intro,
                    services=data.services,
                    faqs=faqs,
                ),
            )
        )
    return tuple(category for _, category in sorted(categories, key=lambda item: item[0]))


def summaries() -> list[HelpCategorySummary]:
    return [
        HelpCategorySummary(**category.model_dump(include=set(HelpCategorySummary.model_fields)))
        for category in load_categories()
    ]


def get_category(category_id: str) -> HelpCategoryOut | None:
    return next((c for c in load_categories() if c.id == category_id), None)
