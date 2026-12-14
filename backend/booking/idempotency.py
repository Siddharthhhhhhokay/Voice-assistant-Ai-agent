"""Hashes used for idempotency and for binding a confirmation to a proposal."""
import hashlib
import json


def _digest(payload: dict) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def proposal_hash(restaurant_id, date, time, party_size, customer_name, email) -> str:
    """Identifies exactly what the user was shown and agreed to."""
    return _digest(
        {
            "r": restaurant_id,
            "d": date,
            "t": time,
            "p": int(party_size),
            "n": str(customer_name).strip().lower(),
            "e": str(email).strip().lower(),
        }
    )[:32]


def idempotency_key(scope: str, proposal: str) -> str:
    """Same scope (session) and same proposal always give the same key."""
    return "idem_" + _digest({"s": scope, "p": proposal})[:32]
