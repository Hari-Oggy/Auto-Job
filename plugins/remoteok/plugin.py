"""
plugins/remoteok/plugin.py

Remote OK job portal plugin (remoteok.com).

Strategy:
  - Public job board for remote jobs — no login needed.
  - search() fetches the JSON API endpoint for fast, reliable data.
  - Falls back to Selenium scraping if API is unavailable.
  - All jobs are remote — apply_type = EXTERNAL_LINK (company career pages).
  - Great complement to LinkedIn for fully-remote roles.
"""

import re
import asyncio
import time
import json

from selenium.webdriver.common.by import By

from plugins.base import JobSourcePlugin, Job, ApplyType
from plugins._shared import AsyncJobIterator, extract_emails, extract_mailto


class RemoteOkPlugin(JobSourcePlugin):
    """Scraper plugin for remoteok.com — remote-only jobs worldwide."""

    name = "remoteok"
    DEFAULT_BASE_URL = "https://remoteok.com"

    def __init__(self, driver, wait=None, base_url=None):
        super().__init__(base_url=base_url)
        self.driver = driver
        self.wait = wait

    # ------------------------------------------------------------------
    # login
    # ------------------------------------------------------------------

    async def login(self) -> None:
        """RemoteOK is fully public — no login required."""
        pass

    # ------------------------------------------------------------------
    # search
    # ------------------------------------------------------------------

    def search(self, query: dict) -> AsyncJobIterator:
        """
        Search RemoteOK jobs.
        API: https://remoteok.com/api?tag=<keyword>  (returns JSON)
        Falls back to Selenium scraping if needed.
        """
        keyword = query.get("keywords", "") if isinstance(query, dict) else str(query)
        tag = keyword.replace(" ", "-").lower()
        api_url = f"{self.base_url}/api?tag={tag}"

        jobs_list = []

        # --- Try the JSON API first (fast, no JS needed) ---
        try:
            self.driver.get(api_url)
            time.sleep(2)
            raw = self.driver.find_element(By.TAG_NAME, "body").text
            data = json.loads(raw)

            # First element is a legal notice dict, rest are jobs
            for item in data:
                if not isinstance(item, dict) or "id" not in item:
                    continue
                try:
                    jid = str(item.get("id", ""))
                    job_url = item.get("url", f"{self.base_url}/l/{jid}")
                    if not job_url.startswith("http"):
                        job_url = f"{self.base_url}{job_url}"

                    title = item.get("position", "Unknown Title")
                    company = item.get("company", "Unknown Company")
                    location = item.get("location", "Remote")
                    description = item.get("description", "")
                    # Strip HTML tags from description
                    description = re.sub(r"<[^>]+>", " ", description).strip()
                    skills = item.get("tags", [])
                    if isinstance(skills, list):
                        skills = [str(s) for s in skills]
                    apply_url = item.get("apply_url", job_url)

                    jobs_list.append(Job(
                        external_id=jid,
                        portal="remoteok",
                        url=job_url,
                        title=title,
                        company=company,
                        location=location or "Remote",
                        description=description,
                        skills=skills,
                        apply_url=apply_url,
                        apply_type=ApplyType.EXTERNAL_LINK,
                    ))
                except Exception as e:
                    print(f"[RemoteOkPlugin] Item parse error: {e}")
                    continue

            print(f"[RemoteOkPlugin] API returned {len(jobs_list)} jobs for '{keyword}'.")
            return AsyncJobIterator(jobs_list)

        except Exception as e:
            print(f"[RemoteOkPlugin] API failed ({e}), falling back to Selenium scrape.")

        # --- Selenium fallback ---
        try:
            url = f"{self.base_url}/remote-{tag}-jobs"
            self.driver.get(url)
            time.sleep(4)

            rows = self.driver.find_elements(
                By.XPATH, "//tr[contains(@class,'job')][@data-id]"
            )
            for row in rows:
                try:
                    jid = row.get_attribute("data-id") or str(len(jobs_list))
                    title_el = row.find_elements(By.XPATH, ".//h2[contains(@itemprop,'title')]")
                    title = title_el[0].text.strip() if title_el else "Unknown Title"

                    company_el = row.find_elements(By.XPATH, ".//h3[contains(@itemprop,'name')]")
                    company = company_el[0].text.strip() if company_el else "Unknown Company"

                    link_el = row.find_elements(By.XPATH, ".//a[@itemprop='url']")
                    job_url = link_el[0].get_attribute("href") if link_el else f"{self.base_url}/l/{jid}"

                    tag_els = row.find_elements(By.XPATH, ".//a[contains(@class,'tag')]")
                    skills = [t.text.strip() for t in tag_els if t.text.strip()]

                    jobs_list.append(Job(
                        external_id=jid,
                        portal="remoteok",
                        url=job_url,
                        title=title,
                        company=company,
                        location="Remote",
                        description="",
                        skills=skills,
                        apply_type=ApplyType.EXTERNAL_LINK,
                    ))
                except Exception as e:
                    print(f"[RemoteOkPlugin] Row parse error: {e}")
                    continue

        except Exception as e:
            print(f"[RemoteOkPlugin] Selenium fallback error: {e}")

        print(f"[RemoteOkPlugin] Selenium found {len(jobs_list)} jobs for '{keyword}'.")
        return AsyncJobIterator(jobs_list)

    # ------------------------------------------------------------------
    # fetch_details
    # ------------------------------------------------------------------

    async def fetch_details(self, job: Job) -> Job:
        """Visit job page to get apply URL and refine description."""
        def _fetch():
            try:
                # If description already populated by API, skip page visit
                if job.description and len(job.description) > 100:
                    return job

                self.driver.get(job.url)
                time.sleep(3)
                page_source = self.driver.page_source

                # Description
                for sel in [
                    "//div[contains(@class,'description')]",
                    "//div[@itemprop='description']",
                ]:
                    els = self.driver.find_elements(By.XPATH, sel)
                    if els:
                        job.description = els[0].text.strip()
                        break

                # Apply URL
                try:
                    apply_els = self.driver.find_elements(
                        By.XPATH,
                        "//a[contains(@class,'apply') or contains(text(),'Apply')]"
                    )
                    for el in apply_els:
                        href = el.get_attribute("href") or ""
                        if href and href.startswith("http") and "remoteok.com" not in href:
                            job.apply_url = href
                            break
                except Exception:
                    pass

                # Email fallback
                if not job.hr_email:
                    mailtos = extract_mailto(page_source)
                    if mailtos:
                        job.hr_email = mailtos[0]

            except Exception as e:
                print(f"[RemoteOkPlugin] fetch_details error: {e}")
            return job

        return await asyncio.to_thread(_fetch)

    # ------------------------------------------------------------------
    # apply_in_platform
    # ------------------------------------------------------------------

    async def apply_in_platform(self, job: Job, profile: dict) -> str:
        """All RemoteOK applications go to external sites — handled by browser agent."""
        return "delegated_to_browser_agent"
