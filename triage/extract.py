"""Regex-based field extraction. Used by the offline engine and to backfill
anything the model leaves empty."""
from __future__ import annotations

import re

from .models import Contact

EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
PHONE_RE = re.compile(r"\+?\d[\d\s().-]{6,}\d")
NAME_INTRO_RE = re.compile(
    r"\b(?:my name is|i am|i'm|this is)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)"
)
COMPANY_RE = re.compile(
    r"\b(?:at|from|with)\s+([A-Z][\w&-]*[a-z][\w&-]*(?:\s+[A-Z][\w&-]*[a-z][\w&-]*){0,3})"
)
SIGN_OFFS = ("thanks", "thank you", "best", "regards", "cheers", "sincerely", "best regards", "kind regards")

FREE_MAIL = {"gmail.com", "yahoo.com", "outlook.com", "hotmail.com", "icloud.com", "proton.me", "protonmail.com", "fastmail.com", "gmx.de", "web.de", "mail.ru", "yandex.ru"}
COMPANY_STOPWORDS = {"The", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"}


def _name_from_signature(body: str) -> str | None:
    lines = [ln.strip().rstrip(",") for ln in body.strip().splitlines() if ln.strip()]
    for i, line in enumerate(lines[:-1]):
        if line.lower().rstrip(",!. ") in SIGN_OFFS:
            candidate = lines[i + 1]
            if re.fullmatch(r"[A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2}", candidate):
                return candidate
    return None


def _company_from_email(email: str | None) -> str | None:
    if not email:
        return None
    domain = email.split("@", 1)[1].lower()
    if domain in FREE_MAIL:
        return None
    root = domain.split(".")[0]
    return root.replace("-", " ").title()


def _sender_parts(sender: str) -> tuple[str | None, str | None]:
    # "Jane Doe <jane@acme.io>" -> ("Jane Doe", "jane@acme.io")
    match = re.match(r"\s*\"?([^\"<]+?)\"?\s*<([^>]+)>", sender or "")
    if match:
        return match.group(1).strip(), match.group(2).strip()
    email = EMAIL_RE.search(sender or "")
    return None, email.group(0) if email else None


def extract_contact(body: str, sender: str = "") -> Contact:
    sender_name, sender_email = _sender_parts(sender)

    email = sender_email
    if not email:
        found = EMAIL_RE.search(body)
        email = found.group(0) if found else None

    name = sender_name
    if not name:
        intro = NAME_INTRO_RE.search(body)
        name = intro.group(1) if intro else _name_from_signature(body)

    company = _company_from_email(email)
    for match in ([] if company else COMPANY_RE.finditer(body)):
        candidate = match.group(1).strip(" .,")
        if candidate.split()[0] not in COMPANY_STOPWORDS and candidate != name:
            company = candidate
            break

    phone = None
    for match in PHONE_RE.finditer(body):
        digits = re.sub(r"\D", "", match.group(0))
        if 8 <= len(digits) <= 15:
            phone = match.group(0).strip()
            break

    return Contact(name=name, email=email, company=company, phone=phone)
