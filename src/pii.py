import re

EMAIL_RE = re.compile(r"[\w.+-]+@[\w.-]+\.[^\W\d_]{2,}")
CARD_RE = re.compile(r"(?<![\w+])[0-9](?:[ -]?[0-9]){12,18}(?!\w)")
PHONE_RE = re.compile(
    r"(?<![\w+])(?:\+7|7|8)[ (.-]*[0-9]{3}[ ).-]*"
    r"[0-9]{3}[ .-]*[0-9]{2}[ .-]*([0-9]{2})(?!\w)"
)


def mask_pii(text):
    text = EMAIL_RE.sub("[email]", text)
    text = CARD_RE.sub("****-****-****-****", text)
    return PHONE_RE.sub(r"+7 (***) ***-**-\1", text)
