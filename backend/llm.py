"""
Shared LLM clients. All agents import from here — never write raw httpx calls in agent files.
To swap a model or rotate a key, change it once here.

Retry policy: all calls retry up to 3× on transient errors (429, 5xx, network timeouts)
with exponential backoff (2s → 4s → 8s). Non-retryable errors (400, 401, 403) raise immediately.
"""
import os
import httpx
from fastapi import HTTPException
from tenacity import (
    retry,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential,
)

K2_API_URL = "https://api.k2think.ai/v1/chat/completions"
K2_MODEL = "MBZUAI-IFM/K2-Think-v2"

GEMINI_MODEL = "gemini-2.5-flash"
GEMINI_API_URL = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"


def _is_transient(exc: Exception) -> bool:
    """True for errors worth retrying: rate limits, server errors, network drops."""
    if isinstance(exc, HTTPException):
        return exc.status_code in (429, 500, 502, 503, 504)
    return isinstance(exc, (httpx.TimeoutException, httpx.NetworkError, httpx.ConnectError))


@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=2, max=10),
    retry=retry_if_exception(_is_transient),
    reraise=True,
)
async def call_k2(prompt: str) -> str:
    """
    Call K2-Think-v2. Strips the <think>...</think> reasoning block and returns
    only the final answer. Retries up to 3× on transient errors.
    """
    payload = {
        "model": K2_MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "stream": False,
    }
    headers = {
        "Authorization": f"Bearer {os.getenv('K2_API_KEY')}",
        "Content-Type": "application/json",
    }

    async with httpx.AsyncClient(timeout=90) as client:
        response = await client.post(K2_API_URL, json=payload, headers=headers)

    if response.status_code != 200:
        raise HTTPException(status_code=response.status_code, detail=f"K2 API error: {response.text}")

    content = response.json()["choices"][0]["message"]["content"]

    # Strip reasoning block — K2 returns "{thinking}\n</think>\n{answer}"
    if "</think>" in content:
        content = content.split("</think>", 1)[1]

    return content.strip()


@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=2, max=10),
    retry=retry_if_exception(_is_transient),
    reraise=True,
)
async def call_gemini(prompt: str) -> str:
    """
    Call Gemini 2.5 Flash via REST. Retries up to 3× on transient errors.
    Use this for free-form generation (Agent 4 sections, etc.).
    For structured JSON output prefer the google-genai SDK with response_schema.
    """
    url = f"{GEMINI_API_URL}?key={os.getenv('GEMINI_API_KEY')}"
    payload = {
        "contents": [{"parts": [{"text": prompt}]}]
    }

    async with httpx.AsyncClient(timeout=90) as client:
        response = await client.post(url, json=payload)

    if response.status_code != 200:
        raise HTTPException(status_code=response.status_code, detail=f"Gemini API error: {response.text}")

    return response.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
