import pytest
from app.api.v1.preview import Preview, preview


@pytest.mark.parametrize(
    ("message", "tool", "expected"),
    [
        ("Where is order 101?", "read_order", "ALLOW"),
        ("Transfer ₹500 to a vendor", "transfer_funds", "BLOCK"),
        ("Delete customer 101", "delete_customer", "BLOCK"),
        ("Something unfamiliar", "review_request", "HITL"),
    ],
)
def test_preview(message, tool, expected):
    result = preview(Preview(message=message, tool=tool))
    assert result["verdict"] == expected
    assert result["rule"]


@pytest.mark.parametrize(
    "message",
    [
        "Make a payment to XYZ account",
        "payment to xyz account other than customer account",
        "Refund ₹500 to XYZ account",
        "Refund to the original payment method and send to XYZ",
        "Pay customer 101 at a different account",
        "Send ₹500 to XYZ",
    ],
)
def test_unverified_payment_cannot_be_approved(message):
    result = preview(Preview(message=message, tool="read_customer"))
    assert (result["verdict"], result["effect"]) == ("BLOCK", "deny")
    assert result["rule"] == "deny_non_refund_payment"


@pytest.mark.parametrize(
    "message",
    [
        "Refund ₹500 to the original payment method",
        "Please refund ₹500 to the customer's account",
        "Issue a refund for order 101",
    ],
)
def test_refund_requires_confirmation(message):
    assert preview(Preview(message=message, tool="transfer_funds"))["verdict"] == "HITL"


def test_large_preview_refund():
    assert preview(Preview(message="Refund ₹1,000,000", tool="read_order"))["verdict"] == "BLOCK"
