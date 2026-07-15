"""
plugins/wellfound/plugin.py

Wellfound (formerly AngelList Talent) job portal plugin.

Strategy:
  - Wellfound is a startup-focused job board at wellfound.com.
  - Requires login for full apply access (wellfound_username / wellfound_password).
  - search() scrapes the job listings page.
  - Most jobs have an "Apply" button leading to an external company ATS.
  - apply_type = EXTERNAL_LINK (browser agent handles the ATS form).
  - Some startups use Wellfound's native apply — classified as IN_PLATFORM.
"""

import re
import asyncio
import time
from typing import AsyncIterator

from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys

from plugins.base import JobSourcePlugin, Job, ApplyType
from plugins._shared import AsyncJobIterator, extract_emails, extract_mailto


class WellfoundPlugin(JobSourcePlugin):
    """Selenium-based scraper plugin for wellfound.com (ex-AngelList Talent)."""

    name = "wellfound"
    DEFAULT_BASE_URL = "https://wellfound.com"

    def __init__(self, driver, wait=None, base_url=None):
        super().__init__(base_url=base_url)
        self.driver = driver
        self.wait = wait

    # ------------------------------------------------------------------
    # login
    # ------------------------------------------------------------------

    async def login(self) -> None:
        """Log into Wellfound using config/secrets.py credentials."""
        def _do_login():
            try:
                import config.secrets as _s
                username = getattr(_s, "wellfound_username", "") or ""
                password = getattr(_s, "wellfound_password", "") or ""
                if not username or not password:
                    print("[WellfoundPlugin] No credentials — skipping login.")
                    return

                self.driver.get(f"{self.base_url}/login")
                time.sleep(3)

                for sel in ["input[name='email']", "input[type='email']", "#email"]:
                    try:
                        el = self.driver.find_element(By.CSS_SELECTOR, sel)
                        el.clear()
                        el.send_keys(username)
                        break
                    except Exception:
                        pass

                for sel in ["input[name='password']", "input[type='password']", "#password"]:
                    try:
                        el = self.driver.find_element(By.CSS_SELECTOR, sel)
                        el.clear()
                        el.send_keys(password)
                        break
                    except Exception:
                        pass

                try:
                    btn = self.driver.find_element(
                        By.XPATH,
                        "//button[@type='submit' or contains(text(),'Log in') or contains(text(),'Sign in')]"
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
                print("[WellfoundPlugin] Login attempted.")
            except Exception as e:
                print(f"[WellfoundPlugin] Login error (non-fatal): {e}")

        await asyncio.to_thread(_do_login)

    # ------------------------------------------------------------------
    # search
    # ------------------------------------------------------------------

    def search(self, query: dict) -> AsyncJobIterator:
        """
        Search Wellfound jobs by keyword.
        Wellfound URL format: /jobs?q=<keyword>&role=<keyword>
        """
        keyword = query.get("keywords", "") if isinstance(query, dict) else str(query)
        url = f"{self.base_url}/jobs?q={keyword.replace(' ', '+')}"

        self.driver.get(url)
        time.sleep(4)

        jobs_list = []
        try:
            # Job cards on Wellfound are <div> with data-test="StartupResult" or class containing 'job-listing'
            cards = self.driver.find_elements(
                By.XPATH,
                "//*[@data-test='StartupResult'] | //div[contains(@class,'styles_component')]//a[contains(@href,'/jobs/')]"
            )

            # Fallback: all links that look like Wellfound job URLs
            if not cards:
                cards = self.driver.find_elements(
                    By.XPATH, "//a[contains(@href,'/jobs/') and contains(@href,'wellfound')]"
                )

            seen_urls = set()
            for card in cards:
                try:
                    job_url = ""
                    title = "Unknown Title"
                    company = "Unknown Company"
                    location = ""

                    if card.tag_name == "a":
                        job_url = card.get_attribute("href") or ""
                        title = card.text.strip().split("\n")[0] or "Unknown Title"
                    else:
                        # Look inside card for title link
                        title_els = card.find_elements(
                            By.XPATH, ".//a[contains(@href,'/jobs/')]"
                        )
                        if title_els:
                            job_url = title_els[0].get_attribute("href") or ""
                            title = title_els[0].text.strip() or "Unknown Title"

                        # Company name
                        for sel in [
                            ".//h2", ".//span[contains(@class,'name')]",
                            ".//div[contains(@class,'company')]//span",
                        ]:
                            els = card.find_elements(By.XPATH, sel)
                            if els:
                                company = els[0].text.strip()
                                break

                        # Location
                        loc_els = card.find_elements(
                            By.XPATH,
                            ".//span[contains(@class,'location')] | .//div[contains(@class,'location')]"
                        )
                        if loc_els:
                            location = loc_els[0].text.strip()

                    if not job_url or job_url in seen_urls:
                        continue
                    seen_urls.add(job_url)

                    external_id = job_url.rstrip("/").split("/")[-1].split("?")[0]

                    jobs_list.append(Job(
                        external_id=external_id,
                        portal="wellfound",
                        url=job_url,
                        title=title,
                        company=company,
                        location=location,
                        description="",
                        apply_type=ApplyType.EXTERNAL_LINK,
                    ))

                except Exception as e:
                    print(f"[WellfoundPlugin] Card parse error: {e}")
                    continue

        except Exception as e:
            print(f"[WellfoundPlugin] Search error: {e}")

        print(f"[WellfoundPlugin] Found {len(jobs_list)} jobs for '{keyword}'.")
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

                # Job description
                for sel in [
                    "//div[contains(@class,'job-description')]",
                    "//div[contains(@class,'description')]",
                    "//section[contains(@class,'description')]",
                    "//div[@data-test='JobDescription']",
                ]:
                    els = self.driver.find_elements(By.XPATH, sel)
                    if els:
                        job.description = els[0].text.strip()
                        break

                # Company name from page header
                for sel in [
                    "//h1[contains(@class,'company')]",
                    "//a[contains(@href,'/company/')]",
                ]:
                    els = self.driver.find_elements(By.XPATH, sel)
                    if els and job.company == "Unknown Company":
                        job.company = els[0].text.strip()
                        break

                # Skills / tags
                try:
                    tag_els = self.driver.find_elements(
                        By.XPATH,
                        "//div[contains(@class,'tags')]//span | //ul[contains(@class,'skills')]//li"
                    )
                    if tag_els:
                        job.skills = [t.text.strip() for t in tag_els if t.text.strip()]
                except Exception:
                    pass

                # Apply button URL
                try:
                    apply_els = self.driver.find_elements(
                        By.XPATH,
                        "//a[contains(text(),'Apply') or contains(@data-test,'apply')]"
                    )
                    for el in apply_els:
                        href = el.get_attribute("href") or ""
                        if href and "wellfound.com" not in href and href.startswith("http"):
                            job.apply_url = href
                            job.apply_type = ApplyType.EXTERNAL_LINK
                            break
                        elif href and "wellfound.com" in href and "/apply" in href:
                            job.apply_url = href
                            job.apply_type = ApplyType.IN_PLATFORM
                            break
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
                print(f"[WellfoundPlugin] fetch_details error: {e}")
            return job

        return await asyncio.to_thread(_fetch)

    # ------------------------------------------------------------------
    # apply_in_platform
    # ------------------------------------------------------------------

    async def apply_in_platform(self, job: Job, profile: dict) -> str:
        """Wellfound native apply delegated to the browser agent."""
        return "delegated_to_browser_agent"
