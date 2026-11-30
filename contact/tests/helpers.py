import base64
import json

from contact import altcha


def altcha_payload(now=None, **overrides):
    """A payload as the ALTCHA widget sends it, for a fresh solved challenge."""
    challenge = altcha.create_challenge(now=now, number=42)
    data = {
        "algorithm": challenge["algorithm"],
        "challenge": challenge["challenge"],
        "number": 42,
        "salt": challenge["salt"],
        "signature": challenge["signature"],
        "took": 12,
    }
    data.update(overrides)
    return base64.b64encode(json.dumps(data).encode()).decode()
