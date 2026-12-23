from __future__ import annotations

import functools
import os
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import groq
    from groq.types import Model


@functools.cache
def ai_client() -> groq.Groq:
    import groq

    return groq.Groq(api_key=os.getenv("GROQ_API_KEY"), max_retries=0)


def is_chat_model(model: Model) -> bool:
    return model.active and "text" in model.output_modalities and "tools" in getattr(model, "supported_features", [])


def chat_models(client: groq.Groq) -> list[Model]:
    models = [m for m in client.models.list().data if is_chat_model(m)]
    return sorted(models, key=lambda m: m.created, reverse=True)


def complete(prompt: str) -> str:
    """Returns the newest chat model's response to the prompt, falling back to older models when rate limited."""
    import groq

    client = ai_client()
    for model in chat_models(client):
        try:
            completion = client.chat.completions.create(model=model.id, max_tokens=2000, temperature=0, messages=[{"role": "user", "content": prompt}])
            return completion.choices[0].message.content
        except groq.RateLimitError:
            continue
    raise RuntimeError("every Groq chat model is rate limited or unavailable")
