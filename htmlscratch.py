"""
Universal ATS Browser Agent — Launcher

Thin entry point that kicks off the observe-decide-act agent loop.
Applicant data is loaded via the shared config/applicant_profile.py module
to avoid duplication with run_portal_bot.py.

Usage:
    uv run htmlscratch.py                          # Requires DEFAULT_URL to be set below
    uv run htmlscratch.py https://example.com/job  # Uses a custom URL
"""

import sys
import os

# Ensure project root is in sys.path
sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

from modules.helpers import print_lg

# ── Load applicant data from single shared source ──────────────────
# config/applicant_profile.py is the single source of truth for applicant data.
# Both htmlscratch.py and run_portal_bot.py use this to stay in sync.
from config.applicant_profile import build_applicant_data
from config.settings import agent_max_steps

applicant_data = build_applicant_data()

# ── Setup browser ──────────────────────────────────────────────────

from modules.open_chrome import driver

# ── Determine target URL ───────────────────────────────────────────

# Default URL to navigate to when no argument is passed.
# Change this to your desired ATS/job application URL.
# DEFAULT_URL = "https://technopark.org/job-search"
# DEFAULT_URL = "https://slihrms.wd3.myworkdayjobs.com/en-US/Linxon/job/..."
DEFAULT_URL = ""  # Leave empty to require a URL via command-line argument

if len(sys.argv) > 1:
    target_url = sys.argv[1]
else:
    target_url = DEFAULT_URL

if not target_url:
    print_lg("[Launcher] ERROR: No target URL provided.")
    print_lg("[Launcher] Usage: uv run htmlscratch.py https://example.com/job/apply")
    print_lg("[Launcher] OR set DEFAULT_URL in htmlscratch.py to a default job URL.")
    driver.quit()
    sys.exit(1)

print_lg(f"[Launcher] Target URL: {target_url}")
print_lg(f"[Launcher] Max steps: {agent_max_steps}")
print_lg(f"[Launcher] Resume: {applicant_data['resumePath']}")

# ── Create AI client (via router for task-based LLM support) ──────

from config.secrets import use_AI
if not use_AI:
    print_lg("ERROR: AI must be enabled (use_AI = True in config/secrets.py) for the browser agent.")
    driver.quit()
    sys.exit(1)

try:
    from modules.ai.router import get_ai_client
    ai_client, _model = get_ai_client(task="browser_agent")
except ImportError:
    # Fallback to legacy single-provider mode
    from modules.ai.openaiConnections import ai_create_openai_client
    ai_client = ai_create_openai_client()

if not ai_client:
    print_lg("ERROR: Failed to create AI client. Check config/secrets.py.")
    driver.quit()
    sys.exit(1)

# ── Run the agent loop ─────────────────────────────────────────────

from modules.browser_agent.agent_loop import run_agent

try:
    run_agent(
        driver=driver,
        url=target_url,
        applicant_data=applicant_data,
        ai_client=ai_client,
        max_steps=agent_max_steps,
    )
except KeyboardInterrupt:
    print_lg("\n[Launcher] Interrupted by user.")
except Exception as e:
    print_lg(f"\n[Launcher] Fatal error: {e}")
finally:
    try:
        print_lg("[Launcher] Closing browser...")
        driver.quit()
    except Exception:
        pass
