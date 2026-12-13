"""Small helpers shared by the panel API."""


def public_identity(identity: dict) -> dict:
    """Return only what the panel needs to know about the signed-in account."""
    return {
        "email": identity.get("email", ""),
        "name": identity.get("name", ""),
        "role": identity.get("role", ""),
    }
