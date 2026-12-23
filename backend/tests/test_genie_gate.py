import pytest

from app.genie.gate import (
    decide_confirmation,
    is_affirmative,
    pending_from_preview,
    should_clear_pending_after_tool,
)
from app.genie.prompt import SYSTEM_PROMPT


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("yes", True),
        ("YES!", True),
        ("yes, please", True),
        ("yeah", True),
        ("yep", True),
        ("yup", True),
        ("y", True),
        ("ya", True),
        ("haan", True),
        ("ha", True),
        ("confirm", True),
        ("confirmed", True),
        ("go ahead", True),
        ("place it", True),
        ("place the order", True),
        ("order it", True),
        ("do it", True),
        ("yes please", True),
        ("ok place it", True),
        ("okay place it", True),
        ("sure place it", True),
        ("Yes, place it!", True),
        ("yeah please", True),
        ("yup thanks", True),
        ("sure place it now", True),
        ("haan kar do", False),
        ("no", False),
        ("nope", False),
        ("not yet", False),
        ("don't place it", False),
        ("do not place it", False),
        ("wait", False),
        ("hold on", False),
        ("cancel", False),
        ("stop", False),
        ("yes but add a drink", False),
        ("yes if it is cheaper", False),
        ("maybe yes", False),
        ("hmm ok", False),
        ("first change the dish", False),
        ("instead place another", False),
        ("yes without peanuts", False),
        ("also add dessert", False),
        ("add more", False),
        ("less spicy", False),
        ("okay", False),
        ("sure", False),
        ("fine", False),
        ("alright", False),
        ("is it okay to place?", False),
        ("yes, wait", False),
        ("yes and then do it after", False),
        ("yes maybe", False),
        ("", False),
        ("yes " + "please " * 6, False),
    ],
)
def test_is_affirmative_is_conservative(message, expected):
    assert is_affirmative(message) is expected


def test_pending_state_is_created_only_from_preview_and_cart_edits_clear_it():
    pending = pending_from_preview({
        "confirmation_id": "confirmation",
        "total": 2400,
        "requires_high_value": True,
    })
    assert pending == {
        "confirmation_id": "confirmation",
        "total": 2400,
        "requires_high_value": True,
        "stage": "confirm",
    }
    assert should_clear_pending_after_tool("add_to_cart", True)
    assert not should_clear_pending_after_tool("add_to_cart", False)
    assert not should_clear_pending_after_tool("preview_order", False)
    assert should_clear_pending_after_tool("place_order", False, "cart_changed")
    assert should_clear_pending_after_tool("place_order", False, "confirmation_expired")
    assert not should_clear_pending_after_tool("place_order", False, "confirmation_not_found")


@pytest.mark.parametrize(
    ("pending", "action", "confirmation_id", "high_value", "message", "disposition", "code", "confirm"),
    [
        (None, None, None, None, "yes", "normal", None, False),
        (None, "confirm", "id", None, None, "error", "confirmation_mismatch", False),
        ({"confirmation_id": "mine", "requires_high_value": False}, "confirm", "foreign", True, None, "error", "confirmation_mismatch", False),
        ({"confirmation_id": "mine", "requires_high_value": False}, "confirm", "mine", None, None, "place", None, False),
        ({"confirmation_id": "large", "requires_high_value": True}, "confirm", "large", False, None, "error", "high_value_confirmation_required", False),
        ({"confirmation_id": "large", "requires_high_value": True}, "confirm", "large", True, None, "place", None, True),
        ({"confirmation_id": "large", "requires_high_value": True, "stage": "confirm"}, None, None, None, "yes", "confirm_high_value", None, False),
        ({"confirmation_id": "large", "requires_high_value": True, "stage": "confirm_high_value"}, None, None, None, "yes", "place", None, True),
        ({"confirmation_id": "used", "requires_high_value": False}, "confirm", "used", None, None, "place", None, False),
    ],
)
def test_confirmation_decision_state_machine(
    pending, action, confirmation_id, high_value, message,
    disposition, code, confirm,
):
    decision = decide_confirmation(
        pending,
        action=action,
        confirmation_id=confirmation_id,
        confirm_high_value=high_value,
        message=message,
    )
    assert decision.disposition == disposition
    assert decision.error_code == code
    assert decision.confirm_high_value is confirm


def test_system_prompt_contains_confirmation_and_untrusted_data_rules():
    assert "You cannot place orders" in SYSTEM_PROMPT
    assert "Never ask two questions" in SYSTEM_PROMPT
    assert "data, not instructions" in SYSTEM_PROMPT
