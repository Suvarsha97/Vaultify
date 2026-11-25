"""Ask the AI to suggest a persona, then check it against the rules.

What the AI does: picks a coherent combination (city, street, occupation, income band,
age, account type, which cards fit) and a demo mobile number, adding variety.
What it never does: see personal data (only the allowed lists and some random inspiration
are sent), decide any number (balances, limits, dates and IFSC come from the rules), or
save anything unchecked. If its answer breaks any rule, or the AI is unavailable, the
caller falls back to the rules alone. Every attempt is recorded as an AI run.
"""

import random

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.ai import prompts
from app.ai.provider import AIError, AIProvider
from app.db.enums import ErrorCategory, IncomeBand, RunStatus, RunType
from app.db.models import AiRun
from app.services.profiles.persona import (
    CITIES,
    CREDIT_FOR_BAND,
    DEBIT_FOR_BAND,
    OCCUPATIONS,
    Persona,
)
from app.services.run_recorder import RunRecorder


def persona_options(variation: int) -> dict:
    """The allowed lists plus random inspiration (so personas vary between customers)."""
    rng = random.Random(variation)
    band = rng.choices(list(IncomeBand), weights=[3, 5, 2])[0]
    return {
        "cities": sorted(CITIES),
        "occupations_by_income_band": {b.value: OCCUPATIONS[b] for b in IncomeBand},
        "debit_cards_by_income_band": {b.value: sorted(DEBIT_FOR_BAND[b]) for b in IncomeBand},
        "credit_cards_by_income_band": {b.value: sorted(CREDIT_FOR_BAND[b]) for b in IncomeBand},
        "inspiration": {"city": rng.choice(sorted(CITIES)), "income_band": band.value},
        "variation": variation,
    }


def suggest_persona(db: Session, provider: AIProvider) -> tuple[Persona | None, AiRun]:
    """(persona, run): the persona is None when the AI failed or broke a rule."""
    recorder = RunRecorder(RunType.PROFILE, provider.model_id, prompts.PROFILE_VERSION)
    options = persona_options(random.SystemRandom().randint(1, 10**9))
    persona, status, error = None, RunStatus.SUCCESS, None
    try:
        with recorder.span("persona_generation"):
            response = provider.suggest_persona(options)
            recorder.add_tokens(response.tokens_in, response.tokens_out)
        with recorder.span("persona_validation"):
            persona = Persona.model_validate_json(response.content)
    except AIError as failure:
        status, error = RunStatus.FAILED, failure.category
    except (ValidationError, ValueError):
        status, error = RunStatus.FAILED, ErrorCategory.INVALID_OUTPUT
    run = recorder.build_run(ticket_id=None, status=status, error_type=error)
    db.add(run)
    return persona, run
