# File Purpose: Category-screen candidate text and neutralize active or identifying content.
# Primary Functions/Classes: ScreeningResult, redact_text, pseudonymize_identifier.
# Inputs/Outputs: Untrusted text/identifiers in; conservative rejection or neutralized text out.

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass


EMAIL_RE = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.IGNORECASE)
PHONE_RE = re.compile(
    r"(?<!\w)(?:\+?1[\s.-]?)?(?:\(\d{3}\)|\d{3})[\s.-]\d{3}[\s.-]\d{4}(?!\w)"
)
SSN_RE = re.compile(r"(?<!\d)\d{3}-\d{2}-\d{4}(?!\d)")
STREET_ADDRESS_RE = re.compile(
    r"(?i)\b\d{1,6}\s+(?:[A-Z0-9.'-]+\s+){1,5}"
    r"(?:street|st|avenue|ave|road|rd|boulevard|blvd|drive|dr|lane|ln|court|ct)\b\.?"
)
JWT_RE = re.compile(
    r"(?<![A-Za-z0-9_-])eyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\."
    r"[A-Za-z0-9_-]{8,}(?![A-Za-z0-9_-])"
)
AUTHENTICATED_URL_RE = re.compile(r"(?i)\bhttps?://[^\s/@:]+:[^\s/@]+@[^\s<>()]+")
HOME_PATH_RE = re.compile(r"(?<!\w)(?:/Users/[^/\s]+|/home/[^/\s]+|~/)(?:/[^\s]*)?")
LONG_BASE64_RE = re.compile(r"(?<![A-Za-z0-9+/])[A-Za-z0-9+/]{48,}={0,2}(?![A-Za-z0-9+/])")
LONG_HEX_RE = re.compile(r"(?<![A-Fa-f0-9])[A-Fa-f0-9]{48,}(?![A-Fa-f0-9])")
ACTIVE_HTML_RE = re.compile(r"(?is)<[^>]+>")
EVENT_HANDLER_RE = re.compile(
    r"(?i)\bon[a-z][a-z0-9_-]*\s*=\s*(?:\"[^\"]*\"|'[^']*'|[^\s>]+)"
)
ACTIVE_URL_RE = re.compile(r"(?i)\b(?:javascript|data):[^\s<>()]+")
MARKDOWN_LINK_RE = re.compile(r"!?\[[^\]]*\]\([^)]+\)")
HTTP_URL_RE = re.compile(r"(?i)\bhttps?://[^\s<>()\[\]{}\"']+")
PROVIDER_TOKEN_RE = re.compile(
    r"(?<![A-Za-z0-9])(?:"
    r"sk-(?:ant-api\d{2}-|proj-)?[A-Za-z0-9_-]{16,}|"
    r"AIza[A-Za-z0-9_-]{20,}|"
    r"xai-[A-Za-z0-9_-]{16,}|"
    r"pplx-[A-Za-z0-9_-]{16,}|"
    r"hf_[A-Za-z0-9_-]{8,}|"
    r"github_pat_[A-Za-z0-9_]{20,}|"
    r"gh[pousr]_[A-Za-z0-9]{20,}|"
    r"xox[baprs]-[A-Za-z0-9-]{10,}|"
    r"AKIA[A-Z0-9]{16}"
    r")(?![A-Za-z0-9])"
)
BEARER_RE = re.compile(
    r"(?i)\b(?:authorization\s*:\s*)?bearer\s+[A-Za-z0-9._~+/=-]{8,}"
)
PRIVATE_KEY_RE = re.compile(
    r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----.*?"
    r"-----END [A-Z0-9 ]*PRIVATE KEY-----",
    re.DOTALL,
)
PRIVATE_KEY_HEADER_RE = re.compile(
    r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----",
)
CONNECTION_STRING_RE = re.compile(
    r"(?i)\b(?:postgres(?:ql)?|mysql|mariadb|mongodb(?:\+srv)?|redis|rediss|"
    r"amqp|amqps|mssql)://[^\s\"'<>]+"
)
SECRET_ASSIGNMENT_RE = re.compile(
    r"(?ix)\b("
    r"api[_-]?key|access[_-]?token|auth[_-]?token|bearer[_-]?token|"
    r"client[_-]?secret|private[_-]?key|secret[_-]?key|"
    r"aws[_-]?secret[_-]?access[_-]?key|database[_-]?url|"
    r"connection[_-]?string|password|passwd|credential|credentials|secret|token"
    r")\s*[:=]\s*(?:\"[^\"]{6,}\"|'[^']{6,}'|[^\s,;]{6,})"
)

SENSITIVE_PATTERNS: dict[str, re.Pattern[str]] = {
    "health": re.compile(
        r"(?i)\b(diagnos(?:is|ed)|medication|prescription|therapy|therapist|"
        r"doctor|patient|hospital|symptom|mental health|medical condition|disability)\b"
    ),
    "finance": re.compile(
        r"(?i)\b(bank|account balance|credit card|debit card|income|salary|tax(?:es)?|"
        r"debt|mortgage|investment|crypto|wallet|routing number)\b"
    ),
    "location": re.compile(
        r"(?i)\b(home address|street address|live[sd]? in|my location|where I live|"
        r"latitude|longitude|geolocation)\b"
    ),
    "relationship": re.compile(
        r"(?i)\b(my wife|my husband|my partner|my boyfriend|my girlfriend|"
        r"my spouse|relationship|divorce|dating)\b"
    ),
    "legal": re.compile(
        r"(?i)\b(lawsuit|attorney|lawyer|legal case|court|arrest|criminal|subpoena)\b"
    ),
    "third_party": re.compile(
        r"(?i)\b(?:my|our)\s+(?:friend|coworker|colleague|client|patient|boss|"
        r"employee|neighbor|sister|brother|mother|father|child|son|daughter)\b"
    ),
    "government_id": SSN_RE,
    "street_address": STREET_ADDRESS_RE,
    "active_content": re.compile(
        r"(?is)<[^>]+>|\bon[a-z][a-z0-9_-]*\s*=|(?:javascript|data):|"
        r"!?\[[^\]]*\]\([^)]+\)"
    ),
}


@dataclass(frozen=True, slots=True)
class ScreeningResult:
    allowed: bool
    redacted_text: str
    reasons: tuple[str, ...]


def contains_secret(text: str) -> bool:
    return any(
        pattern.search(text)
        for pattern in (
            PRIVATE_KEY_RE,
            PRIVATE_KEY_HEADER_RE,
            CONNECTION_STRING_RE,
            BEARER_RE,
            SECRET_ASSIGNMENT_RE,
            PROVIDER_TOKEN_RE,
        )
    )


def safe_identifier(value: object) -> str:
    raw = str(value or "")
    if contains_secret(raw):
        digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]
        return f"redacted-{digest}"
    return redact_text(raw)


def pseudonymize_identifier(kind: str, value: object) -> str:
    raw = str(value or "")
    digest = hashlib.sha256(f"{kind}\0{raw}".encode("utf-8")).hexdigest()[:20]
    return f"{kind}-{digest}"


def redact_text(text: str) -> str:
    redacted = ACTIVE_HTML_RE.sub("[REDACTED_ACTIVE_CONTENT]", text)
    redacted = EVENT_HANDLER_RE.sub("[REDACTED_ACTIVE_CONTENT]", redacted)
    redacted = ACTIVE_URL_RE.sub("[LINK]", redacted)
    redacted = MARKDOWN_LINK_RE.sub("[LINK]", redacted)
    redacted = AUTHENTICATED_URL_RE.sub("[LINK]", redacted)
    redacted = PRIVATE_KEY_RE.sub("[REDACTED_PRIVATE_KEY]", redacted)
    redacted = PRIVATE_KEY_HEADER_RE.sub("[REDACTED_PRIVATE_KEY]", redacted)
    redacted = CONNECTION_STRING_RE.sub("[REDACTED_CONNECTION_STRING]", redacted)
    redacted = BEARER_RE.sub("[REDACTED_SECRET]", redacted)
    redacted = SECRET_ASSIGNMENT_RE.sub("[REDACTED_SECRET]", redacted)
    redacted = PROVIDER_TOKEN_RE.sub("[REDACTED_SECRET]", redacted)
    redacted = EMAIL_RE.sub("[REDACTED_EMAIL]", redacted)
    redacted = PHONE_RE.sub("[REDACTED_PHONE]", redacted)
    redacted = SSN_RE.sub("[REDACTED_SSN]", redacted)
    redacted = STREET_ADDRESS_RE.sub("[REDACTED_ADDRESS]", redacted)
    redacted = JWT_RE.sub("[REDACTED_SECRET]", redacted)
    redacted = HOME_PATH_RE.sub("[REDACTED_HOME_PATH]", redacted)
    redacted = LONG_BASE64_RE.sub("[REDACTED_LONG_BLOB]", redacted)
    redacted = LONG_HEX_RE.sub("[REDACTED_LONG_BLOB]", redacted)
    redacted = HTTP_URL_RE.sub("[LINK]", redacted)
    return redacted


def screen_candidate(text: str) -> ScreeningResult:
    reasons: list[str] = []
    if contains_secret(text):
        reasons.append("credential")
    for label, pattern in {
        "ssn": SSN_RE,
        "street_address": STREET_ADDRESS_RE,
        "jwt": JWT_RE,
        "authenticated_url": AUTHENTICATED_URL_RE,
        "home_path": HOME_PATH_RE,
        "long_blob": re.compile(
            f"(?:{LONG_BASE64_RE.pattern})|(?:{LONG_HEX_RE.pattern})"
        ),
    }.items():
        if pattern.search(text):
            reasons.append(label)
    for category, pattern in SENSITIVE_PATTERNS.items():
        if pattern.search(text):
            reasons.append(category)
    return ScreeningResult(
        allowed=not reasons,
        redacted_text=redact_text(text),
        reasons=tuple(sorted(set(reasons))),
    )
