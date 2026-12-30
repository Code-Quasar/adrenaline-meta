import httpx2
from openai import APIError, APIStatusError, OpenAI

from app.core.config import settings

# The server's default is the whole context window, which leaves no room for the prompt.
MAX_REPLY_TOKENS = 4096


def generate_reply(messages: list[dict], system_prompt: str) -> str | None:
    """Ask the LLM for the next reply to a discussion. None means send no reply."""
    if not (settings.llm_api_url and settings.llm_api_key and settings.llm_model):
        return None
    try:
        client = OpenAI(
            base_url=settings.llm_api_url,
            api_key=settings.llm_api_key,
            timeout=60,
            max_retries=0,
        )
        with client:
            completion = client.chat.completions.create(
                model=settings.llm_model,
                messages=[{"role": "system", "content": system_prompt}, *messages],
                max_tokens=MAX_REPLY_TOKENS,
            )
        reply = completion.choices[0].message.content
        return reply.strip() or None
    except APIStatusError as error:
        print(
            f"LLM request failed: {error.status_code} {error.response.text}",
            flush=True,
        )
    except (APIError, httpx2.InvalidURL) as error:
        print(f"LLM request failed: {type(error).__name__}", flush=True)
    except (ValueError, LookupError, TypeError, AttributeError):
        print("LLM request failed: unexpected response format", flush=True)
    return None
