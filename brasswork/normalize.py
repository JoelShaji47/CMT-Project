"""Small helpers that clean up text typed by people, so we can compare it reliably.

Example: "ZOYA.MENON66​@EXAMPLE.COM" (uppercase, plus an invisible zero-width space)
and "zoya.menon66@example.com" should count as the same email.
"""
import re
import unicodedata

# Invisible characters that sneak in when people copy and paste:
# zero-width space/joiners, left-to-right marks, word joiner, byte-order mark, soft hyphen.
_INVISIBLE = re.compile("[​-‏⁠﻿­]")
_SPACES = re.compile(r"\s+")


def clean_text(value):
    """Return a tidy string: NFKC-normalised, invisible chars removed, spaces collapsed.

    Anything that is not a string (None, a number, a list) becomes "".
    NFKC turns look-alike characters into their plain form (e.g. full-width letters).
    """
    if not isinstance(value, str):
        return ""
    text = unicodedata.normalize("NFKC", value)
    text = _INVISIBLE.sub("", text)
    return _SPACES.sub(" ", text).strip()


def key_text(value):
    """Text for comparing, ignoring case: 'Zoya  Menon' -> 'zoya menon'."""
    return clean_text(value).casefold()


def norm_email(value):
    """Lowercase email with all spaces and invisible characters removed."""
    return key_text(value).replace(" ", "")


def phone_digits(value):
    """Last 10 digits of a phone number, so '+91 70008 78237', '07000878237'
    and '70008-78237' all compare equal. Returns "" if there are no digits."""
    digits = re.sub(r"\D", "", clean_text(value))
    return digits[-10:]
