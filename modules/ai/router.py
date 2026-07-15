"""
modules/ai/router.py

Multi-LLM routing factory with automatic fallback chains.

Returns the appropriate AI client and model name for a given task, allowing
different AI providers/models per task for cost and quality optimization.

Tasks:
    "decision"      - Fast model for job relevance checks (high volume, binary)
    "skills"        - Fast model for skill extraction from job descriptions (JSON output)
    "resume"        - High-quality model for resume generation (quality is critical)
    "cover_letter"  - Mid-tier model for cover letter generation
    "browser_agent" - Fast structured-JSON model for DOM planning loops
    "default"       - Falls back to the global single-provider config

Fallback chains:
    Each task in ai_routing can have an optional "fallback" key pointing to
    an alternate provider config. If the primary client fails to make a call,
    get_ai_client_with_fallback() returns the fallback client automatically.

Configuration:
    Set use_ai_routing = True in config/secrets.py to enable task-based routing.
    Configure ai_routing dict with per-task provider settings.
    When use_ai_routing = False (default), all tasks use the single global provider.
"""

from __future__ import annotations

from openai import OpenAI
from modules.helpers import print_lg


def _build_client(url: str, key: str) -> OpenAI:
    """Build an OpenAI-compatible client from url + key."""
    return OpenAI(base_url=url, api_key=key)


def get_ai_client(task: str = "default") -> tuple[OpenAI, str]:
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
        client = _build_client(llm_api_url, llm_api_key)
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

    client = _build_client(url, key)
    client.custom_model_name = model
    client.custom_provider = provider
    return client, model


def get_ai_client_with_fallback(task: str = "default") -> tuple[OpenAI, str, OpenAI | None, str | None]:
    """
    Return primary AND fallback (client, model) for a given task.

    The fallback is read from the optional "fallback" key in the task's
    ai_routing entry. Callers should use the primary client first, and
    switch to the fallback if they get a connection/auth error.

    Returns:
        tuple of (primary_client, primary_model, fallback_client, fallback_model)
        fallback_client and fallback_model are None if no fallback is configured.

    Example:
        client, model, fb_client, fb_model = get_ai_client_with_fallback("resume")
        try:
            response = ai_completion(client, messages)
        except Exception:
            if fb_client:
                response = ai_completion(fb_client, messages)
    """
    import config.secrets as secrets

    primary_client, primary_model = get_ai_client(task)

    # Check for a fallback config in the routing table
    ai_routing = getattr(secrets, "ai_routing", {})
    task_config = ai_routing.get(task, {})
    fallback_config = task_config.get("fallback")

    if not fallback_config:
        return primary_client, primary_model, None, None

    try:
        llm_api_url = getattr(secrets, "llm_api_url", "")
        llm_api_key = getattr(secrets, "llm_api_key", "")
        llm_model   = getattr(secrets, "llm_model",   "")

        fb_url   = fallback_config.get("url",   llm_api_url)
        fb_key   = fallback_config.get("key",   llm_api_key)
        fb_model = fallback_config.get("model", llm_model)
        fb_provider = fallback_config.get("provider", "openai")

        fallback_client = _build_client(fb_url, fb_key)
        fallback_client.custom_model_name = fb_model
        fallback_client.custom_provider = fb_provider

        print_lg(
            f"[AI Router] Task='{task}' fallback configured \u2192 "
            f"provider='{fb_provider}' | model='{fb_model}'"
        )
        return primary_client, primary_model, fallback_client, fb_model

    except Exception as e:
        print_lg(f"[AI Router] Warning: could not build fallback client for '{task}': {e}")
        return primary_client, primary_model, None, None


def ai_completion_with_fallback(
    task: str,
    messages: list,
    stream: bool = False,
    **kwargs,
) -> str | None:
    """
    Make an AI completion call with automatic fallback on failure.

    Tries the primary client for the task. If it fails (any exception),
    automatically retries with the fallback client if one is configured.

    Args:
        task:     Task name (e.g. "resume", "decision").
        messages: OpenAI-style messages list.
        stream:   Whether to stream the response.
        **kwargs: Additional args passed to ai_completion.

    Returns:
        The response string, or None on total failure.
    """
    from modules.ai.openaiConnections import ai_completion

    primary, p_model, fallback, f_model = get_ai_client_with_fallback(task)

    # Try primary
    try:
        result = ai_completion(primary, messages, stream=stream, **kwargs)
        if result is not None:
            return result
    except Exception as e:
        print_lg(f"[AI Router] Primary client for '{task}' failed: {e}")

    # Try fallback
    if fallback:
        print_lg(f"[AI Router] Switching to fallback for '{task}' (model: {f_model})")
        try:
            result = ai_completion(fallback, messages, stream=stream, **kwargs)
            return result
        except Exception as e:
            print_lg(f"[AI Router] Fallback client for '{task}' also failed: {e}")

    return None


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
