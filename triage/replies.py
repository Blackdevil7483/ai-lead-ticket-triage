from __future__ import annotations

from .models import Category, Priority, TriageResult

SIGNATURE = "Best regards,\nThe {team} Team"

BODIES = {
    Category.SALES: (
        "Thanks for your interest! I'd be glad to walk you through our plans and pricing. "
        "Could you share roughly how many people will use it and when you're hoping to start? "
        "Happy to set up a short call at a time that suits you."
    ),
    Category.SUPPORT: (
        "Thanks for reaching out, and sorry for the trouble. "
        "I've logged this with our support team and we're looking into it. "
        "If you can, please reply with any error messages or screenshots -- it helps us fix things faster."
    ),
    Category.COMPLAINT: (
        "I'm sorry about your experience -- that's not the standard we aim for. "
        "I've passed this to a senior member of our team, who will review your account "
        "and get back to you personally."
    ),
    Category.PARTNERSHIP: (
        "Thanks for thinking of us. We're always open to good partnerships. "
        "I've shared your note with the right person on our side, and they'll follow up "
        "to find a time to talk."
    ),
    Category.OTHER: (
        "Thanks for your message. We've received it and someone from our team will get back to you shortly."
    ),
}

TIMELINE = {
    Priority.URGENT: "You'll hear from us within the hour.",
    Priority.HIGH: "You'll hear from us today.",
    Priority.MEDIUM: "We usually reply within one business day.",
    Priority.LOW: "We usually reply within two business days.",
}


def draft_reply(result: TriageResult, team: str = "Support") -> str:
    name = (result.contact.name or "").split(" ")[0]
    greeting = f"Hi {name}," if name else "Hi there,"
    body = BODIES[result.category]
    return f"{greeting}\n\n{body} {TIMELINE[result.priority]}\n\n{SIGNATURE.format(team=team)}"
