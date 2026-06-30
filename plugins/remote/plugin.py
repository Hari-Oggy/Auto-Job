import re
from typing import List, Dict, AsyncIterator
from selenium.webdriver.common.by import By
from plugins.base import JobSourcePlugin, Job, ApplyType

class RemotePlugin(JobSourcePlugin):
    def __init__(self, driver, wait=None, base_url="http://127.0.0.1:5001", selectors: Dict[str, str] = None):
        super().__init__(base_url=base_url)
        self.driver = driver
        self.wait = wait
        self.selectors = selectors or {
            "job_container": ".job-item",
            "title": ".job-title",
            "company": ".job-company",
            "link": ".job-link"
        }

    async def login(self) -> None:
        pass

    async def search(self, query: dict) -> AsyncIterator[Job]:
        # Validate that the selectors have required keys
        required_keys = ["job_container", "title", "company", "link"]
        for key in required_keys:
            if key not in self.selectors or not self.selectors[key]:
                raise ValueError(f"Remote selector configuration error: Missing key '{key}'")

        search_str = query.get("keywords", "")
        url = f"{self.base_url}/remote/jobs?search={search_str}"
        self.driver.get(url)

        try:
            containers = self.driver.find_elements(By.CSS_SELECTOR, self.selectors["job_container"])
        except Exception as e:
            raise ValueError(f"Remote selector configuration error: Invalid container selector: {e}")

        for container in containers:
            try:
                title_elem = container.find_element(By.CSS_SELECTOR, self.selectors["title"])
                title = title_elem.text.strip()
            except Exception as e:
                raise ValueError(f"Remote selector configuration error: Title element not found or invalid: {e}")

            try:
                company_elem = container.find_element(By.CSS_SELECTOR, self.selectors["company"])
                company = company_elem.text.strip()
            except Exception as e:
                raise ValueError(f"Remote selector configuration error: Company element not found or invalid: {e}")

            try:
                link_elem = container.find_element(By.CSS_SELECTOR, self.selectors["link"])
                job_url = link_elem.get_attribute("href")
            except Exception as e:
                raise ValueError(f"Remote selector configuration error: Link element not found or invalid: {e}")

            if not job_url:
                raise ValueError("Remote selector configuration error: Link element has no href")

            match = re.search(r'/job/([^/]+)', job_url)
            external_id = match.group(1) if match else job_url.split('/')[-1]

            job = Job(
                external_id=external_id,
                portal="remote",
                url=job_url,
                title=title,
                company=company,
                location="Remote",
                description="",
                apply_type=ApplyType.EXTERNAL_LINK,
                apply_url=job_url
            )
            yield job

    async def fetch_details(self, job: Job) -> Job:
        self.driver.get(job.url)
        page_source = self.driver.page_source
        emails = re.findall(r'[\w\.-]+@[\w\.-]+\.\w+', page_source)
        if emails:
            job.hr_email = emails[0]
            job.apply_type = ApplyType.EMAIL
        else:
            job.hr_email = None
            job.apply_type = ApplyType.EXTERNAL_LINK
            job.apply_url = job.url
        return job

    async def apply_in_platform(self, job: Job, profile: dict) -> str:
        return "success"

