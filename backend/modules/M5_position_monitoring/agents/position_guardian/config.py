"""Local inference is opt-in. No model or broker secret is included in prompts."""
import os
from dataclasses import dataclass,field


@dataclass(frozen=True)
class Config:
    model: str = field(default_factory=lambda: os.getenv("GUARDIAN_OLLAMA_MODEL","").strip())
    cache_seconds: int = 300
    timeout: int = 30
    approval_seconds: int = 120
