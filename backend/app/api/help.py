"""The Help Centre API: public, so visitors can browse before signing in."""

from fastapi import APIRouter, HTTPException, status

from app.schemas.help import HelpCategoryOut, HelpCategorySummary
from app.services import help_center

router = APIRouter(prefix="/help", tags=["help"])


@router.get("/categories", response_model=list[HelpCategorySummary])
def list_categories() -> list[HelpCategorySummary]:
    """Cards, Payments, Accounts, Loans, Mortgages, Investments, Security & Fraud."""
    return help_center.summaries()


@router.get("/categories/{category_id}", response_model=HelpCategoryOut)
def category(category_id: str) -> HelpCategoryOut:
    """One category: what it covers, its services, and its FAQs with their sources."""
    found = help_center.get_category(category_id)
    if found is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Help topic not found")
    return found
