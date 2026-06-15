import re

GUEST_PATTERNS = (
    re.compile(r"^guest\b", re.IGNORECASE),
    re.compile(r"^phone\b", re.IGNORECASE),
    re.compile(r"^unknown\b", re.IGNORECASE),
    re.compile(r"^participant\b", re.IGNORECASE),
)

INFORMAL_PATTERNS = (
    re.compile(r"\b(lol|lmao|haha|omg|wtf)\b", re.IGNORECASE),
    re.compile(r"\b(just kidding|jk|no worries|maybe|probably|might)\b", re.IGNORECASE),
    re.compile(r"\b(i think|i guess|sort of|kind of)\b", re.IGNORECASE),
)


def is_blocked_label(label: str) -> bool:
    return any(p.search(label.strip()) for p in GUEST_PATTERNS)


def is_informal_text(text: str) -> bool:
    return any(p.search(text) for p in INFORMAL_PATTERNS)
