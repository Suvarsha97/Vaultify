"""Shapes for the Help Centre: product categories with services and FAQs."""

from pydantic import BaseModel, ConfigDict, Field

from app.db.enums import Product


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class HelpService(_Strict):
    name: str = Field(min_length=2, max_length=80)
    description: str = Field(min_length=10, max_length=300)


class HelpFaq(_Strict):
    question: str = Field(min_length=10, max_length=160)
    answer: str = Field(min_length=10, max_length=700)
    sources: list[str] = Field(min_length=1)  # policy page IDs that support the answer


class HelpCategoryFile(_Strict):
    """One data/help_center/<id>.yaml file, as written by the team."""

    id: str = Field(pattern=r"^[a-z]+$")
    title: str
    product: Product  # the ticket product its "Raise a Ticket" button pre-selects
    order: int
    tagline: str
    intro: str
    services: list[HelpService] = Field(min_length=2)
    faqs: list[HelpFaq] = Field(min_length=3)


# ---- what the API returns ----
class SourceOut(BaseModel):
    id: str
    title: str


class FaqOut(BaseModel):
    question: str
    answer: str
    sources: list[SourceOut]


class HelpCategorySummary(BaseModel):
    id: str
    title: str
    product: Product
    tagline: str
    faq_count: int


class HelpCategoryOut(HelpCategorySummary):
    intro: str
    services: list[HelpService]
    faqs: list[FaqOut]
