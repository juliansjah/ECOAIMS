from typing import Any

SENSITIVE_HEADER_NAMES = {
    "authorization",
    "proxy-authorization",
    "cookie",
    "set-cookie",
    "api-key",
    "apikey",
    "x-api-key",
    "x-auth-token",
    "x-access-token",
    "x-qa-internal-token",
}


def mask_sensitive_headers(headers: dict[str, Any]) -> dict[str, str]:
    masked: dict[str, str] = {}
    for key, value in headers.items():
        k = str(key).strip()
        if k.lower() in SENSITIVE_HEADER_NAMES:
            masked[k] = "***masked***"
        else:
            masked[k] = str(value)
    return masked
