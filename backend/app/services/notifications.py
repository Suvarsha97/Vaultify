"""The emails Vaultify sends, and who receives them.

Emails never contain personal or sensitive details: only the customer's first name, the
ticket ID, the (redacted) subject and the status, with a link to sign in and read more.
That is how banks email their customers.
"""

from html import escape

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.enums import CUSTOMER_STATUS_LABEL, TicketStatus
from app.db.models import Agent, Ticket
from app.services.email import Email

BRAND = "#5b3fe4"


def _layout(heading: str, paragraphs: list[str], button: tuple[str, str] | None = None) -> str:
    """A simple branded HTML email (inline styles, because email apps ignore stylesheets)."""
    body = "".join(f'<p style="margin:0 0 14px;line-height:1.5">{p}</p>' for p in paragraphs)
    if button and button[1].startswith("http"):  # no button when links are switched off
        label, url = button
        body += (
            f'<p style="margin:22px 0"><a href="{escape(url)}" style="background:{BRAND};'
            "color:#fff;padding:12px 22px;border-radius:8px;text-decoration:none;"
            f'font-weight:600">{escape(label)}</a></p>'
        )
    return (
        '<div style="font-family:Segoe UI,Arial,sans-serif;max-width:560px;margin:auto;'
        'color:#18163a">'
        f'<div style="background:{BRAND};color:#fff;padding:18px 24px;border-radius:12px 12px 0 0;'
        'font-size:20px;font-weight:700">Vaultify</div>'
        '<div style="border:1px solid #e4e0f5;border-top:0;padding:24px;'
        'border-radius:0 0 12px 12px">'
        f'<h2 style="margin:0 0 16px;font-size:20px">{escape(heading)}</h2>{body}'
        '<p style="margin:24px 0 0;font-size:12px;color:#8a88a6">Vaultify will never ask for your '
        "password, OTP, PIN or CVV. This is an automated message; please do not reply.</p>"
        "</div></div>"
    )


def _first(name: str) -> str:
    return escape(name.split()[0]) if name else "there"


def _link(path: str) -> str:
    """A link into the app, or plain words when EMAIL_LINKS is off.

    Gmail blocks automated mail from new sender accounts that links to raw cloud host names
    (*.cloudapp.azure.com) as suspicious, so production can send emails without links.
    """
    settings = get_settings()
    if not settings.email_links:
        return "the Vaultify website"
    return settings.app_base_url.rstrip("/") + path


# ---------------------------------------------------------------------------
# Accounts
# ---------------------------------------------------------------------------
def verification_email(to: str, name: str, code: str, minutes: int) -> Email:
    first = _first(name)
    return Email(
        to=to,
        kind="verification",
        subject=f"{code} is your Vaultify verification code",
        text=(
            f"Hi {first},\n\nYour Vaultify verification code is {code}.\n"
            f"It expires in {minutes} minutes.\n\n"
            "If you did not create a Vaultify account, you can ignore this email.\n"
            "Never share this code with anyone, including Vaultify staff."
        ),
        html=_layout(
            "Verify your email address",
            [
                f"Hi {first},",
                "Enter this code on the verification screen to finish creating your account:",
                f'<span style="font-size:30px;font-weight:800;letter-spacing:6px">{code}</span>',
                f"The code expires in {minutes} minutes. If you did not create a Vaultify "
                "account, you can ignore this email.",
                "<strong>Never share this code with anyone, including Vaultify staff.</strong>",
            ],
        ),
    )


def welcome_email(to: str, name: str) -> Email:
    first = _first(name)
    return Email(
        to=to,
        kind="welcome",
        subject="Welcome to Vaultify: your account is ready",
        text=(
            f"Hi {first},\n\nYour Vaultify account has been created and your email is verified.\n"
            "You can now raise support tickets, track them in My Tickets and chat with Penny.\n\n"
            f"Sign in: {_link('/signin')}"
        ),
        html=_layout(
            "Your account is ready",
            [
                f"Hi {first},",
                "Your Vaultify account has been created and your email address is verified.",
                "You can now raise support tickets, follow them in My Tickets, and chat with "
                "Penny, our banking assistant.",
            ],
            ("Go to Vaultify", _link("/signin")),
        ),
    )


def password_reset_email(to: str, name: str, link: str, minutes: int) -> Email:
    first = _first(name)
    return Email(
        to=to,
        kind="password_reset",
        subject="Reset your Vaultify password",
        text=(
            f"Hi {first},\n\nWe received a request to reset your Vaultify password.\n"
            f"Open this link to choose a new password (it works once, for {minutes} minutes):\n"
            f"{link}\n\nIf you did not ask for this, ignore this email: your password stays "
            "the same."
        ),
        html=_layout(
            "Reset your password",
            [
                f"Hi {first},",
                "We received a request to reset your Vaultify password. The button below works "
                f"<strong>once</strong>, for <strong>{minutes} minutes</strong>.",
                "If you did not ask for this, ignore this email: your password stays the same.",
            ],
            ("Choose a new password", link),
        ),
    )


def card_status_email(to: str, name: str, card_name: str, blocked: bool, reason: str = "") -> Email:
    """Tell a customer their (simulated) card was blocked or unblocked by Vaultify."""
    first = _first(name)
    what = "blocked" if blocked else "unblocked"
    why = f" Reason: {reason}." if reason else ""
    advice = (
        "If you did not expect this, please raise a support ticket or call 1800-000-1000."
        if blocked
        else "You can use your card again. If you did not ask for this, call 1800-000-1000."
    )
    return Email(
        to=to,
        kind=f"card_{what}",
        subject=f"Your Vaultify {card_name} has been {what}",
        text=(
            f"Hi {first},\n\nYour {card_name} has been {what} by the Vaultify team.{why}\n"
            f"{advice}\n\n(Vaultify is a demo bank: this card is simulated.)"
        ),
        html=_layout(
            f"Your card has been {what}",
            [
                f"Hi {first},",
                f"Your <strong>{card_name}</strong> has been <strong>{what}</strong> by the "
                f"Vaultify team.{why}",
                advice,
                "<em>Vaultify is a demo bank: this card is simulated.</em>",
            ],
            ("View my cards", _link("/profile")),
        ),
    )


def staff_invite_email(to: str, name: str, link: str, hours: int) -> Email:
    """A new staff account: the person chooses their own password with a single-use link."""
    first = _first(name)
    return Email(
        to=to,
        kind="staff_invite",
        subject="You have been added to the Vaultify Support Portal",
        text=(
            f"Hi {first},\n\nAn administrator created a Vaultify Support Portal account for you.\n"
            f"Open this link to choose your password (it works once, for {hours} hours):\n"
            f"{link}\n\nThen sign in at {_link('/staff/signin')}."
        ),
        html=_layout(
            "Welcome to the Vaultify Support Portal",
            [
                f"Hi {first},",
                "An administrator created a Vaultify Support Portal account for you. Choose your "
                f"password with the button below. It works <strong>once</strong>, for "
                f"<strong>{hours} hours</strong>.",
                "If you were not expecting this, you can ignore this email.",
            ],
            ("Choose my password", link),
        ),
    )


def password_changed_email(to: str, name: str, signin_path: str = "/signin") -> Email:
    first = _first(name)
    return Email(
        to=to,
        kind="password_changed",
        subject="Your Vaultify password was changed",
        text=(
            f"Hi {first},\n\nYour Vaultify password was just changed.\n"
            "If this was not you, call our 24x7 helpline on 1800-000-1000 straight away."
        ),
        html=_layout(
            "Your password was changed",
            [
                f"Hi {first},",
                "Your Vaultify password was just changed. You can now sign in with it.",
                "<strong>If this was not you</strong>, call our 24x7 helpline on "
                "1800-000-1000 straight away.",
            ],
            ("Sign in", _link(signin_path)),
        ),
    )


# ---------------------------------------------------------------------------
# Tickets: customer emails
# ---------------------------------------------------------------------------
_CUSTOMER_UPDATES = {
    TicketStatus.APPROVED: (
        "Your ticket {id} has been resolved",
        "Our support team has replied to your ticket. Sign in to read the response.",
        "Read the response",
    ),
    TicketStatus.INFO_REQUESTED: (
        "Action required on your ticket {id}",
        "Our support team needs a little more information to resolve your ticket. "
        "Please sign in and use Provide Information.",
        "Provide information",
    ),
    TicketStatus.ESCALATED: (
        "Your ticket {id} has been escalated",
        "Your ticket has been passed to a specialist team, who will look into it with priority.",
        "View your ticket",
    ),
    TicketStatus.REJECTED: (
        "Update on your ticket {id}",
        "Our support team has reviewed your ticket and is unable to proceed with this request. "
        "Sign in to read the reason.",
        "Read the response",
    ),
    TicketStatus.CLOSED: (
        "Your ticket {id} has been closed",
        "Your ticket is now closed. If you still need help, you can raise a new ticket "
        "at any time.",
        "View your ticket",
    ),
}


def ticket_received_email(ticket: Ticket) -> Email:
    first = _first(ticket.customer_name)
    url = _link(f"/my-tickets/{ticket.ticket_id}")
    subject_line = escape(ticket.subject)
    return Email(
        to=ticket.email,
        kind="ticket_received",
        subject=f"We've received your ticket {ticket.ticket_id}",
        text=(
            f"Hi {first},\n\nThank you for contacting Vaultify. We have received your ticket "
            f"{ticket.ticket_id} ({ticket.subject}). Our support team will review it shortly.\n\n"
            f"Track it here: {url}"
        ),
        html=_layout(
            "We've received your ticket",
            [
                f"Hi {first},",
                f"Thank you for contacting Vaultify. Your ticket "
                f"<strong>{ticket.ticket_id}</strong> ({subject_line}) has been received, "
                "and our support team will review it shortly.",
            ],
            ("Track your ticket", url),
        ),
    )


def ticket_update_email(ticket: Ticket) -> Email | None:
    """The customer's email for a status change (None if this change is internal)."""
    update = _CUSTOMER_UPDATES.get(ticket.status)
    if update is None:
        return None
    subject, sentence, button = update
    if ticket.status == TicketStatus.ESCALATED and ticket.specialist_queue:
        from app.services.lifecycle import queue_label

        sentence = (
            f"Your ticket has been passed to our {queue_label(ticket.specialist_queue)} "
            "specialist team, who will look into it with priority."
        )
    first = _first(ticket.customer_name)
    url = _link(f"/my-tickets/{ticket.ticket_id}")
    status = CUSTOMER_STATUS_LABEL[ticket.status]
    return Email(
        to=ticket.email,
        kind=f"ticket_{ticket.status.value}",
        subject=subject.format(id=ticket.ticket_id),
        text=(
            f"Hi {first},\n\n{sentence}\n\nTicket: {ticket.ticket_id} ({ticket.subject})\n"
            f"Status: {status}\n\n{button}: {url}"
        ),
        html=_layout(
            subject.format(id=ticket.ticket_id),
            [
                f"Hi {first},",
                sentence,
                f"Ticket: <strong>{ticket.ticket_id}</strong> ({escape(ticket.subject)})<br>"
                f"Status: <strong>{status}</strong>",
            ],
            (button, url),
        ),
    )


# ---------------------------------------------------------------------------
# Tickets: support team emails
# ---------------------------------------------------------------------------
def staff_addresses(db: Session) -> list[str]:
    """Every active support agent and admin."""
    return list(db.scalars(select(Agent.email).where(Agent.is_active.is_(True))))


def staff_emails(db: Session, ticket: Ticket, event: str) -> list[Email]:
    """event: 'new' (ticket raised), 'info' (the customer sent requested information) or
    'reopened' (the customer reopened a resolved or rejected ticket)."""
    url = _link(f"/agent/tickets/{ticket.ticket_id}")
    recipients = staff_addresses(db)
    if event == "new":
        subject = f"New {ticket.priority.value} ticket {ticket.ticket_id}"
        sentence = (
            f"A new ticket was raised and is waiting for review (priority {ticket.priority.value})."
        )
    elif event == "reopened":
        subject = f"Customer reopened ticket {ticket.ticket_id}"
        sentence = "The customer has reopened this ticket and explained why. Please review it."
        if ticket.assigned_agent and ticket.assigned_agent.is_active:
            recipients = [ticket.assigned_agent.email]  # back to the person who handled it
    else:
        subject = f"Customer replied on ticket {ticket.ticket_id}"
        sentence = "The customer has sent the information you requested. The AI has re-analysed it."
    return [
        Email(
            to=address,
            kind=f"staff_{event}",
            subject=subject,
            text=f"{sentence}\n\nTicket: {ticket.ticket_id} ({ticket.subject})\n\nReview: {url}",
            html=_layout(
                subject,
                [
                    sentence,
                    f"Ticket: <strong>{ticket.ticket_id}</strong> ({escape(ticket.subject)})",
                ],
                ("Review the ticket", url),
            ),
        )
        for address in recipients
    ]
