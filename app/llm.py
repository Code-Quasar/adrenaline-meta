import httpx

from app.config import settings


def generate_reply(text: str) -> str | None:
    """Ask the LLM to answer a customer message. None means send no reply."""
    if not (settings.llm_api_url and settings.llm_api_key and settings.llm_model):
        return None
    try:
        response = httpx.post(
            settings.llm_api_url,
            headers={"Authorization": f"Bearer {settings.llm_api_key}"},
            json={
                "model": settings.llm_model,
                "messages": [{"role": "user", "content": text}],
            },
            timeout=30,
        )
        response.raise_for_status()
        reply = response.json()["choices"][0]["message"]["content"]
        return reply.strip() or None
    except httpx.HTTPStatusError as error:
        print(
            f"LLM request failed: {error.response.status_code} {error.response.text}",
            flush=True,
        )
    except (httpx.HTTPError, httpx.InvalidURL) as error:
        print(f"LLM request failed: {type(error).__name__}", flush=True)
    except (ValueError, LookupError, TypeError, AttributeError):
        print("LLM request failed: unexpected response format", flush=True)
    return None
