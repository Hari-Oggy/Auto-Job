"""
modules/ai/router.py

Multi-LLM routing factory.

Returns the appropriate AI client and model name for a given task, allowing
different AI providers/models per task for cost and quality optimization.

Tasks:
    "decision"      - Fast model for job relevance checks (high volume, binary)
    "skills"        - Fast model for skill extraction from job descriptions (JSON output)
    "resume"        - High-quality model for resume generation (quality is critical)
    "cover_letter"  - Mid-tier model for cover letter generation
    "browser_agent" - Fast structured-JSON model for DOM planning loops
    "default"       - Falls back to the global single-provider config

Configuration:
    Set use_ai_routing = True in config/secrets.py to enable task-based routing.
    Configure ai_routing dict with per-task provider settings.
    When use_ai_routing = False (default), all tasks use the single global provider.
"""

from openai import OpenAI
from modules.helpers import print_lg


def get_ai_client(task: str = "default") -> tuple:
    """
    Return an (OpenAI-compatible client, model_name) tuple for the given task.

    When use_ai_routing=True, reads task-specific settings from ai_routing dict
    in config/secrets.py. Falls back gracefully to the global provider if the
    task key is missing or if use_ai_routing=False.

    Args:
        task: One of "decision", "skills", "resume", "cover_letter",
              "browser_agent", "default".

    Returns:
        tuple[OpenAI, str]: (client, model_name) where model_name is the
                            model string to use for API calls.

    Raises:
        ValueError: If use_AI is False in config/secrets.py.
    """
    import config.secrets as secrets
    
    use_AI = getattr(secrets, "use_AI", False)
    use_ai_routing = getattr(secrets, "use_ai_routing", False)
    ai_routing = getattr(secrets, "ai_routing", {})
    llm_api_url = getattr(secrets, "llm_api_url", "")
    llm_api_key = getattr(secrets, "llm_api_key", "")
    llm_model = getattr(secrets, "llm_model", "")

    if not use_AI:
        raise ValueError(
            "AI is disabled. Set use_AI = True in config/secrets.py to use the browser agent."
        )

    # If routing is disabled or task not in routing table, use global defaults
    if not use_ai_routing or task not in ai_routing:
        if use_ai_routing and task not in ("default",):
            print_lg(
                f"[AI Router] Task '{task}' not found in ai_routing dict. "
                f"Using global default provider."
            )
        client = OpenAI(base_url=llm_api_url, api_key=llm_api_key)
        return client, llm_model

    # Use task-specific routing config
    config = ai_routing[task]
    url = config.get("url", llm_api_url)
    key = config.get("key", llm_api_key)
    model = config.get("model", llm_model)
    provider = config.get("provider", "openai")

    print_lg(
        f"[AI Router] Task='{task}' \u2192 provider='{provider}' | model='{model}'"
    )

    client = OpenAI(base_url=url, api_key=key)
    client.custom_model_name = model
    client.custom_provider = provider
    return client, model


def get_client_for_task(task: str = "default") -> OpenAI:
    """
    Convenience wrapper — returns only the client (not the model name).

    Use when you just need the client and the called function reads the
    model name from global config directly (legacy functions).

    Args:
        task: Task identifier string.

    Returns:
        OpenAI: Configured OpenAI-compatible client.
    """
    client, _ = get_ai_client(task)
    return client
