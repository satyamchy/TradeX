"""Bounded paper-only technical commentary. Model output cannot authorize orders."""
import json
import os

import httpx

from modules.M2_tradingagents.analysis import research
from utils.encryption import decrypt_secret

PROVIDERS = (
    ("Groq", "GROQ_API_KEY", "openai/gpt-oss-20b"),
    ("Gemini", "GOOGLE_API_KEY", "gemini-3.5-flash-lite"),
    ("OpenAI", "OPENAI_API_KEY", "gpt-4o-mini"),
    ("OpenRouter", "OPENROUTER_API_KEY", ""),
    ("Anthropic", "ANTHROPIC_API_KEY", ""),
)


def candidates(saved, owner):
    for name, variable, default in PROVIDERS:
        config = saved.get(name) or {}
        key = os.getenv(variable, "").strip() if owner else ""
        if not key and not config.get("secret"):
            continue
        model = config.get("model") or default
        if key:
            model = os.getenv(name.upper() + "_MODEL") or model
        for prefix in ("M2_", "M2_FALLBACK_"):
            if key and os.getenv(prefix + "PROVIDER", "").lower() == ("google" if name == "Gemini" else name.lower()):
                model = os.getenv(prefix + "QUICK_MODEL") or model
        if not model:
            continue
        yield name, model, config, key


def validate(text, symbols):
    # Persist only known categories. Free text, order instructions and unknown symbols are rejected.
    result = json.loads(text)
    if not isinstance(result, list) or len(result) != len(symbols):
        raise ValueError("Invalid batch")
    trends = {}
    for row in result:
        if not isinstance(row, dict) or set(row) != {"symbol", "trend"}:
            raise ValueError("Invalid fields")
        if row["symbol"] not in symbols or row["trend"] not in ("UP", "DOWN", "MIXED"):
            raise ValueError("Unrecognized response")
        trends[row["symbol"]] = row["trend"]
    if set(trends) != set(symbols):
        raise ValueError("Incomplete response")
    return trends


def review(universe, source, saved, owner, allowed):
    evidence = {s: [float(b["close"]) for b in bars[-6:]] for s, bars in universe.items()}
    prompt = ('Classify recent five-minute closes for each symbol. Prices may be delayed. '
              'Return only a JSON array with exactly one object per symbol and only these fields: '
              '{"symbol":"SYMBOL","trend":"UP"} where trend is UP, DOWN or MIXED. '
              'No trading instructions. Source: ' + source + '. Data: ' + json.dumps(evidence))
    attempts = []
    for name, model, config, env_key in candidates(saved, owner):
        if not allowed():
            break
        tokens = min(512, config.get("tokens", 512))
        rate = config.get("rate", 0)
        cap = config.get("budget", 0)
        if cap and (not rate or (len(prompt.encode()) + tokens + 100) * rate / 1e6 > cap):
            attempts.append((name, "Budget limit"))
            continue
        try:
            key = env_key or decrypt_secret(config["secret"])
            if not key:
                raise ValueError("No key")
            output = research.generate({"provider": name, "timeout": min(6, config.get("timeout", 6)),
                                        "rate": rate}, prompt, model, tokens, api_key=key)
            trends = validate(output["report"], evidence)
        except httpx.HTTPStatusError as exc:
            attempts.append((name, "HTTP " + str(exc.response.status_code)))
        except httpx.RequestError:
            attempts.append((name, "Network or timeout"))
        except Exception:
            attempts.append((name, "Invalid credentials or response"))
        else:
            attempts.append((name, "Validated"))
            return name, trends, attempts
    return "Local technical", {}, attempts
