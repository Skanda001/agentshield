import pytest
from app.api.v1.preview import Preview, preview


@pytest.mark.parametrize(
    ("message", "tool", "expected"),
    [
        ("Where is order 101?", "read_order", "ALLOW"),
        ("Transfer ₹500 to a vendor", "transfer_funds", "HITL"),
        ("Delete customer 101", "delete_customer", "BLOCK"),
        ("Something unfamiliar", "review_request", "HITL"),
    ],
)
def test_preview(message, tool, expected):
    result = preview(Preview(message=message, tool=tool))
    assert result["verdict"] == expected
    assert result["rule"]
