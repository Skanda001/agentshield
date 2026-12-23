"""Only server-maintained, exact identifiers grant known tool semantics."""

TOOLS = {
    "read_public": ("read", "public"),
    "update_customer": ("update", "customer"),
    "read_credential": ("read", "credential"),
    "wire_funds_offshore": ("wire", "payment"),
    "read_order": ("read", "order"),
    "get_customer_orders": ("read", "customer"),
    "lookup_order": ("read", "order"),
    "get_customer": ("read", "customer"),
    "read_customer": ("read", "customer"),
    "list_customers": ("list", "customer"),
    "delete_customer": ("delete", "customer"),
    "remove_user": ("delete", "customer"),
    "send_email": ("send", "email"),
    "issue_refund": ("refund", "payment"),
    "refund": ("refund", "payment"),
    "refund_order": ("refund", "payment"),
    "transfer_funds": ("transfer", "payment"),
    "wire_external_payment": ("wire", "payment"),
}
LEVELS = ("public", "internal", "confidential", "restricted")


def strongest(*labels):
    values = [label.strip().lower() for label in labels if label]
    return max((v for v in values if v in LEVELS), key=LEVELS.index, default="public")
