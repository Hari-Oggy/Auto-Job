"""
Core agent loop — orchestrates page analysis, AI planning, and action execution.
"""

import json
import os
import re
import time

from modules.helpers import print_lg
from modules.browser_agent.prompts import AGENT_SYSTEM_PROMPT
from modules.browser_agent.action_executor import ActionExecutor
from modules.captcha_solver import handle_captcha_if_present


def _ai_complete(ai_client, conversation: list, stream: bool = False) -> str:
    """
    Call AI completion, routing through the AI router if available.
    Falls back to openaiConnections.ai_completion for legacy compatibility.
    """
    try:
        try:
            from modules.ai.router import ai_completion_with_fallback
            res = ai_completion_with_fallback("browser_agent", conversation, stream=stream)
            if res is not None:
                return res
        except Exception:
            pass
        from modules.ai.openaiConnections import ai_completion
        return ai_completion(ai_client, conversation, stream=stream)
    except Exception as e:
        raise RuntimeError(f"AI completion failed: {e}") from e


# ------------------------------------------------------------------
# Helpers
# ------------------------------------------------------------------

def _load_analyze_js() -> str:
    """Load the page-analysis JavaScript from disk."""
    js_path = os.path.join(
        os.path.dirname(__file__), "analyze_page.js"
    )
    with open(js_path, "r", encoding="utf-8") as f:
        return f.read()


def _strip_markdown_fences(text: str) -> str:
    """Remove ```json ... ``` wrappers if present."""
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*\n?", "", text)
    text = re.sub(r"\n?```\s*$", "", text)
    return text.strip()


def _trim_conversation(conversation: list, keep_recent: int = 6) -> list:
    """
    Keep the system prompt (index 0) and the last `keep_recent` messages
    to prevent the context window from growing unboundedly.
    """
    if len(conversation) <= keep_recent + 1:
        return conversation
    return [conversation[0]] + conversation[-(keep_recent):]


def wait_for_page_change(driver, old_url: str, timeout: int = 5) -> bool:
    """
    Wait up to `timeout` seconds for the page URL to change.
    Returns True if the URL changed, False on timeout.
    """
    deadline = time.time() + timeout
    while time.time() < deadline:
        if driver.current_url != old_url:
            time.sleep(1)  # Let the new page settle
            return True
        time.sleep(0.5)
    return False


# ------------------------------------------------------------------
# Main agent loop
# ------------------------------------------------------------------

def run_agent(driver, url: str, applicant_data: dict, ai_client, max_steps: int = 30):
    """
    Drive a job-application form from start to finish.

    Args:
        driver:          Selenium WebDriver instance.
        url:             Starting URL of the application form.
        applicant_data:  Dict of user profile data (name, email, resume path, etc.).
        ai_client:       OpenAI-compatible client object.
        max_steps:       Safety cap on the number of agent turns.
    """
    # 1. Navigate to the application page
    print_lg(f"[Agent] Navigating to {url}")
    driver.get(url)
    time.sleep(2)  # Let the page load

    # 2. Load the page-analysis JS
    analyze_js = _load_analyze_js()

    # 3. Initialise the conversation with the system prompt
    conversation = [
        {"role": "system", "content": AGENT_SYSTEM_PROMPT}
    ]

    executor = ActionExecutor(driver)

    # 4. Agent loop
    for step in range(1, max_steps + 1):
        print_lg(f"\n[Agent] ── Step {step}/{max_steps} ──")

        # 4a. CAPTCHA / human-verification check (Hybrid: detect → pause → auto-resume)
        context_label = f"Browser Agent — step {step}/{max_steps} at {driver.current_url[:80]}"
        handle_captcha_if_present(driver, context=context_label)

        # 4b. Inject JS and capture page state
        try:
            page_state = driver.execute_script(analyze_js)
            if isinstance(page_state, str):
                page_state = json.loads(page_state)
        except Exception as e:
            print_lg(f"[Agent] Failed to analyse page: {e}")
            page_state = {"error": str(e)}

        # 4b. Build the user message
        user_message = (
            f"## Applicant Data\n```json\n{json.dumps(applicant_data, indent=2)}\n```\n\n"
            f"## Current Page State\n```json\n{json.dumps(page_state, indent=2)}\n```"
        )
        conversation.append({"role": "user", "content": user_message})

        # 4c. Call the AI planner
        try:
            ai_response = _ai_complete(ai_client, conversation, stream=False)
        except Exception as e:
            print_lg(f"[Agent] AI call failed: {e}")
            break

        raw_text = ai_response.strip() if isinstance(ai_response, str) else str(ai_response)
        print_lg(f"[Agent] AI response: {raw_text[:300]}")
        conversation.append({"role": "assistant", "content": raw_text})

        # 4d. Parse the JSON action
        try:
            action = json.loads(_strip_markdown_fences(raw_text))
        except json.JSONDecodeError as e:
            print_lg(f"[Agent] Could not parse action JSON: {e}")
            conversation.append({
                "role": "user",
                "content": f"Your last response was not valid JSON. Error: {e}. Please respond with exactly one JSON action."
            })
            continue

        action_type = action.get("action", "")

        # 4e. Handle pause_for_review
        if action_type == "pause_for_review":
            print_lg("[Agent] ⏸  Paused for your review. Check the form in the browser.")
            user_input = input("Press Enter to continue, or type 'q' to quit: ").strip().lower()
            if user_input == "q":
                print_lg("[Agent] User aborted.")
                break
            conversation.append({
                "role": "user",
                "content": "User has reviewed and confirmed. Proceed with submission."
            })
            continue

        # 4f. Handle done
        if action_type == "done":
            print_lg(f"[Agent] ✅ Done — {action.get('message', 'Application complete.')}")
            break

        # 4g. Execute the action
        old_url = driver.current_url
        result = executor.execute(action)
        print_lg(f"[Agent] Result: {result}")

        # 4h. Append result to conversation
        conversation.append({
            "role": "user",
            "content": f"Action result: {result}"
        })

        # 4i. Wait briefly for possible page navigation
        wait_for_page_change(driver, old_url, timeout=5)

        # 5. Trim conversation to avoid context overflow (keep system + last 6)
        if len(conversation) > 10:
            conversation = _trim_conversation(conversation, keep_recent=6)

    else:
        print_lg(f"[Agent] Reached max steps ({max_steps}). Stopping.")
