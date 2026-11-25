"""The persona: the "story" of a simulated customer, from which all numbers are derived.

A persona only picks from fixed lists (city, occupation, income band, card products), so
it can always be checked. Phase 2 lets the AI suggest one; this module also provides the
rule-based persona used when there is no AI (or when the AI's answer is not valid).
The customer's registered name and email are never part of a persona.
"""

import random
import re
from datetime import date

from pydantic import BaseModel, Field, field_validator, model_validator

from app.db.enums import AccountType, IncomeBand
from app.services.profiles.catalog import BY_CODE, CREDIT_CODES, DEBIT_CODES

# Cities with their state, pincode prefix, branch name and 6-character branch code.
CITIES = {
    "Mumbai": ("Maharashtra", "400", "Andheri East", "MUM101"),
    "Pune": ("Maharashtra", "411", "Kothrud", "PUN114"),
    "Bengaluru": ("Karnataka", "560", "Indiranagar", "BLR208"),
    "Hyderabad": ("Telangana", "500", "Banjara Hills", "HYD305"),
    "Chennai": ("Tamil Nadu", "600", "T. Nagar", "CHN410"),
    "Delhi": ("Delhi", "110", "Connaught Place", "DEL001"),
    "Gurugram": ("Haryana", "122", "Cyber City", "GGN502"),
    "Kolkata": ("West Bengal", "700", "Park Street", "KOL616"),
    "Ahmedabad": ("Gujarat", "380", "Navrangpura", "AMD720"),
    "Jaipur": ("Rajasthan", "302", "C-Scheme", "JAI812"),
    "Kochi": ("Kerala", "682", "MG Road", "COK903"),
    "Lucknow": ("Uttar Pradesh", "226", "Hazratganj", "LKO924"),
}
STREETS = [
    "Rose Garden Road",
    "Lake View Avenue",
    "Station Road",
    "Park Street",
    "MG Road",
    "Gandhi Nagar",
    "Sunrise Apartments",
    "Green Valley Society",
    "Temple Road",
    "Hill View Layout",
    "Riverside Colony",
    "Market Road",
]
OCCUPATIONS = {
    IncomeBand.LOW: ["Student", "Retail associate", "Delivery partner", "Junior clerk"],
    IncomeBand.MEDIUM: [
        "Software engineer",
        "Teacher",
        "Nurse",
        "Accountant",
        "Sales executive",
        "Small business owner",
    ],
    IncomeBand.HIGH: [
        "Senior software architect",
        "Doctor",
        "Chartered accountant",
        "Business owner",
        "Product manager",
    ],
}
# Which cards each income band may hold (the rules; the AI must stay inside these).
DEBIT_FOR_BAND = {
    IncomeBand.LOW: {"DEBIT_CLASSIC"},
    IncomeBand.MEDIUM: {"DEBIT_CLASSIC", "DEBIT_GOLD"},
    IncomeBand.HIGH: {"DEBIT_GOLD", "DEBIT_PLATINUM"},
}
CREDIT_FOR_BAND = {
    IncomeBand.LOW: {"CREDIT_CLASSIC"},
    IncomeBand.MEDIUM: {"CREDIT_CLASSIC", "CREDIT_GOLD"},
    IncomeBand.HIGH: {"CREDIT_GOLD", "CREDIT_PLATINUM", "CREDIT_PREMIUM"},
}
PHONE = re.compile(r"^[6-9]\d{9}$")  # Indian mobile format (demo numbers only)


class Persona(BaseModel):
    """Everything the generator needs; every field is checked against the fixed lists."""

    city: str
    street: str = Field(min_length=3, max_length=80)
    house_number: int = Field(ge=1, le=999)
    occupation: str
    income_band: IncomeBand
    age: int = Field(ge=21, le=70)
    account_type: AccountType
    debit_card: str
    credit_cards: list[str] = Field(default_factory=list, max_length=2)
    phone: str

    @field_validator("city")
    @classmethod
    def known_city(cls, value: str) -> str:
        if value not in CITIES:
            raise ValueError("city is not in the list")
        return value

    @field_validator("street")
    @classmethod
    def plain_street_name(cls, value: str) -> str:
        value = " ".join(value.split())
        if not re.fullmatch(r"[A-Za-z][A-Za-z .'-]{2,79}", value):
            raise ValueError("street must be a plain street name")
        return value

    @field_validator("phone")
    @classmethod
    def mobile_format(cls, value: str) -> str:
        digits = re.sub(r"\D", "", value)[-10:]
        if not PHONE.match(digits):
            raise ValueError("phone must be a 10-digit Indian mobile number")
        if len(set(digits)) < 4 or digits[1:] in "0123456789876543210":
            raise ValueError("phone looks like a pattern, not a demo number")
        return digits

    @model_validator(mode="after")
    def follows_the_rules(self) -> "Persona":
        if self.occupation not in OCCUPATIONS[self.income_band]:
            raise ValueError("occupation does not match the income band")
        if self.debit_card not in DEBIT_FOR_BAND[self.income_band]:
            raise ValueError("debit card not allowed for this income band")
        if len(set(self.credit_cards)) != len(self.credit_cards):
            raise ValueError("the same credit card twice")
        if any(c not in CREDIT_FOR_BAND[self.income_band] for c in self.credit_cards):
            raise ValueError("credit card not allowed for this income band")
        if self.age < 25 and self.income_band == IncomeBand.HIGH:
            raise ValueError("too young for the high income band")
        return self


def rule_persona(seed: int) -> Persona:
    """A valid persona from the rules alone, repeatable for the same seed (customer ID)."""
    rng = random.Random(f"vaultify-persona-{seed}")
    band = rng.choices(list(IncomeBand), weights=[3, 5, 2])[0]
    occupation = rng.choice(OCCUPATIONS[band])
    min_age = 25 if band == IncomeBand.HIGH else 21
    credit_options = sorted(CREDIT_FOR_BAND[band])
    credit_count = {IncomeBand.LOW: rng.choice([0, 1]), IncomeBand.MEDIUM: 1}.get(
        band, rng.choice([1, 2])
    )
    business = "business" in occupation.lower()
    return Persona(
        city=rng.choice(sorted(CITIES)),
        street=rng.choice(STREETS),
        house_number=rng.randint(1, 999),
        occupation=occupation,
        income_band=band,
        age=rng.randint(min_age, 65),
        account_type=AccountType.CURRENT if business else AccountType.SAVINGS,
        debit_card=rng.choice(sorted(DEBIT_FOR_BAND[band])),
        credit_cards=rng.sample(credit_options, k=min(credit_count, len(credit_options))),
        phone=_demo_phone(rng),
    )


def _demo_phone(rng: random.Random) -> str:
    """A random 10-digit demo mobile number that passes the persona's own checks."""
    while True:
        phone = str(rng.choice([6, 7, 8, 9])) + "".join(str(rng.randint(0, 9)) for _ in range(9))
        if len(set(phone)) >= 4 and phone[1:] not in "0123456789876543210":
            return phone


def date_of_birth(age: int, rng: random.Random, today: date) -> date:
    year = today.year - age
    return date(year, rng.randint(1, 12), rng.randint(1, 28))


assert set(DEBIT_CODES) >= set().union(*DEBIT_FOR_BAND.values())
assert set(CREDIT_CODES) >= set().union(*CREDIT_FOR_BAND.values())
assert all(code in BY_CODE for code in DEBIT_CODES + CREDIT_CODES)
