"""Provider error taxonomy. Messages are fixed: never include keys, URLs or bodies."""

MESSAGES: dict[str, str] = {
    "auth_failed": "The provider rejected the API key.",
    "model_not_found": "Model, deployment or endpoint not found.",
    "rate_limited": "Rate limit or quota reached.",
    "bad_request": "The provider rejected the request.",
    "provider_unavailable": "The provider is temporarily unavailable.",
    "timeout": "The provider took too long.",
    "unreachable": "Could not reach the provider.",
    "invalid_response": "Unexpected response from the provider.",
    "blocked_url": "That address is not allowed.",
    "not_configured": "No API key found in the environment for this provider.",
}

BUDGET_REMOTE_S = 20.0
BUDGET_LOCAL_S = 8.0


class ProviderError(Exception):
    def __init__(self, code: str) -> None:
        if code not in MESSAGES:
            raise ValueError(f"unknown provider error code: {code}")
        self.code = code
        self.message = MESSAGES[code]
        super().__init__(self.message)


def code_for_status(status: int) -> str:
    if status in (401, 403):
        return "auth_failed"
    if status == 404:
        return "model_not_found"
    if status == 429:
        return "rate_limited"
    if status >= 500:
        return "provider_unavailable"
    return "bad_request"


def budget_for(is_local: bool) -> float:
    """Total per-scan time budget in seconds."""
    return BUDGET_LOCAL_S if is_local else BUDGET_REMOTE_S
