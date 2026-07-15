"""
plugins/indeed/plugin.py

Indeed.com job portal plugin for the Universal Job Application Platform.

Strategy:
  - Indeed is the world's largest job board (indeed.com).
  - No login required for searching — but login improves results.
  - search() uses the public search URL (/jobs?q=<keyword>&l=<location>).
  - fetch_details() enriches job with description and classifies apply type:
      * "Apply on company site" => EXTERNAL_LINK (browser agent handles ATS)
      * "Easy Apply" / Indeed native => IN_PLATFORM (browser agent clicks form)
  - india.indeed.com is used for India-based searches.
"""

import re
import asyncio
import time

from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys

from plugins.base import JobSourcePlugin, Job, ApplyType
from plugins._shared import AsyncJobIterator, extract_emails, extract_mailto


class IndeedPlugin(JobSourcePlugin):
    """Selenium-based scraper plugin for indeed.com."""

    name = "indeed"
    DEFAULT_BASE_URL = "https://in.indeed.com"

    def __init__(self, driver, wait=None, base_url=None):
        super().__init__(base_url=base_url)
        self.driver = driver
        self.wait = wait

    # ------------------------------------------------------------------
    # login
    # ------------------------------------------------------------------

    async def login(self) -> None:
        """
        Indeed does not require login for public job search.
        Credentials can be configured in config/secrets.py as
        indeed_username / indeed_password for saved-jobs features.
        """
        def _do_login():
            try:
                import config.secrets as _s
                username = getattr(_s, "indeed_username", "") or ""
                password = getattr(_s, "indeed_password", "") or ""
                if not username or not password:
                    print("[IndeedPlugin] No credentials — running as guest (search still works).")
                    return

                self.driver.get(f"{self.base_url}/account/login")
                time.sleep(3)

                for sel in ["input[name='email']", "input[type='email']", "#ifl-InputFormField-3"]:
                    try:
                        el = self.driver.find_element(By.CSS_SELECTOR, sel)
                        el.clear()
                        el.send_keys(username)
                        break
                    except Exception:
                        pass

                # Indeed has a "Continue" button before the password
                try:
                    btn = self.driver.find_element(
                        By.XPATH, "//button[contains(text(),'Continue') or @type='submit']"
                    )
                    btn.click()
                    time.sleep(2)
                except Exception:
                    pass

                for sel in ["input[name='password']", "input[type='password']"]:
                    try:
                        el = self.driver.find_element(By.CSS_SELECTOR, sel)
                        el.clear()
                        el.send_keys(password)
                        el.send_keys(Keys.RETURN)
                        break
                    except Exception:
                        pass

                time.sleep(3)
                print("[IndeedPlugin] Login attempted.")
            except Exception as e:
                print(f"[IndeedPlugin] Login error (non-fatal): {e}")

        await asyncio.to_thread(_do_login)

    # ------------------------------------------------------------------
    # search
    # ------------------------------------------------------------------

    def search(self, query: dict) -> AsyncJobIterator:
        """
        Search Indeed for jobs matching the keyword.
        URL pattern: /jobs?q=<keyword>&l=India&sort=date
        """
        keyword = query.get("keywords", "") if isinstance(query, dict) else str(query)
        location = query.get("location", "India") if isinstance(query, dict) else "India"
        url = f"{self.base_url}/jobs?q={keyword.replace(' ', '+')}&l={location.replace(' ', '+')}&sort=date"

        self.driver.get(url)
        time.sleep(4)

        # Dismiss cookie / CAPTCHA banners if any
        try:
            dismiss = self.driver.find_elements(
                By.XPATH, "//button[contains(text(),'Accept') or contains(text(),'Dismiss')]"
            )
            if dismiss:
                dismiss[0].click()
                time.sleep(1)
        except Exception:
            pass

        jobs_list = []
        seen_ids = set()

        try:
            # Indeed job cards: <div class="job_seen_beacon"> or <div class="tapItem">
            cards = self.driver.find_elements(
                By.XPATH,
                "//div[contains(@class,'job_seen_beacon')] | //div[contains(@class,'tapItem')]"
            )

            if not cards:
                # Fallback: all links with data-jk (job key) attribute
                cards = self.driver.find_elements(By.XPATH, "//a[@data-jk]")

            for card in cards:
                try:
                    # Job key (external_id)
                    jk = card.get_attribute("data-jk") or ""
                    if not jk:
                        link = card.find_elements(By.XPATH, ".//a[@data-jk]")
                        if link:
                            jk = link[0].get_attribute("data-jk") or ""
                    if not jk or jk in seen_ids:
                        continue
                    seen_ids.add(jk)

                    job_url = f"{self.base_url}/viewjob?jk={jk}"

                    # Title
                    title = "Unknown Title"
                    for sel in [
                        ".//h2[contains(@class,'jobTitle')]//span",
                        ".//h2//a//span",
                        ".//a[@data-jk]",
                    ]:
                        els = card.find_elements(By.XPATH, sel)
                        if els:
                            t = els[0].text.strip()
                            if t:
                                title = t
                                break

                    # Company
                    company = "Unknown Company"
                    for sel in [
                        ".//span[@data-testid='company-name']",
                        ".//span[contains(@class,'companyName')]",
                        ".//a[contains(@class,'companyName')]",
                    ]:
                        els = card.find_elements(By.XPATH, sel)
                        if els:
                            c = els[0].text.strip()
                            if c:
                                company = c
                                break

                    # Location
                    location_txt = ""
                    for sel in [
                        ".//div[@data-testid='text-location']",
                        ".//span[contains(@class,'location')]",
                        ".//div[contains(@class,'companyLocation')]",
                    ]:
                        els = card.find_elements(By.XPATH, sel)
                        if els:
                            location_txt = els[0].text.strip()
                            break

                    jobs_list.append(Job(
                        external_id=jk,
                        portal="indeed",
                        url=job_url,
                        title=title,
                        company=company,
                        location=location_txt,
                        description="",
                        apply_type=ApplyType.EXTERNAL_LINK,  # classified properly in fetch_details
                    ))

                except Exception as e:
                    print(f"[IndeedPlugin] Card parse error: {e}")
                    continue

        except Exception as e:
            print(f"[IndeedPlugin] Search error: {e}")

        print(f"[IndeedPlugin] Found {len(jobs_list)} jobs for '{keyword}'.")
        return AsyncJobIterator(jobs_list)

    # ------------------------------------------------------------------
    # fetch_details
    # ------------------------------------------------------------------

    async def fetch_details(self, job: Job) -> Job:
        """Visit the job detail page and classify the apply pathway."""
        def _fetch():
            try:
                self.driver.get(job.url)
                time.sleep(3)
                page_source = self.driver.page_source

                # Description
                for sel in [
                    "//div[@id='jobDescriptionText']",
                    "//div[contains(@class,'jobsearch-jobDescriptionText')]",
                    "//div[contains(@class,'job-snippet')]",
                ]:
                    els = self.driver.find_elements(By.XPATH, sel)
                    if els:
                        job.description = els[0].text.strip()
                        break

                # Classify apply type
                # "Apply on company site" = EXTERNAL_LINK
                # "Easy Apply" / Indeed form = IN_PLATFORM
                try:
                    apply_btns = self.driver.find_elements(
                        By.XPATH,
                        "//button[contains(@id,'indeedApply')] | "
                        "//button[contains(text(),'Easy Apply')] | "
                        "//span[contains(text(),'Easy Apply')]"
                    )
                    if apply_btns:
                        job.apply_type = ApplyType.IN_PLATFORM

                    ext_apply = self.driver.find_elements(
                        By.XPATH,
                        "//a[contains(text(),'Apply on company site')] | "
                        "//button[contains(text(),'Apply on company site')]"
                    )
                    if ext_apply:
                        href = ext_apply[0].get_attribute("href") or ""
                        job.apply_url = href if href else job.apply_url
                        job.apply_type = ApplyType.EXTERNAL_LINK
                except Exception:
                    pass

                # Email fallback
                if not job.hr_email:
                    mailtos = extract_mailto(page_source)
                    if mailtos:
                        job.hr_email = mailtos[0]
                    else:
                        emails = extract_emails(page_source)
                        if emails:
                            job.hr_email = emails[0]

            except Exception as e:
                print(f"[IndeedPlugin] fetch_details error: {e}")
            return job

        return await asyncio.to_thread(_fetch)

    # ------------------------------------------------------------------
    # apply_in_platform
    # ------------------------------------------------------------------

    async def apply_in_platform(self, job: Job, profile: dict) -> str:
        """Indeed Easy Apply and external ATS both handled by the browser agent."""
        return "delegated_to_browser_agent"
