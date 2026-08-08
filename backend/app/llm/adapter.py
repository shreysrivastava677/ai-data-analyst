from google import genai
from google.genai import types
from app.core.config import settings
import json
import time

_client = None


def _get_client():
    global _client
    if _client is None:
        raw_key = (settings.GEMINI_API_KEY or settings.GOOGLE_API_KEY or "").strip()
        _client = genai.Client(api_key=raw_key) if raw_key else genai.Client()
    return _client


def generate_structured_response(messages: list, response_format: type) -> any:
    client = _get_client()
    system_msg = next((m["content"] for m in messages if m["role"] == "system"), "")

    # Keep the most recent conversation turns so follow-up questions resolve
    # against the previous answer. The old implementation selected the first
    # user message, causing every question after the first one to be planned as
    # though the user had repeated their original question.
    conversation = [m for m in messages if m.get("role") != "system"][-12:]
    conversation_text = "\n".join(
        f"{m.get('role', 'user').capitalize()}: {m.get('content', '')}"
        for m in conversation
    )

    schema_str = json.dumps(response_format.model_json_schema(), indent=2)

    prompt = (
        f"System Instructions:\n{system_msg}\n\n"
        "You MUST respond with ONLY valid JSON that strictly matches this "
        f"JSON Schema:\n{schema_str}\n\n"
        f"Conversation (the final User message is the current question):\n{conversation_text}"
    )

    # Retry up to 3 times for rate limit errors
    last_error = None
    for attempt in range(3):
        try:
            response = client.models.generate_content(
                model=settings.LLM_MODEL,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=response_format,
                    temperature=0.0,
                ),
            )

            text = response.text.strip()
            if text.startswith("```json"):
                text = text[7:]
            if text.startswith("```"):
                text = text[3:]
            if text.endswith("```"):
                text = text[:-3]

            return response_format.model_validate_json(text.strip())
        except Exception as e:
            last_error = e
            error_str = str(e)
            if "429" in error_str or "RESOURCE_EXHAUSTED" in error_str:
                wait_time = (attempt + 1) * 3
                time.sleep(wait_time)
                continue
            else:
                raise

    if last_error:
        error_str = str(last_error)
        if "429" in error_str or "RESOURCE_EXHAUSTED" in error_str:
            raise RuntimeError(
                "Google Gemini API Quota Exceeded. Please check your Google AI Studio quota or cloud billing."
            )
        if (
            "API_KEY_INVALID" in error_str
            or "UNAUTHENTICATED" in error_str
            or "API key not valid" in error_str
        ):
            raise RuntimeError(
                "Invalid Gemini API Key. Please verify your API key in Google AI Studio and update GOOGLE_API_KEY in your .env file."
            )
        raise last_error
    raise RuntimeError("Failed to generate response.")
