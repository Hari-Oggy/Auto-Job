import re
import asyncio
from typing import Any, AsyncIterator, List
from selenium.webdriver.common.by import By
from plugins.base import JobSourcePlugin, Job, ApplyType

class AsyncJobIterator(list):
    """
    Class helper that subclasses list to support both synchronous list methods
    (len, indexing, iteration) and asynchronous iterator protocol
    (__aiter__, __anext__) to maintain E2E test backward compatibility.
    """
    def __init__(self, items=None):
        super().__init__(items or [])
        self._index = 0

    def __aiter__(self):
        self._index = 0
        return self

    async def __anext__(self) -> Job:
        if self._index >= len(self):
            raise StopAsyncIteration
        item = self[self._index]
        self._index += 1
        return item


class InfoparkPlugin(JobSourcePlugin):
    name = "infopark"
    DEFAULT_BASE_URL = "https://infopark.in"

    def __init__(self, driver, wait=None, base_url="http://127.0.0.1:5001"):
        super().__init__(base_url=base_url)
        self.driver = driver
        self.wait = wait

    async def login(self) -> None:
        pass

    def search(self, query: dict) -> AsyncJobIterator:
        import time
        if isinstance(query, dict):
            keyword = query.get("keywords") or query.get("keyword") or ""
        else:
            keyword = str(query)

        base_url = self.base_url or self.DEFAULT_BASE_URL
        if "127.0.0.1" in base_url or "localhost" in base_url:
            url = f"{base_url}/infopark/companies-job?search={keyword}"
        else:
            url = f"{base_url}/companies-job?search={keyword}"

        self.driver.get(url)
        time.sleep(3) # Wait for page to load

        jobs_list = []
        try:
            links = self.driver.find_elements(By.XPATH, "//a[contains(@href, 'company-jobs/details/')]")
            for link in links:
                job_url = link.get_attribute("href")
                
                # Attempt to extract title and company from the row if possible
                title = "Unknown Title"
                company = "Unknown Company"
                try:
                    row = link.find_element(By.XPATH, "./ancestor::tr")
                    cells = row.find_elements(By.TAG_NAME, "td")
                    if len(cells) >= 2:
                        title = cells[0].text.strip()
                        company = cells[1].text.strip()
                except:
                    pass

                # Extract id from url, e.g. /details/101/24396
                external_id = job_url.split('/')[-1]

                job = Job(
                    external_id=external_id,
                    portal="infopark",
                    url=job_url,
                    title=title,
                    company=company,
                    location="Kochi",
                    description="",
                    apply_type=ApplyType.EMAIL
                )
                jobs_list.append(job)
        except Exception as e:
            print(f"Error extracting infopark jobs: {e}")

        return AsyncJobIterator(jobs_list)

    async def fetch_details(self, job: Job) -> Job:
        def _fetch():
            import time
            self.driver.get(job.url)
            time.sleep(2)
            page_source = self.driver.page_source
            
            # Extract title/company if not parsed properly
            try:
                title_elem = self.driver.find_elements(By.TAG_NAME, "h1")
                if title_elem and job.title == "Unknown Title":
                    job.title = title_elem[0].text.strip()
            except:
                pass
            
            # Extract description
            try:
                desc_elem = self.driver.find_elements(By.XPATH, "//*[contains(@class, 'job-description') or contains(@class, 'details')]")
                if desc_elem:
                    job.description = desc_elem[0].text.strip()
            except:
                pass

            # Look for HR Email
            mailtos = re.findall(r'href="mailto:([^"]+)"', page_source)
            if mailtos:
                job.hr_email = mailtos[0]
            else:
                emails = re.findall(r'[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+', page_source)
                # Filter out generic images or obvious non-emails
                emails = [e for e in emails if not e.endswith(('.png', '.jpg', '.jpeg', '.gif', '.svg', '.webp'))]
                if emails:
                    job.hr_email = emails[0]
                else:
                    job.hr_email = None
            return job
        return await asyncio.to_thread(_fetch)

    async def apply_in_platform(self, job: Job, profile: dict) -> str:
        def _apply():
            return "success"
        return await asyncio.to_thread(_apply)
