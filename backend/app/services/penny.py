"""Penny, the customer chat assistant.

Every message is first CLASSIFIED by fixed rules (no AI), then answered:

    sensitive  OTP, PIN, card or account number shared  -> fixed safety warning (no AI)
    abusive    insult aimed at Penny                    -> calm fixed reply (no AI)
    complaint  a banking problem                        -> empathy + one policy fact + ticket button
    answered   a banking question the policy pages cover -> answer from the policy pages
    fallback   banking, but nothing reliable to say      -> ticket button
    small_talk hi / thanks / "I like you"               -> warm reply, steered back to banking
    off_topic  weather, cricket, homework...             -> friendly redirect

Penny never creates tickets herself: she only suggests the Raise a Ticket button.
"""

import re
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.ai.factory import get_provider
from app.ai.fake_provider import guess_intent
from app.ai.provider import CUSTOMER_PLACEHOLDER, AIError, AIProvider, ChatTurn, PolicyPassage
from app.ai.retrieval import get_retriever
from app.db.enums import ErrorCategory, Priority, RunStatus, RunType
from app.schemas.chat import ChatKind, ChatResponse
from app.services.pii import contains_secret, redact
from app.services.run_recorder import RunRecorder
from app.services.triage import INTENT_RULES

CHAT_PROMPT_VERSION = "chat-v1"
MIN_ANSWER_SCORE = 0.6  # policy match needed before Penny answers a question herself

# Problems (rather than questions) that need a person to look at the account.
COMPLAINT_INTENTS = {
    intent
    for intent, (priority, _) in INTENT_RULES.items()
    if priority in (Priority.P1, Priority.P2)
} | {"card_not_working", "transfer_failed", "dispute_transaction"}

_WORDS = re.compile(r"[a-z']+")
SMALL_TALK = re.compile(
    r"^(hi+|hello|hey+|hiya|yo|namaste|good (morning|afternoon|evening|night)|thanks?( you)?|"
    r"thank u|thx|ty|ok(ay)?|cool|nice|great|bye|goodbye|see you)\b"
    r"|how are you|how r u|what's up|wassup|who are you|your name|are you (a bot|human|real)"
    r"|(like|love) you|you('re| are) (so )?(cute|sweet|nice|great|awesome|the best|helpful)"
)
INSULTS = re.compile(
    r"\b(stupid|idiot|dumb|useless|pathetic|shut up|hate you|worst|rubbish|nonsense|"
    r"f+u+c+k\w*|bloody|crap)\b"
)
AT_PENNY = re.compile(r"\b(you|your|bot|penny|this (app|chat|thing))\b")
BANKING_WORDS = re.compile(
    r"\b(bank|banking|account|card|cards|atm|upi|neft|imps|rtgs|transfer|payment|money|loan|"
    r"emi|mortgage|statement|fee|charges?|balance|cheque|kyc|branch|deposit|withdraw\w*|"
    r"credit|debit|vaultify|refund|otp|pin|interest|invest\w*|fund|sip|ticket)\b"
)

SENSITIVE_REPLY = (
    "For your safety, please never share your OTP, PIN, CVV, full card number or account "
    "number, not even with me. Vaultify will never ask for them. If you think someone else "
    "has seen them, block your card in the app under Cards > Block card and call our 24x7 fraud "
    "helpline on 1800-000-1234."
)
ABUSIVE_REPLY = (
    "I'm sorry you're having a frustrating time. I'm here to help with your banking, and if you "
    "tell me what went wrong, I'll do my best. You can also raise a ticket to reach our team "
    "directly."
)
UNAVAILABLE_REPLY = (
    "I'm having a little trouble answering right now. Please try again in a moment, or raise a "
    "support ticket and our team will help you."
)
CITATION = re.compile(r"\s*\[KB-POL-[A-Z]+-\d{2}\]")


@dataclass(frozen=True)
class Classification:
    kind: ChatKind
    intent: str | None = None


def classify(text: str) -> Classification:
    """Decide what kind of message this is, using fixed rules (no AI)."""
    lowered = " ".join(_WORDS.findall(text.lower()))
    if contains_secret(text):
        return Classification(ChatKind.SENSITIVE)
    if INSULTS.search(lowered) and AT_PENNY.search(lowered):
        return Classification(ChatKind.ABUSIVE)

    intent = guess_intent(text)
    if intent != "other":
        kind = ChatKind.COMPLAINT if intent in COMPLAINT_INTENTS else ChatKind.ANSWERED
        return Classification(kind, intent)
    if SMALL_TALK.search(lowered):
        return Classification(ChatKind.SMALL_TALK)
    if BANKING_WORDS.search(lowered):
        return Classification(ChatKind.FALLBACK)
    return Classification(ChatKind.OFF_TOPIC)


def reply(
    db: Session, message: str, first_name: str | None, provider: AIProvider | None = None
) -> ChatResponse:
    """Classify, answer and record one chat message as a traced AI run."""
    provider = provider or get_provider()
    recorder = RunRecorder(
        RunType.CHAT,
        provider.model_id,
        getattr(provider, "chat_prompt_version", CHAT_PROMPT_VERSION),
    )
    error: ErrorCategory | None = None

    with recorder.span("input_validation"):
        pass  # ChatRequest has already checked the length

    with recorder.span("pii_redaction"):
        clean = redact(message, known_names=[first_name] if first_name else None).text

    with recorder.span("message_classification"):
        result = classify(message)  # the raw text is needed to spot an OTP or card number
    kind = result.kind

    if kind == ChatKind.SENSITIVE:
        text = SENSITIVE_REPLY
    elif kind == ChatKind.ABUSIVE:
        text = ABUSIVE_REPLY
    else:
        passages: list[PolicyPassage] = []
        if result.intent:
            with recorder.span("retrieval"):
                found = get_retriever().search_policy(clean, result.intent, k=2)
            passages = [
                PolicyPassage(p.doc_id, p.title, p.text)
                for p in found
                if p.score >= MIN_ANSWER_SCORE
            ]
            if kind == ChatKind.ANSWERED and not passages:
                kind = ChatKind.FALLBACK  # nothing reliable to answer with

        try:
            with recorder.span("answer_generation"):
                response = provider.chat_reply(ChatTurn(clean, kind.value, first_name, passages))
                recorder.add_tokens(response.tokens_in, response.tokens_out)
                text = CITATION.sub("", response.content).strip()
                text = text.replace(CUSTOMER_PLACEHOLDER, first_name or "there")
        except AIError as failure:
            error, kind, text = failure.category, ChatKind.FALLBACK, UNAVAILABLE_REPLY
        except Exception:
            error, kind, text = ErrorCategory.UNKNOWN, ChatKind.FALLBACK, UNAVAILABLE_REPLY

    run = recorder.build_run(
        ticket_id=None,
        status=RunStatus.FAILED if error else RunStatus.SUCCESS,
        error_type=error,
    )
    db.add(run)
    db.commit()

    return ChatResponse(
        reply=text,
        kind=kind,
        suggest_ticket=kind in (ChatKind.COMPLAINT, ChatKind.FALLBACK, ChatKind.SENSITIVE),
        run_id=str(run.run_id),
        trace_id=run.trace_id,
    )
