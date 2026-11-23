"""Vaultify's password rules (the same rules the sign-up page shows as a checklist).

A password must:
  - contain at least 8 characters,
  - mix letters, numbers and special characters,
  - not contain the person's name or email,
  - not be a commonly used password (e.g. "Password@123" or "Welcome1!").

"Unique to your Vaultify account" cannot be checked by any website, so it is advice only.
"""

import re

MIN_LENGTH = 8

# The words behind the most common (and most often leaked) passwords. A password that is
# just one of these plus numbers or symbols ("Password@123", "Qwerty#2024") is rejected.
COMMON_WORDS = frozenset(
    """
    password passw0rd pass admin administrator welcome letmein qwerty qwertyuiop asdf
    asdfgh zxcvbn iloveyou love monkey dragon sunshine princess football cricket baseball
    shadow master superman batman trustno login abc abcd abcdef abcdefg test guest user
    secret changeme default india bharat hello freedom whatever starwars computer
    """.split()
)
# Fully common passwords (checked as typed, ignoring capitals).
COMMON_PASSWORDS = frozenset(
    """
    12345678 123456789 1234567890 11111111 00000000 87654321 12341234 11223344
    1q2w3e4r 1qaz2wsx qwerty123 abc12345 a1b2c3d4 password1 password123 iloveyou1
    """.split()
)

_LETTERS = re.compile(r"[A-Za-z]")
_DIGITS = re.compile(r"\d")
_SPECIAL = re.compile(r"[^A-Za-z0-9]")
_SPLIT = re.compile(r"[^a-z]+")


def _personal_parts(full_name: str, email: str) -> set[str]:
    """Name parts and email parts of 3+ letters, e.g. 'meera', 'iyer', 'demo'."""
    local = email.split("@")[0].lower()
    words = _SPLIT.split(full_name.lower()) + _SPLIT.split(local)
    return {word for word in words if len(word) >= 3}


def password_problems(password: str, full_name: str = "", email: str = "") -> list[str]:
    """Every rule the password breaks, in plain words (empty list = strong enough)."""
    problems = []
    if len(password) < MIN_LENGTH:
        problems.append(f"use at least {MIN_LENGTH} characters")
    if not _LETTERS.search(password):
        problems.append("include at least one letter")
    if not _DIGITS.search(password):
        problems.append("include at least one number")
    if not _SPECIAL.search(password):
        problems.append("include at least one special character, such as @ # $ or !")

    lowered = password.lower()
    if any(part in lowered for part in _personal_parts(full_name, email)):
        problems.append("do not use your name or email in your password")

    letters_only = "".join(ch for ch in lowered if ch.isalpha())
    if lowered in COMMON_PASSWORDS or letters_only in COMMON_WORDS:
        problems.append("this password is too common; choose something less predictable")
    return problems
