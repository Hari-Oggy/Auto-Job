


###################################################### CONFIGURE YOUR BOT HERE ######################################################

# >>>>>>>>>>> LinkedIn Settings <<<<<<<<<<<

# Keep the External Application tabs open?
close_tabs = False                  # True or False, Note: True or False are case-sensitive
'''
Note: RECOMMENDED TO LEAVE IT AS `True`, if you set it `False`, be sure to CLOSE ALL TABS BEFORE CLOSING THE BROWSER!!!
'''

# Follow easy applied companies
follow_companies = False            # True or False, Note: True or False are case-sensitive

## HR Connection Requests (LinkedIn)
# Automatically send LinkedIn connection requests to HR/hiring managers found on job pages
connect_hr = False                  # True or False. Set True to auto-send connection requests to hiring managers

# Connection request note (Max. 200 Characters). Leave empty for no note
# (recommended to save your 10 free/month limit without LinkedIn Premium).
# Supports placeholders: {hr_name}, {job_title}, {company}
connect_request_message = ""       # Example: "Hi {hr_name}, I applied for {job_title} at {company} and would love to connect!"

# Path to the HR contacts CSV file (dedicated file for hiring manager tracking)
hr_connections_file = "all excels/hr_connections.csv"

# LinkedIn External Apply → Browser Agent
# When True, after capturing an external ATS URL from LinkedIn, the Browser Agent
# will attempt to automatically fill and submit the external form.
apply_external_via_browser_agent = True   # True or False

# Do you want the program to run continuously until you stop it? (Beta)
run_non_stop = False                # True or False, Note: True or False are case-sensitive
'''
Note: Will be treated as False if `run_in_background = True`
'''
alternate_sortby = True             # True or False, Note: True or False are case-sensitive
cycle_date_posted = True            # True or False, Note: True or False are case-sensitive
stop_date_cycle_at_24hr = True      # True or False, Note: True or False are case-sensitive





# >>>>>>>>>>> RESUME GENERATOR (Experimental & In Development) <<<<<<<<<<<

# Choose how the resume should be generated or fetched.
# Options:
# "static_folder" -> Fetches pre-compiled PDF from `all resumes/<search_keyword>/resume.pdf` (Recommended, Safer & Faster)
# "dynamic_ai"    -> Generates a new resume on-the-fly using AI for every job application
resume_strategy = "dynamic_ai"

# Give the path to the folder where all the generated resumes are to be stored
generated_resume_path = "all resumes/" # (In Development)

# Select format for AI generated tailored resumes:
# Options: "latex", "rendercv", "markdown"
# Note: "latex" requires Docker or a local LaTeX distribution.
# "rendercv" requires the rendercv python package (installed via pyproject.toml).
# "markdown" will generate a raw .md file, but we will convert it to a basic PDF if possible.
resume_format = "rendercv"


# >>>>>>>>>> JOB PORTAL PLUGINS <<<<<<<<<<

# List of active job portal plugins for run_portal_bot.py.
# Add or remove portal names to control which sites are scraped.
#
# Available portals:
#   "technopark"  - Technopark.org (Trivandrum, India) — EMAIL apply
#   "infopark"    - Infopark.in   (Kochi, India)       — EMAIL apply
#   "naukri"      - Naukri.com    (India's largest board) — EXTERNAL_LINK / browser agent
#   "wellfound"   - Wellfound.com (ex-AngelList, startups) — EXTERNAL_LINK / browser agent
#   "indeed"      - Indeed.com    (global, India-focused) — Easy Apply + EXTERNAL_LINK
#   "remoteok"    - RemoteOK.com  (remote-only worldwide) — EXTERNAL_LINK / browser agent
#
# Credentials for naukri/wellfound/indeed go in config/secrets.py:
#   naukri_username, naukri_password
#   wellfound_username, wellfound_password
#   indeed_username, indeed_password  (optional — search works without login)
#
enabled_portals = [
    # "technopark",
    # "infopark",
    # "naukri",      # Uncomment to enable Naukri (add credentials to secrets.py)
    # "wellfound",   # Uncomment to enable Wellfound (add credentials to secrets.py)
    # "indeed",      # Uncomment to enable Indeed
    "remoteok",    # Uncomment to enable RemoteOK (no login needed)
]



# >>>>>>>>>>> BROWSER AGENT (Universal ATS Form Filler) <<<<<<<<<<<

# Maximum number of observe-decide-act loop iterations before the agent stops.
# This is a safety limit to prevent infinite loops. 30 is usually more than enough.
agent_max_steps = 30


# >>>>>>>>>>> CAPTCHA / HUMAN VERIFICATION HANDLER <<<<<<<<<<<

# Enable or disable the automatic CAPTCHA detector.
# When True, the bot proactively scans for challenges before every major action.
# Strongly recommended to leave True — detection is fast and adds no overhead when no CAPTCHA is present.
captcha_detection_enabled = True        # True or False

# How long (in seconds) to wait for the user to solve a challenge before giving up.
# 300 seconds = 5 minutes. The job or page is skipped if the timeout is reached.
captcha_wait_timeout = 300              # Seconds (must be a positive integer)

# How often (in seconds) the bot re-checks the DOM to see if the challenge has been cleared.
# Lower = faster resume, Higher = less CPU polling. 1.5 seconds is a good balance.
captcha_poll_interval = 1.5             # Seconds (float)

# Play a sound alert (3 beeps) when a CAPTCHA is detected.
# Requires Windows (winsound module). Silently skipped on Linux/macOS.
captcha_sound_alert = True              # True or False


# >>>>>>>>>>> Global Settings <<<<<<<<<<<

# Directory and name of the files where history of applied jobs is saved (Sentence after the last "/" will be considered as the file name).
file_name = "all excels/all_applied_applications_history.csv"
failed_file_name = "all excels/all_failed_applications_history.csv"
logs_folder_path = "logs/"

# Set the maximum amount of time allowed to wait between each click in secs
click_gap = 1                       # Enter max allowed secs to wait approximately. (Only Non Negative Integers Eg: 0,1,2,3,....)

# If you want to see Chrome running then set run_in_background as False (May reduce performance). 
run_in_background = False           # True or False, Note: True or False are case-sensitive ,   If True, this will make pause_at_failed_question, pause_before_submit and run_in_background as False

# If you want to disable extensions then set disable_extensions as True (Better for performance)
disable_extensions = False          # True or False, Note: True or False are case-sensitive

# Run in safe mode. Set this true if chrome is taking too long to open or if you have multiple profiles in browser. This will open chrome in guest profile!
safe_mode = True                    # True or False, Note: True or False are case-sensitive

# Do you want scrolling to be smooth or instantaneous? (Can reduce performance if True)
smooth_scroll = False               # True or False, Note: True or False are case-sensitive

# If enabled (True), the program would keep your screen active and prevent PC from sleeping. Instead you could disable this feature (set it to false) and adjust your PC sleep settings to Never Sleep or a preferred time. 
keep_screen_awake = True            # True or False, Note: True or False are case-sensitive (Note: Will temporarily deactivate when any application dialog boxes are present (Eg: Pause before submit, Help needed for a question..))

# Run in undetected mode to bypass anti-bot protections (Preview Feature, UNSTABLE. Recommended to leave it as False)
stealth_mode = False                # True or False, Note: True or False are case-sensitive

# Do you want to get alerts on errors related to AI API connection?
showAiErrorAlerts = False            # True or False, Note: True or False are case-sensitive

# Use ChatGPT for resume building (Experimental Feature can break the application. Recommended to leave it as False) 
# use_resume_generator = False       # True or False, Note: True or False are case-sensitive ,   This feature may only work with 'stealth_mode = True'. As ChatGPT website is hosted by CloudFlare which is protected by Anti-bot protections!











############################################################################################################

############################################################################################################


# >>>>>>>>>> ANTI-DETECTION (Phase 4) <<<<<<<<<<

# Rotate the browser's User-Agent string every session.
# This makes each run look like a different Chrome version / OS to job sites.
# Strongly recommended — zero performance cost.
rotate_user_agent = True  # True or False

# Rotate through a proxy list every session.
# Requires proxy_list = [...] to be set in config/secrets.py.
# Each run will use a different proxy IP, preventing IP-based rate limiting.
# Leave False if you don't have proxies configured.
rotate_proxy = False  # True or False
# To add custom User-Agents, set custom_user_agents = [...] in config/secrets.py.
# Leave unset to use the built-in pool of 10 realistic Chrome UAs.