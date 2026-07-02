"""
Universal ATS Browser Agent — Launcher

Thin entry point that assembles applicant data from existing config
and kicks off the observe-decide-act agent loop.

Usage:
    uv run htmlscratch.py                          # Uses the default URL
    uv run htmlscratch.py https://example.com/job  # Uses a custom URL
"""

import sys
import os

# Ensure project root is in sys.path
sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

from modules.helpers import print_lg

# ── Assemble applicant data from existing configs ──────────────────

from config.personals import (
    first_name, middle_name, last_name, email, phone_number, ats_password,
    current_city, street, state, zipcode, country,
    gender, ethnicity, disability_status, veteran_status,
)
from config.questions import (
    default_resume_path, years_of_experience, require_visa,
    website, linkedIn, us_citizenship, desired_salary, current_ctc,
    notice_period, linkedin_headline, linkedin_summary,
    cover_letter, user_information_all, recent_employer,
    confidence_level,
)
from config.settings import agent_max_steps

applicant_data = {
    "firstName": first_name,
    "middleName": middle_name,
    "lastName": last_name,
    "fullName": f"{first_name} {middle_name} {last_name}".replace("  ", " ").strip(),
    "email": email,
    "password": ats_password,
    "phone": phone_number,
    "city": current_city,
    "street": street,
    "state": state,
    "zipcode": zipcode,
    "country": country,
    "resumePath": os.path.abspath(default_resume_path),
    "yearsOfExperience": years_of_experience,
    "requireVisa": require_visa,
    "website": website,
    "linkedIn": linkedIn,
    "citizenship": us_citizenship,
    "desiredSalary": str(desired_salary),
    "currentCTC": str(current_ctc),
    "noticePeriod": str(notice_period),
    "headline": linkedin_headline,
    "summary": linkedin_summary,
    "coverLetter": cover_letter,
    "recentEmployer": recent_employer,
    "confidenceLevel": confidence_level,
    "gender": gender,
    "ethnicity": ethnicity,
    "disabilityStatus": disability_status,
    "veteranStatus": veteran_status,
    "userProfile": user_information_all,
}

# ── Setup browser ──────────────────────────────────────────────────

from modules.open_chrome import driver

# ── Determine target URL ───────────────────────────────────────────

# DEFAULT_URL = "https://waydot.greythr.com/hire/jobs/full-stack-developer"
DEFAULT_URL="https://slihrms.wd3.myworkdayjobs.com/en-US/Linxon/job/IN.TN.Chennai.IndiQube-Alpine%2C-Jawaharlal-Nehru-Road%2C-Block-No.-4%2C-SIDCO-Industrial-Estate.Guindy/Security-Engineer---Cloud-and-Infrastructure_R-158821-2/apply/autofillWithResume?source=Indeed"

if len(sys.argv) > 1:
    target_url = sys.argv[1]
else:
    target_url = DEFAULT_URL

print_lg(f"[Launcher] Target URL: {target_url}")
print_lg(f"[Launcher] Max steps: {agent_max_steps}")
print_lg(f"[Launcher] Resume: {applicant_data['resumePath']}")

# ── Create AI client ───────────────────────────────────────────────

from config.secrets import use_AI
if not use_AI:
    print_lg("ERROR: AI must be enabled (use_AI = True in config/secrets.py) for the browser agent.")
    driver.quit()
    sys.exit(1)

from modules.ai.openaiConnections import ai_create_openai_client
ai_client = ai_create_openai_client()

if not ai_client:
    print_lg("ERROR: Failed to create OpenAI client. Check config/secrets.py.")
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
