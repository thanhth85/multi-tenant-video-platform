"""Constant-time secret comparison."""
import hmac


def secret_matches(expected, provided):
    return bool(expected and provided and hmac.compare_digest(expected, provided))
