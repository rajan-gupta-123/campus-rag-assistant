import os

from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()


def query_llm(user_query: str) -> str:
    if not user_query.strip():
        raise ValueError("Search query must not be empty")

    client = genai.Client()
    response = client.models.generate_content(
        model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"),
        contents=f"User query: {user_query}",
        config=types.GenerateContentConfig(
            system_instruction="""Rewrite the user's input as a concise, standalone search query.
Preserve the user's intent, named entities, dates, and constraints. Do not answer the
question, add facts, or broaden the request. Return only the rewritten query, without
quotes or explanation.""",
        ),
    )
    if not response.text:
        raise RuntimeError("The language model returned an empty response")
    return response.text.strip()
