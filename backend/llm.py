"""
Shared LLM clients. All agents import from here — never write raw httpx calls in agent files.
To swap a model or rotate a key, change it once here.
"""
import os
import httpx
from fastapi import HTTPException

K2_API_URL = "https://api.k2think.ai/v1/chat/completions"
K2_MODEL = "MBZUAI-IFM/K2-Think-v2"

GEMINI_MODEL = "gemini-2.5-flash"
GEMINI_API_URL = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"


async def call_k2(prompt: str) -> str:
    """
    Call K2-Think-v2. Strips the reasoning block before </think> and returns
    only the final answer — callers always get clean output.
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


async def call_gemini(prompt: str) -> str:
    """
    Call Gemini 2.5 Flash. Returns the response text directly.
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
