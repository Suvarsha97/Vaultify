"""Try the AI persona a few times WITHOUT saving anything: shows what gpt-4o suggests and
whether each suggestion passes the rules.

Run from the backend folder (AI_PROVIDER=azure in .env):
    python -m app.services.profiles.check_ai_persona
"""

import random

from pydantic import ValidationError

from app.ai.factory import get_provider
from app.ai.provider import AIError
from app.core.config import get_settings
from app.services.profiles.ai_persona import persona_options
from app.services.profiles.persona import Persona

TRIES = 3


def main() -> None:
    if get_settings().ai_provider != "azure":
        raise SystemExit("Set AI_PROVIDER=azure in .env to try the real AI.")
    provider = get_provider()
    valid = 0
    for attempt in range(1, TRIES + 1):
        try:
            response = provider.suggest_persona(persona_options(random.randint(1, 10**9)))
            persona = Persona.model_validate_json(response.content)
        except AIError as error:
            print(f"  [{attempt}] AI unavailable: {error.category.value}")
            continue
        except (ValidationError, ValueError) as error:
            print(f"  [{attempt}] REFUSED by the rules: {str(error).splitlines()[0]}")
            continue
        valid += 1
        cards = ", ".join([persona.debit_card, *persona.credit_cards])
        print(
            f"  [{attempt}] OK  {persona.occupation}, {persona.age}, {persona.city} "
            f"({persona.income_band.value}) · {persona.account_type.value} · {cards} "
            f"· +91 {persona.phone}"
        )
    print(f"{valid} of {TRIES} suggestions passed the rules. Nothing was saved.")


if __name__ == "__main__":
    main()
