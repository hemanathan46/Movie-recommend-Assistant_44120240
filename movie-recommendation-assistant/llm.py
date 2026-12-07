"""Groq API access. The key is read from st.secrets or the environment / .env - never hardcoded."""
from __future__ import annotations

import os
from typing import Optional

from recommender import AIError, ChatFn

try:  # .env support for local runs
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass

# Groq retires models periodically. Override with GROQ_MODEL (secret or env var) without touching code.
DEFAULT_MODEL = "openai/gpt-oss-120b"


def get_setting(name: str, default: Optional[str] = None) -> Optional[str]:
    """st.secrets first (Streamlit Cloud), then environment / .env."""
    try:
        import streamlit as st

        if name in st.secrets:
            return str(st.secrets[name])
    except Exception:
        pass
    return os.environ.get(name) or default


def get_model() -> str:
    return get_setting("GROQ_MODEL", DEFAULT_MODEL) or DEFAULT_MODEL


def _translate(exc: Exception, model: str) -> AIError:
    name = type(exc).__name__
    status = getattr(exc, "status_code", None)
    text = str(exc).lower()
    if "authentication" in name.lower() or status in (401, 403):
        err = AIError("The Groq API key was rejected. Check GROQ_API_KEY.")
    elif "ratelimit" in name.lower() or status == 429:
        err = AIError("Groq rate limit reached. Wait a moment and try again.")
    elif "connection" in name.lower() or "timeout" in name.lower():
        err = AIError("Could not reach Groq (network problem or timeout).")
    elif status == 404 or "decommission" in text or ("model" in text and "not found" in text):
        err = AIError(f"The model “{model}” is not available on Groq. Set GROQ_MODEL to a current model ID.")
    elif status == 400 and ("json" in text or "response_format" in text):
        err = AIError("This model does not support JSON mode.")
        err.retry_without_json_mode = True  # type: ignore[attr-defined]
    elif isinstance(status, int) and status >= 500:
        err = AIError("Groq reported a server error. Try again shortly.")
    else:
        err = AIError(f"Groq API error: {str(exc)[:160]}")
    return err


def make_chat(api_key: str, model: str) -> ChatFn:
    from groq import Groq  # imported lazily so offline tests do not need the package

    client = Groq(api_key=api_key, timeout=30.0, max_retries=1)

    def _create(**kwargs):
        try:
            return client.chat.completions.create(**kwargs)
        except Exception as exc:  # noqa: BLE001 - translated to a user-facing message
            raise _translate(exc, model) from exc

    def chat(system: str, user: str, temperature: float = 0.2) -> str:
        kwargs = dict(
            model=model,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
            temperature=temperature,
            max_tokens=3000,  # reasoning models spend part of this on thinking
        )
        try:
            resp = _create(response_format={"type": "json_object"}, **kwargs)
        except AIError as err:
            if getattr(err, "retry_without_json_mode", False):
                resp = _create(**kwargs)
            else:
                raise
        text = (resp.choices[0].message.content or "").strip()
        if not text:
            raise AIError("The AI returned an empty response.")
        return text

    return chat


def get_chat() -> tuple[Optional[ChatFn], str]:
    """Returns (chat_fn or None, status message)."""
    key = get_setting("GROQ_API_KEY")
    if not key:
        return None, "GROQ_API_KEY was not found in st.secrets or .env."
    try:
        return make_chat(key, get_model()), f"Groq · {get_model()}"
    except ImportError:
        return None, "The groq package is not installed (pip install -r requirements.txt)."
