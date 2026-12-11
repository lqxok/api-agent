"""DeepSeek Chat Completions configuration for native tool calls."""

from langchain_openai import ChatOpenAI

from api_agent.config import Settings


def deepseek_model(settings: Settings) -> ChatOpenAI:
    """Create a bounded non-thinking client using explicit DeepSeek credentials."""
    key = settings.deepseek_api_key
    if key is None or not key.get_secret_value().strip():
        raise ValueError("Set DEEPSEEK_API_KEY before connecting to DeepSeek.")
    model = (settings.deepseek_model or "").strip()
    if not model:
        raise ValueError("Set DEEPSEEK_MODEL before connecting to DeepSeek.")
    return ChatOpenAI(
        api_key=key,
        base_url=str(settings.deepseek_base_url),
        model=model,
        use_responses_api=False,
        use_previous_response_id=False,
        # ChatOpenAI rewrites its max_tokens argument to max_completion_tokens.
        extra_body={"thinking": {"type": "disabled"}, "max_tokens": 512},
        timeout=30.0,
        max_retries=0,
    )
