"""Phone-call settings, from the environment. The feature is off unless TWILIO_AUTH_TOKEN and TWILIO_PUBLIC_URL are both set."""
import os
from dataclasses import dataclass, field
from typing import Optional

DEFAULT_VOICE = "Polly.Aditi"  # Amazon Polly's Indian-English voice; Twilio's docs list it for en-IN and hi-IN (checked 2026-12-19)


@dataclass(frozen=True)
class PhoneSettings:
    auth_token: str = field(repr=False)  # signs every Twilio request; never printed or logged
    public_url: str  # where Twilio reaches this app, e.g. https://xxxx.ngrok-free.app (no path)
    voice_en: str = DEFAULT_VOICE
    voice_hi: str = DEFAULT_VOICE

    def __post_init__(self):
        object.__setattr__(self, "public_url", self.public_url.rstrip("/"))

    @classmethod
    def from_env(cls, env=None) -> Optional["PhoneSettings"]:
        """None (feature off) unless both the token and the public URL are set. A URL that is not http(s) stops the start."""
        env = os.environ if env is None else env
        token, url = (env.get("TWILIO_AUTH_TOKEN") or "").strip(), (env.get("TWILIO_PUBLIC_URL") or "").strip()
        if not token or not url:
            return None
        if not url.startswith(("https://", "http://")):
            raise ValueError("TWILIO_PUBLIC_URL must start with https:// (the address Twilio calls, for example an ngrok URL)")
        return cls(token, url.rstrip("/"), (env.get("TWILIO_VOICE_EN") or "").strip() or DEFAULT_VOICE,
                   (env.get("TWILIO_VOICE_HI") or "").strip() or DEFAULT_VOICE)
