"""PII redaction with Microsoft Presidio, plus Indian banking patterns.

Raw customer text is redacted ONCE, when the ticket arrives. Only the redacted text is
shown in the UI, written to logs, or sent to the LLM.

    redact("My OTP is 482913")  ->  "My OTP is <SECRET_CODE>"
"""

import re
from collections import Counter
from dataclasses import dataclass, field
from functools import lru_cache

from presidio_analyzer import AnalyzerEngine, Pattern, PatternRecognizer
from presidio_analyzer.nlp_engine import NlpEngineProvider
from presidio_anonymizer import AnonymizerEngine
from presidio_anonymizer.entities import OperatorConfig

# Anything scoring below this is ignored. Weak patterns (like a bare 6-digit number)
# only pass when a context word such as "OTP" or "account" appears just before them.
SCORE_THRESHOLD = 0.4

# ---------------------------------------------------------------------------
# Custom recognizers for data that matters in Indian retail banking
# ---------------------------------------------------------------------------
CUSTOM_RECOGNIZERS = [
    PatternRecognizer(
        supported_entity="SECRET_CODE",  # OTP, PIN, CVV: must never be stored
        patterns=[Pattern("short_code", r"\b\d{3,8}\b", 0.05)],
        context=["otp", "pin", "cvv", "cvc", "passcode", "password", "code"],
    ),
    PatternRecognizer(
        supported_entity="ACCOUNT_NUMBER",
        patterns=[Pattern("account_digits", r"\b\d{9,18}\b", 0.3)],
        context=["account", "a/c", "acc", "acct", "savings", "current"],
    ),
    PatternRecognizer(
        supported_entity="IN_PHONE",
        patterns=[Pattern("indian_mobile", r"(?<!\d)(?:\+91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}\b", 0.6)],
    ),
    PatternRecognizer(
        supported_entity="AADHAAR_NUMBER",
        patterns=[Pattern("aadhaar", r"\b[2-9]\d{3}[\s-]?\d{4}[\s-]?\d{4}\b", 0.5)],
        context=["aadhaar", "aadhar", "uid"],
    ),
    PatternRecognizer(
        supported_entity="PERSON",  # "My name is Shruti Nair" (the small model can miss it)
        patterns=[
            Pattern(
                "name_intro",
                r"(?<=[Mm]y name is )[A-Z][a-z]+(?:\s[A-Z][a-z]+)?",
                0.85,
            )
        ],
    ),
    PatternRecognizer(
        supported_entity="PAN_NUMBER",
        patterns=[Pattern("pan", r"\b[A-Z]{5}\d{4}[A-Z]\b", 0.95)],
    ),
]

# Built-in Presidio entities we also want, plus our custom ones.
ENTITIES = [
    "CREDIT_CARD",  # checked with the Luhn algorithm, so few false alarms
    "EMAIL_ADDRESS",
    "PHONE_NUMBER",
    "PERSON",  # found by the spaCy language model
    "LOCATION",  # found by the spaCy language model
    "IBAN_CODE",
    "IP_ADDRESS",
    "SECRET_CODE",
    "ACCOUNT_NUMBER",
    "IN_PHONE",
    "AADHAAR_NUMBER",
    "PAN_NUMBER",
]

# Words the language model sometimes mistakes for a person's name.
ALLOW_LIST = ["Vaultify", "Penny", "UPI", "NEFT", "RTGS", "IMPS", "EMI", "KYC"]

# Some entity names are merged so the redacted text stays simple to read.
DISPLAY_NAME = {"IN_PHONE": "PHONE_NUMBER"}


@dataclass(frozen=True)
class RedactionResult:
    text: str  # the redacted text, safe to show, log and send to the LLM
    entity_counts: dict[str, int] = field(default_factory=dict)  # e.g. {"CREDIT_CARD": 1}

    @property
    def total(self) -> int:
        return sum(self.entity_counts.values())


@lru_cache
def _engines() -> tuple[AnalyzerEngine, AnonymizerEngine]:
    """Load spaCy and Presidio once (takes a second or two), then reuse them."""
    nlp_engine = NlpEngineProvider(
        nlp_configuration={
            "nlp_engine_name": "spacy",
            "models": [{"lang_code": "en", "model_name": "en_core_web_sm"}],
        }
    ).create_engine()
    analyzer = AnalyzerEngine(nlp_engine=nlp_engine, supported_languages=["en"])
    for recognizer in CUSTOM_RECOGNIZERS:
        analyzer.registry.add_recognizer(recognizer)
    return analyzer, AnonymizerEngine()


def _known_name_recognizer(known_names: list[str]) -> PatternRecognizer:
    """Always catch names we already know, e.g. the customer's own name from their account."""
    words = set()
    for name in known_names:
        words.add(name.strip())
        words.update(part for part in name.split() if len(part) >= 3)
    return PatternRecognizer(supported_entity="PERSON", deny_list=sorted(words))


# The English language model sometimes tags everyday Hinglish words as names or places
# ("mera card kaam nahi kar raha" -> "<PERSON> kaam <PERSON> raha"), which would hide the
# customer's meaning from the AI. A name or place made ONLY of these words is not redacted.
NOT_NAMES = frozenset(
    """
    mera meri mere mujhe mujhko main mai hum humara hamara apna apni apne aap aapka aapki tum
    naam nam name
    tera teri yeh ye woh wo ise use iska uska kya kyu kyun kaise kab kahan kitna kitne kitni
    hai hain tha thi the ho hoga hogi hua hui hue gaya gayi gaye raha rahi rahe kar karo karna
    karke kiya kiye kijiye karein krna kr nahi nahin na mat bhi aur ya par pe se ko ka ki ke
    me mein tak liye wala wali wale abhi jaldi turant please plz pls ji sir madam bhai
    paise paisa rupaye rupees rs kat kata kate bhejo bheja bheje nikle nikla nikali mila mili
    band chalu khul khula khata khaata kaam bata batao chahiye sakta sakti sakte lena dena
    card cards account atm upi otp pin cvv emi kyc loan home bank debit credit neft imps
    """.split()
)


def _is_hinglish_only(span: str) -> bool:
    words = re.findall(r"[a-z]+", re.sub(r"<[A-Z_]+>", " ", span).lower())  # skip placeholders
    return bool(words) and all(word in NOT_NAMES for word in words)


# Safety net for OTPs, PINs and CVVs in any language: a code word (English, or Hindi in
# Devanagari) followed closely by 3 to 8 digits. Catches "मेरा OTP 482913 है" and
# "mera pin 1234 hai", where the English language model's context check can miss them.
SECRET_FALLBACK = re.compile(
    r"((?:\b(?:otp|pin|cvv|cvc|passcode|password)\b|ओटीपी|पिन|पासवर्ड|कोड)[^\d<]{0,25})"
    r"(\d{3,8})(?!\d)",
    re.IGNORECASE,
)


# Names given in an introduction, in English or Hinglish: "my name is Snowie",
# "mera naam Shruti hai". The language model misses lower-case or unusual names here.
NAME_INTRO = re.compile(
    r"\b(my name is|my name's|mera naam|mera nam|meraa naam)\s+"
    r"([a-z][a-z.'-]*(?:\s+(?!(?:hai|he|h|and|aur|from|se)\b)[a-z][a-z.'-]*)?)",
    re.IGNORECASE,
)


def _redact_introduced_names(text: str, counts: Counter) -> str:
    def replace(match: re.Match) -> str:
        counts["PERSON"] += 1
        return f"{match.group(1)} <PERSON>"

    return NAME_INTRO.sub(replace, text)


def _redact_secret_codes(text: str, counts: Counter) -> str:
    def replace(match: re.Match) -> str:
        counts["SECRET_CODE"] += 1
        return f"{match.group(1)}<SECRET_CODE>"

    return SECRET_FALLBACK.sub(replace, text)


def redact(text: str, known_names: list[str] | None = None) -> RedactionResult:
    """Replace personal and secret data with placeholders like <CREDIT_CARD>.

    known_names: names that must always be hidden (e.g. the logged-in customer's name).
    """
    if not text or not text.strip():
        return RedactionResult(text=text)

    # Codes first, so the language model cannot swallow them into a wrong entity type.
    counts: Counter = Counter()
    text = _redact_secret_codes(text, counts)
    text = _redact_introduced_names(text, counts)

    analyzer, anonymizer = _engines()
    findings = analyzer.analyze(
        text=text,
        language="en",
        entities=ENTITIES,
        score_threshold=SCORE_THRESHOLD,
        allow_list=ALLOW_LIST,
        ad_hoc_recognizers=[_known_name_recognizer(known_names)] if known_names else None,
    )
    findings = [
        f
        for f in findings
        if f.entity_type not in ("PERSON", "LOCATION")
        or not _is_hinglish_only(text[f.start : f.end])
    ]
    if findings:
        operators = {
            entity: OperatorConfig(
                "replace", {"new_value": f"<{DISPLAY_NAME.get(entity, entity)}>"}
            )
            for entity in ENTITIES
        }
        anonymized = anonymizer.anonymize(text=text, analyzer_results=findings, operators=operators)
        text = anonymized.text
        counts.update(
            DISPLAY_NAME.get(item.entity_type, item.entity_type) for item in anonymized.items
        )
    return RedactionResult(text=text, entity_counts=dict(counts))


def contains_secret(text: str) -> bool:
    """True if the text holds a card number, OTP/PIN/CVV or account number (used by Penny)."""
    sensitive = {"CREDIT_CARD", "SECRET_CODE", "ACCOUNT_NUMBER", "AADHAAR_NUMBER"}
    return any(entity in sensitive for entity in redact(text).entity_counts)
