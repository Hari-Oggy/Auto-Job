"""
plugins/naukri/plugin.py

Naukri.com job portal plugin for the Universal Job Application Platform.

Strategy:
  - Requires login (naukri_username / naukri_password from config/secrets.py).
  - search() scrapes SRP (Search Results Page) for job cards.
  - fetch_details() visits each job page to get description + apply URL.
  - Most Naukri jobs open company ATS sites => apply_type = EXTERNAL_LINK.
  - Browser agent handles the external ATS form fill.
"""

import re
import asyncio
import time
from typing import AsyncIterator

from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys

from plugins.base import JobSourcePlugin, Job, ApplyType
from plugins._shared import AsyncJobIterator, extract_emails, extract_mailto


class NaukriPlugin(JobSourcePlugin):
    """Selenium-based scraper plugin for naukri.com."""

    name = "naukri"
    DEFAULT_BASE_URL = "https://www.naukri.com"

    def __init__(self, driver, wait=None, base_url=None):
        super().__init__(base_url=base_url)
        self.driver = driver
        self.wait = wait

    # ------------------------------------------------------------------
    # login
    # ------------------------------------------------------------------

    async def login(self) -> None:
        """
        Log into Naukri using credentials from config/secrets.py.
        Falls back silently if credentials are missing.
        """
        def _do_login():
            try:
                import config.secrets as _s
                username = getattr(_s, "naukri_username", "") or ""
                password = getattr(_s, "naukri_password", "") or ""
                if not username or not password:
                    print("[NaukriPlugin] No credentials configured — skipping login.")
                    return

                self.driver.get(f"{self.base_url}/nlogin/login")
                time.sleep(3)

                # Fill username
                for sel in ["#useremail", "input[name='email']", "input[type='email']"]:
                    try:
                        el = self.driver.find_element(By.CSS_SELECTOR, sel)
                        el.clear()
                        el.send_keys(username)
                        break
                    except Exception:
                        pass

                # Fill password
                for sel in ["#pwd", "input[name='password']", "input[type='password']"]:
                    try:
                        el = self.driver.find_element(By.CSS_SELECTOR, sel)
                        el.clear()
                        el.send_keys(password)
                        break
                    except Exception:
                        pass

                # Submit
                try:
                    btn = self.driver.find_element(
                        By.XPATH,
                        "//button[@type='submit' or contains(text(),'Login') or contains(text(),'login')]"
                    )
                    btn.click()
                except Exception:
                    try:
                        self.driver.find_element(
                            By.CSS_SELECTOR, "input[type='password']"
                        ).send_keys(Keys.RETURN)
                    except Exception:
                        pass

                time.sleep(3)
                print("[NaukriPlugin] Login attempted.")
            except Exception as e:
                print(f"[NaukriPlugin] Login error (non-fatal): {e}")

        await asyncio.to_thread(_do_login)

    # ------------------------------------------------------------------
    # search
    # ------------------------------------------------------------------

    def search(self, query: dict) -> AsyncJobIterator:
        """
        Search Naukri for jobs matching `query['keywords']`.
        Returns an AsyncJobIterator of Job objects.
        """
        keyword = query.get("keywords", "") if isinstance(query, dict) else str(query)
        keyword_slug = keyword.replace(" ", "-").lower()
        url = f"{self.base_url}/{keyword_slug}-jobs"

        self.driver.get(url)
        time.sleep(4)

        jobs_list = []
        try:
            # Naukri SRP: job cards are <article class="jobTuple ..."> or <div class="srp-jobtuple-wrapper">
            cards = self.driver.find_elements(
                By.XPATH,
                "//article[contains(@class,'jobTuple')] | //div[contains(@class,'srp-jobtuple')]"
            )

            if not cards:
                # Fallback: any <a> pointing to a job detail page
                cards = self.driver.find_elements(
                    By.XPATH, "//a[contains(@href,'/job-listings-')]"
                )

            for card in cards:
                try:
                    # Title link
                    title_el = None
                    for sel in [
                        ".//a[contains(@class,'title')]",
                        ".//a[contains(@class,'jobTitle')]",
                        ".//a[contains(@class,'row1')]",
                    ]:
                        els = card.find_elements(By.XPATH, sel)
                        if els:
                            title_el = els[0]
                            break

                    if not title_el:
                        continue

                    job_url = title_el.get_attribute("href") or ""
                    title = title_el.text.strip() or "Unknown Title"

                    # Company name
                    company = "Unknown Company"
                    for sel in [
                        ".//a[contains(@class,'comp-name')]",
                        ".//span[contains(@class,'comp-name')]",
                        ".//a[contains(@class,'companyInfo')]",
                    ]:
                        els = card.find_elements(By.XPATH, sel)
                        if els:
                            company = els[0].text.strip()
                            break

                    # Location
                    location = ""
                    for sel in [
                        ".//span[contains(@class,'locWdth')]",
                        ".//span[contains(@class,'location')]",
                        ".//li[contains(@class,'location')]",
                    ]:
                        els = card.find_elements(By.XPATH, sel)
                        if els:
                            location = els[0].text.strip()
                            break

                    # Experience
                    experience = ""
                    for sel in [
                        ".//span[contains(@class,'exp')]",
                        ".//li[contains(@class,'experience')]",
                    ]:
                        els = card.find_elements(By.XPATH, sel)
                        if els:
                            experience = els[0].text.strip()
                            break

                    # External ID from URL
                    external_id = job_url.rstrip("/").split("-")[-1].split("?")[0] if job_url else str(len(jobs_list))

                    # Keyword relevance filter
                    if keyword and keyword.lower() not in title.lower() and keyword.lower() not in company.lower():
                        pass  # Include anyway — SRP already filtered by URL

                    jobs_list.append(Job(
                        external_id=external_id,
                        portal="naukri",
                        url=job_url,
                        title=title,
                        company=company,
                        location=location,
                        experience=experience,
                        description="",
                        apply_type=ApplyType.EXTERNAL_LINK,
                    ))

                except Exception as e:
                    print(f"[NaukriPlugin] Error parsing job card: {e}")
                    continue

        except Exception as e:
            print(f"[NaukriPlugin] Search error: {e}")

        print(f"[NaukriPlugin] Found {len(jobs_list)} jobs for '{keyword}'.")
        return AsyncJobIterator(jobs_list)

    # ------------------------------------------------------------------
    # fetch_details
    # ------------------------------------------------------------------

    async def fetch_details(self, job: Job) -> Job:
        """Visit the job detail page and enrich the Job object."""
        def _fetch():
            try:
                self.driver.get(job.url)
                time.sleep(3)
                page_source = self.driver.page_source

                # Description
                for sel in [
                    "//div[contains(@class,'job-desc')]",
                    "//section[contains(@class,'job-desc')]",
                    "//div[contains(@class,'dang-inner-html')]",
                    "//div[@id='job_description']",
                ]:
                    els = self.driver.find_elements(By.XPATH, sel)
                    if els:
                        job.description = els[0].text.strip()
                        break

                # Experience
                for sel in [
                    "//span[contains(@class,'exp-txt')]",
                    "//div[contains(@class,'exp')]//span",
                ]:
                    els = self.driver.find_elements(By.XPATH, sel)
                    if els and not job.experience:
                        job.experience = els[0].text.strip()
                        break

                # Skills list
                try:
                    skill_els = self.driver.find_elements(
                        By.XPATH, "//div[contains(@class,'key-skill')]//a | //div[contains(@class,'chips')]//a"
                    )
                    if skill_els:
                        job.skills = [s.text.strip() for s in skill_els if s.text.strip()]
                except Exception:
                    pass

                # Apply button — check if it redirects externally
                try:
                    apply_btns = self.driver.find_elements(
                        By.XPATH,
                        "//button[contains(text(),'Apply')] | //a[contains(text(),'Apply')]"
                    )
                    for btn in apply_btns:
                        href = btn.get_attribute("href") or ""
                        if href and "naukri.com" not in href and href.startswith("http"):
                            job.apply_url = href
                            job.apply_type = ApplyType.EXTERNAL_LINK
                            break
                except Exception:
                    pass

                # Email fallback
                if not job.hr_email:
                    mailtos = extract_mailto(page_source)
                    if mailtos:
                        job.hr_email = mailtos[0]
                        if job.apply_type == ApplyType.UNSUPPORTED:
                            job.apply_type = ApplyType.EMAIL
                    else:
                        emails = extract_emails(page_source)
                        if emails:
                            job.hr_email = emails[0]

            except Exception as e:
                print(f"[NaukriPlugin] fetch_details error: {e}")
            return job

        return await asyncio.to_thread(_fetch)

    # ------------------------------------------------------------------
    # apply_in_platform
    # ------------------------------------------------------------------

    async def apply_in_platform(self, job: Job, profile: dict) -> str:
        """Naukri native apply is handled by the browser agent."""
        return "delegated_to_browser_agent"
