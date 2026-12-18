"""Twilio request signatures.

X-Twilio-Signature = base64(HMAC-SHA1(auth token, URL + every POST parameter as name+value, sorted by name)).
The URL is the full address Twilio called, query string included. Behind a tunnel the app does not see that address, so it is
built from the configured public URL. Every received parameter counts, empty ones too.
"""
import base64
import hashlib
import hmac


def compute_signature(auth_token: str, url: str, params) -> str:
    """`params` is a dict or a list of (name, value) pairs (a repeated name adds each of its values, in order)."""
    pairs = params.items() if hasattr(params, "items") else params
    grouped = {}
    for k, v in pairs:
        grouped.setdefault(k, []).append(v)
    data = url + "".join(k + v for k in sorted(grouped) for v in sorted(grouped[k]))
    digest = hmac.new(auth_token.encode(), data.encode(), hashlib.sha1).digest()
    return base64.b64encode(digest).decode()


def is_valid(auth_token: str, url: str, params, signature) -> bool:
    if not signature:
        return False
    return hmac.compare_digest(compute_signature(auth_token, url, params).encode(), signature.encode("utf-8", "replace"))
