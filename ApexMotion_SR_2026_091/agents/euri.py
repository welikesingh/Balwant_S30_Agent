"""EURI chat model (OpenAI-compatible). Secrets are read at the transport boundary only."""
import os

VERSION = "euri-adapter-2.0"
APPROVED_URL = "https://api.euron.one/api/v1/euri"
PARAMETERS = {"temperature": 0, "max_tokens": 1000}  # LLD: 4 calls x 1,000 = 4,000 output tokens
TIMEOUT_SECONDS = 20


def build_model():
    base_url = os.getenv("EURI_BASE_URL", APPROVED_URL).rstrip("/")
    # Restrict where the key is sent. Change this allowlist only after review.
    if base_url != APPROVED_URL:
        raise ValueError("Unapproved EURI endpoint")
    key = os.environ.get("EURI_API_KEY")
    if not key:
        raise ValueError("Set EURI_API_KEY in .env")
    import httpx
    from langchain_openai import ChatOpenAI
    return ChatOpenAI(model=os.getenv("EURI_MODEL", "gpt-4.1-mini"), base_url=base_url, api_key=key,
                      max_retries=0, timeout=TIMEOUT_SECONDS,
                      http_client=httpx.Client(follow_redirects=False, timeout=TIMEOUT_SECONDS), **PARAMETERS)
