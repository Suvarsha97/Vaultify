"""Penny, the customer chat assistant.

Every message is first checked by fixed SAFETY rules (no AI): an OTP, card number or insult
never reaches the AI. Then gpt-4o works out what the message means (any phrasing or typos)
and Penny answers in English; with the stand-in AI, or if that call fails, fixed rules
decide instead:

    sensitive  OTP, PIN, card or account number shared  -> fixed safety warning (no AI)
    account_query "my balance", "my cards"...            -> the customer's OWN saved data
    abusive    insult aimed at Penny                    -> calm fixed reply (no AI)
    complaint  a banking problem                        -> empathy + policy steps + ticket button
    answered   a banking question the policy pages cover -> answer from the policy pages
    fallback   banking, but nothing reliable to say      -> ticket button
    small_talk hi / thanks / "my name is ..."           -> warm reply, steered back to banking
    off_topic  weather, cricket, homework...             -> friendly redirect

Penny never creates tickets herself: she only suggests the Raise a Ticket button.
"""

import json
import re
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.ai.factory import get_provider
from app.ai.fake_provider import guess_intent
from app.ai.provider import CUSTOMER_PLACEHOLDER, AIError, AIProvider, ChatTurn, PolicyPassage
from app.ai.retrieval import get_retriever
from app.db.enums import ErrorCategory, Priority, RunStatus, RunType
from app.schemas.chat import ChatKind, ChatResponse, ServiceUpdate
from app.schemas.help import SourceOut
from app.services import incident_admin, penny_profile
from app.services.help_center import topic_for_intent
from app.services.pii import contains_secret, redact
from app.services.run_recorder import RunRecorder
from app.services.triage import ALLOWED_INTENTS, INTENT_RULES

CHAT_PROMPT_VERSION = "chat-v1"
MIN_ANSWER_SCORE = 0.6  # policy match needed before Penny answers a question herself
CLOSE_TO_BEST = 0.15  # other pages are only used if they match almost as well as the best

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
# Messages that may be about a known outage (not greetings, insults or shared secrets).
INCIDENT_AWARE = {
    ChatKind.COMPLAINT,
    ChatKind.ANSWERED,
    ChatKind.FALLBACK,
    ChatKind.ACCOUNT_QUERY,
}
CITATION = re.compile(r"\s*\[KB-POL-[A-Z]+-\d{2}\]")


@dataclass(frozen=True)
class Classification:
    kind: ChatKind
    intent: str | None = None
    search: str | None = None  # the AI's short English version of the message, for search
    topics: tuple[str, ...] = ()  # for account_query: balance, cards, credit_limit...


def classify(text: str) -> Classification:
    """Decide what kind of message this is, using fixed rules (no AI)."""
    lowered = " ".join(_WORDS.findall(text.lower()))
    if contains_secret(text):
        return Classification(ChatKind.SENSITIVE)
    if INSULTS.search(lowered) and AT_PENNY.search(lowered):
        return Classification(ChatKind.ABUSIVE)

    topics = penny_profile.account_topics(text)
    if topics:  # about the customer's own balance, cards, limits...
        return Classification(ChatKind.ACCOUNT_QUERY, topics=tuple(topics))

    intent = guess_intent(text)
    if intent != "other":
        kind = ChatKind.COMPLAINT if intent in COMPLAINT_INTENTS else ChatKind.ANSWERED
        return Classification(kind, intent)
    if SMALL_TALK.search(lowered):
        return Classification(ChatKind.SMALL_TALK)
    if BANKING_WORDS.search(lowered):
        return Classification(ChatKind.FALLBACK)
    return Classification(ChatKind.OFF_TOPIC)


# Kinds the AI may choose; the safety kinds (sensitive, abusive) only ever come from rules.
AI_KINDS = {
    ChatKind.ACCOUNT_QUERY,
    ChatKind.ANSWERED,
    ChatKind.COMPLAINT,
    ChatKind.SMALL_TALK,
    ChatKind.OFF_TOPIC,
    ChatKind.FALLBACK,
}


def understand(
    raw: str, clean: str, provider: AIProvider
) -> tuple[Classification, tuple[int | None, int | None]]:
    """Safety rules first; then the AI's reading of the redacted message, if it can.

    Returns the classification and the AI's token counts (None when no AI call was made).
    """
    rules = classify(raw)  # the raw text is needed to spot an OTP or card number
    if rules.kind in (ChatKind.SENSITIVE, ChatKind.ABUSIVE):
        return rules, (None, None)  # never sent to the AI
    if not getattr(provider, "understands_chat", False):
        return rules, (None, None)  # the stand-in AI: fixed rules only
    try:
        response = provider.understand_chat(clean)
        data = json.loads(response.content)
        kind = ChatKind(data.get("kind"))
        if kind not in AI_KINDS:
            raise ValueError(kind)
    except Exception:  # AI unavailable or unclear answer: the fixed rules decide
        return rules, (None, None)
    intent = data.get("intent")
    intent = intent if intent in ALLOWED_INTENTS and intent != "other" else None
    search = data.get("english")
    search = search.strip()[:300] if isinstance(search, str) and search.strip() else None
    topics: tuple[str, ...] = ()
    if kind == ChatKind.ACCOUNT_QUERY:
        listed = data.get("topics") if isinstance(data.get("topics"), list) else []
        topics = tuple(t for t in listed if t in penny_profile.TOPICS) or rules.topics
    elif rules.kind == ChatKind.ACCOUNT_QUERY and kind != ChatKind.COMPLAINT:
        kind, topics = ChatKind.ACCOUNT_QUERY, rules.topics  # "my balance" is never a policy page
    tokens = (response.tokens_in, response.tokens_out)
    return Classification(kind, intent, search, topics), tokens


def reply(
    db: Session,
    message: str,
    first_name: str | None,
    provider: AIProvider | None = None,
    customer_id: int | None = None,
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
        result, tokens = understand(message, clean, provider)
        recorder.add_tokens(*tokens)
    kind = result.kind
    passages: list[PolicyPassage] = []
    needs_sign_in = suggest_from_profile = False

    if kind == ChatKind.SENSITIVE:
        text = SENSITIVE_REPLY
    elif kind == ChatKind.ABUSIVE:
        text = ABUSIVE_REPLY
    elif kind == ChatKind.ACCOUNT_QUERY:
        if customer_id is None:  # a visitor (or staff): nobody's data to look at
            text, needs_sign_in = penny_profile.SIGN_IN_REPLY, True
        else:
            with recorder.span("profile_lookup"):  # the token's customer, never another
                answer = penny_profile.answer_for(db, customer_id, list(result.topics), message)
            text, suggest_from_profile = answer.text, answer.suggest_ticket
            if answer.explain:  # comparisons: worded by the AI from these facts only
                try:
                    with recorder.span("answer_generation"):
                        turn = ChatTurn(clean, kind.value, first_name, answer.explain)
                        response = provider.chat_reply(turn)
                        recorder.add_tokens(response.tokens_in, response.tokens_out)
                        text = response.content.replace(CUSTOMER_PLACEHOLDER, first_name or "there")
                except Exception:  # the exact facts from the templates are still correct
                    text = answer.text
    else:
        if kind in (ChatKind.ANSWERED, ChatKind.COMPLAINT):
            with recorder.span("retrieval"):
                # The English version finds the right page even for Hinglish, Hindi or slang.
                found = get_retriever().search_policy(result.search or clean, result.intent, k=3)
            best = found[0].score if found else 0
            passages = [
                PolicyPassage(p.doc_id, p.title, p.text)
                for p in found
                if p.score >= MIN_ANSWER_SCORE and p.score >= best - CLOSE_TO_BEST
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
            error, kind = failure.category, ChatKind.FALLBACK
            text, passages = UNAVAILABLE_REPLY, []
        except Exception:
            error, kind = ErrorCategory.UNKNOWN, ChatKind.FALLBACK
            text, passages = UNAVAILABLE_REPLY, []

    service_update = None
    if kind in INCIDENT_AWARE:
        try:
            with recorder.span("incident_check"):
                # Only a CONFIRMED incident with an update a person APPROVED is ever shown.
                incident = incident_admin.update_for_message(
                    db, result.search or clean, customer_id
                )
            if incident is not None:
                service_update = ServiceUpdate(
                    incident_id=incident.incident_id, message=incident.approved_response
                )
        except Exception:  # never let this stop Penny's normal answer
            service_update = None

    run = recorder.build_run(
        ticket_id=None,
        status=RunStatus.FAILED if error else RunStatus.SUCCESS,
        error_type=error,
    )
    db.add(run)
    db.commit()

    answered_from_policy = kind in (ChatKind.ANSWERED, ChatKind.COMPLAINT)
    from_profile = kind == ChatKind.ACCOUNT_QUERY and not needs_sign_in
    if from_profile:
        sources = [SourceOut(id=penny_profile.PROFILE_SOURCE_ID, title="your saved profile")]
    elif answered_from_policy:
        sources = [SourceOut(id=p.doc_id, title=p.title) for p in passages]
    else:
        sources = []
    return ChatResponse(
        reply=text,
        kind=kind,
        suggest_ticket=kind in (ChatKind.COMPLAINT, ChatKind.FALLBACK, ChatKind.SENSITIVE)
        or suggest_from_profile,
        sources=sources,
        needs_sign_in=needs_sign_in,
        service_update=service_update,
        help_topic=topic_for_intent(result.intent) if answered_from_policy else None,
        run_id=str(run.run_id),
        trace_id=run.trace_id,
    )
