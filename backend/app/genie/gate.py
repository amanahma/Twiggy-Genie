from dataclasses import dataclass
import re
import unicodedata
from typing import Literal


_AFFIRMATIVE_PREFIXES = (
    "yes please",
    "ok place it",
    "okay place it",
    "sure place it",
    "place the order",
    "go ahead",
    "place it",
    "order it",
    "do it",
    "confirmed",
    "confirm",
    "yeah",
    "yep",
    "yup",
    "haan",
    "yes",
    "ya",
    "ha",
    "y",
)
_NEGATIVE_WORDS = {
    "no", "nope", "not", "dont", "wait", "hold", "cancel", "stop",
    "but", "if", "maybe", "first", "hmm", "change", "instead", "except", "and", "then",
    "without", "also", "add", "more", "less",
}
_NEGATIVE_PHRASES = {"kar do"}


@dataclass(frozen=True)
class ConfirmationDecision:
    disposition: Literal["normal", "place", "confirm_high_value", "error"]
    error_code: str | None = None
    confirm_high_value: bool = False


def _normalized_words(value: str) -> list[str]:
    words = []
    current = []
    for char in value.lower():
        category = unicodedata.category(char)
        if category[0] in {"P", "S"}:
            if char in {"'", "’"}:
                continue
            if current:
                words.append("".join(current))
                current = []
            continue
        if char.isalnum():
            current.append(char)
        elif current:
            words.append("".join(current))
            current = []
    if current:
        words.append("".join(current))
    return words


def is_affirmative(value: str | None) -> bool:
    if not value:
        return False
    words = _normalized_words(value)
    if not words or len(words) > 6:
        return False
    for phrase in ("do not",):
        phrase_words = phrase.split()
        if any(words[index:index + len(phrase_words)] == phrase_words for index in range(len(words))):
            return False
    if any(word in _NEGATIVE_WORDS for word in words):
        return False
    if any(
        words[index:index + len(phrase.split())] == phrase.split()
        for phrase in _NEGATIVE_PHRASES
        for index in range(len(words))
    ):
        return False
    return any(
        words[:len(prefix.split())] == prefix.split()
        for prefix in _AFFIRMATIVE_PREFIXES
    )


def pending_from_preview(preview: dict) -> dict:
    return {
        "confirmation_id": preview["confirmation_id"],
        "total": preview["total"],
        "requires_high_value": preview["requires_high_value"],
        "stage": "confirm",
    }


def decide_confirmation(
    pending: dict | None,
    *,
    action: str | None,
    confirmation_id: str | None,
    confirm_high_value: bool | None,
    message: str | None,
) -> ConfirmationDecision:
    if action == "confirm":
        if not pending or confirmation_id != pending.get("confirmation_id"):
            return ConfirmationDecision("error", "confirmation_mismatch")
        if pending.get("requires_high_value") and confirm_high_value is not True:
            return ConfirmationDecision("error", "high_value_confirmation_required")
        return ConfirmationDecision("place", confirm_high_value=confirm_high_value is True)

    if not pending or not is_affirmative(message):
        return ConfirmationDecision("normal")
    if pending.get("requires_high_value") and pending.get("stage") == "confirm":
        return ConfirmationDecision("confirm_high_value")
    return ConfirmationDecision(
        "place",
        confirm_high_value=pending.get("stage") == "confirm_high_value",
    )


def should_clear_pending_after_tool(name: str, ok: bool, error_code: str | None = None) -> bool:
    return (name == "add_to_cart" and ok) or error_code in {
        "confirmation_used",
        "confirmation_expired",
        "confirmation_invalidated",
        "cart_changed",
    }
