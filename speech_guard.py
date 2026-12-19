import re


class Unclear(Exception):
    def __init__(self, reason=None, draft=None):
        super().__init__()
        if reason:
            self.reason = reason
        self.draft = draft


def checked_text(text):
    if (
        not isinstance(text, str)
        or not 1 <= len(text.strip()) <= 4000
        or not text.strip().isprintable()
    ):
        raise Unclear
    return text.strip()


def reject_echo(text):
    cleaned = re.sub(r"[^\w]+", " ", text.casefold()).strip()
    if re.search(
        r"conversation about|spectacles eyeglasses|frame size lenses delivery|prices in rupees|कीमत के बारे|thank(s| you) for (watching|listening)|subscribe to|subtitles by|^you$|^music$|^silence$",
        cleaned,
    ):
        raise Unclear("background")
