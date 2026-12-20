"""Groq SDK wrapper: secure client creation, JSON handling and friendly errors."""
import json
import os
import re

import streamlit as st
from dotenv import load_dotenv

try:
    from groq import Groq
except ImportError:  # handled gracefully in get_client()
    Groq = None

load_dotenv()

# Models are configurable because free-tier availability changes over time.
VISION_MODEL = os.getenv("GROQ_VISION_MODEL", "qwen/qwen3.8-27b")
TEXT_MODEL = os.getenv("GROQ_TEXT_MODEL", "openai/gpt-oss-20b")

STYLIST_SYSTEM_PROMPT = """You are StyleSense, a professional personal stylist and color consultant.
Guidelines:
- Give practical, personalized, realistic recommendations and explain your reasoning.
- Consider the user's preferred aesthetic, occasion, season and budget.
- Treat color and fashion guidelines as helpful suggestions, never universal rules.
- Never make negative judgments about anyone's body or appearance.
- Clearly distinguish visual estimates from confirmed facts.
- Never infer ethnicity, race, religion, health or other sensitive attributes.
- Never claim to determine personality; style answers are only style preferences.
- When asked for JSON, reply with ONE valid JSON object only: no markdown, no commentary.
- Colors must include a 6-digit HEX code such as #1F3A5F."""

_THINK = re.compile(r"<think>.*?</think>", re.S)


class AIUnavailableError(Exception):
    """Raised with a user-friendly message when the AI cannot be used."""


def get_api_key():
    """Read the key from Streamlit secrets first, then environment variables."""
    try:
        key = st.secrets.get("GROQ_API_KEY")
    except Exception:  # no secrets.toml present
        key = None
    return key or os.getenv("GROQ_API_KEY")


def has_api_key():
    return bool(get_api_key())


@st.cache_resource(show_spinner=False)
def _build_client(api_key):
    return Groq(api_key=api_key)


def get_client():
    if Groq is None:
        raise AIUnavailableError("The 'groq' package is missing. Run: pip install -r requirements.txt")
    key = get_api_key()
    if not key:
        raise AIUnavailableError("No Groq API key found. Add GROQ_API_KEY to your .env file or .streamlit/secrets.toml.")
    return _build_client(key)


def _describe(exc):
    """Translate SDK exceptions into short, safe messages (never includes the key)."""
    name = type(exc).__name__
    if name in ("AuthenticationError", "PermissionDeniedError"):
        return "Groq rejected the API key. Please check that it is correct and active."
    if name == "RateLimitError":
        return "Groq rate limit reached (free tier). Please wait a minute and try again."
    if name in ("APIConnectionError", "APITimeoutError"):
        return "Could not reach Groq. Check your internet connection and try again."
    if name == "NotFoundError":
        return "The selected model is not available on your Groq account. Set GROQ_VISION_MODEL / GROQ_TEXT_MODEL to a currently available model."
    if name == "BadRequestError":
        return "Groq could not process this request (the model may not support this input). Try another model or image."
    return "Something went wrong while contacting Groq. Please try again."


def complete(messages, model, json_mode=False, temperature=0.6, max_tokens=3000):
    """Run a chat completion and return the cleaned text."""
    client = get_client()
    kwargs = dict(model=model, messages=messages, temperature=temperature, max_tokens=max_tokens)
    try:
        if json_mode:
            try:
                resp = client.chat.completions.create(response_format={"type": "json_object"}, **kwargs)
            except Exception as exc:
                # Some models reject JSON mode; retry without it and parse manually.
                if type(exc).__name__ == "BadRequestError":
                    resp = client.chat.completions.create(**kwargs)
                else:
                    raise
        else:
            resp = client.chat.completions.create(**kwargs)
    except AIUnavailableError:
        raise
    except Exception as exc:
        raise AIUnavailableError(_describe(exc)) from exc
    return _THINK.sub("", resp.choices[0].message.content or "").strip()


def parse_json(text):
    """Parse a JSON object from model output, tolerating code fences or extra text."""
    cleaned = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    candidates = [cleaned]
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start != -1 and end > start:
        candidates.append(cleaned[start:end + 1])
    for cand in candidates:
        try:
            data = json.loads(cand)
            if isinstance(data, dict):
                return data
        except json.JSONDecodeError:
            continue
    raise ValueError("The AI response was not valid JSON.")


def run_json_task(messages, model, validator, attempts=2, **kwargs):
    """Call the model, parse JSON and validate it; retry on malformed output."""
    last = None
    for _ in range(attempts):
        try:
            return validator(parse_json(complete(messages, model, json_mode=True, **kwargs)))
        except ValueError as exc:
            last = exc
    raise ValueError(str(last) if last else "Invalid AI response.")
