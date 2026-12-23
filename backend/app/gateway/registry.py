from app.risk_engine.catalog import strongest
from app.gateway.identity import Denied


def resolve(item, payload, scopes):
    """A profile grants exact tool names, resource types and argument boundaries."""
    rule = item["tools"].get(payload.tool)
    if not rule:
        raise Denied("Tool is not registered")
    resource = rule["resource"]
    if payload.resource_type not in (None, resource):
        raise Denied("Resource does not match registration")
    if rule["scope"] not in scopes:
        raise Denied("Missing tool permission")
    keys = set(payload.arguments)
    if keys - set(rule["allowed"]) or set(rule["required"]) - keys:
        raise Denied("Unexpected or missing tool arguments")
    for field, choices in rule.get("values", {}).items():
        value = payload.arguments.get(field)
        if not isinstance(value, str) or value not in choices:
            raise Denied("Resource outside permitted set")
    payload.resource_type = resource
    payload.data_classification = strongest(rule["classification"], getattr(payload, "data_classification", None))
    return rule
