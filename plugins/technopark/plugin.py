import json
import re
from typing import List, AsyncIterator
from selenium.webdriver.common.by import By
from plugins.base import JobSourcePlugin, Job, ApplyType

class TechnoparkPlugin(JobSourcePlugin):
    name = "technopark"
    def __init__(self, driver, wait=None, base_url="https://technopark.org"):
        super().__init__(base_url=base_url)
        self.driver = driver
        self.wait = wait

    async def login(self) -> None:
        pass

    async def search(self, query: dict) -> AsyncIterator[Job]:
        import time
        search_str = query.get("keywords", "")
        # Assuming the search page supports URL query params or we just scrape the main job page
        url = f"{self.base_url}/job-search"
        self.driver.get(url)
        time.sleep(3) # Wait for page and any JS loading

        try:
            # First, try to enter search keyword if there's an input box
            inputs = self.driver.find_elements(By.TAG_NAME, "input")
            search_input = None
            for i in inputs:
                if 'search' in (i.get_attribute('placeholder') or '').lower() or 'job' in (i.get_attribute('placeholder') or '').lower():
                    search_input = i
                    break
            
            if search_input and search_str:
                search_input.clear()
                search_input.send_keys(search_str)
                # optionally submit or wait for auto-filter
                time.sleep(2)
        except Exception:
            pass

        try:
            links = self.driver.find_elements(By.XPATH, "//a[contains(@href, 'job-details/')]")
            
            for link in links:
                job_url = link.get_attribute("href")
                
                # We can't rely on JSON anymore, so we use the URL or text
                title = link.text.strip().split('\n')[0] if link.text else "Unknown Title"
                company = "Unknown Company"
                # Some basic extraction from the text block
                if link.text and 'Posted On' in link.text:
                    lines = link.text.strip().split('\n')
                    # Usually: [Title, Closing Date, Company Name, Posted On]
                    if len(lines) >= 3:
                        company = lines[-2]
                
                external_id = job_url.split('/')[-1].split('?')[0] # remove query params
                
                # Simple filter by keyword since we don't know if the frontend search actually filtered
                if search_str and search_str.lower() not in title.lower() and search_str.lower() not in company.lower():
                    continue

                job = Job(
                    external_id=external_id,
                    portal="technopark",
                    url=job_url,
                    title=title,
                    company=company,
                    location="Trivandrum",
                    description="",
                    apply_type=ApplyType.EMAIL
                )
                yield job
        except Exception as e:
            print(f"Error scraping technopark jobs: {e}")


    async def fetch_details(self, job: Job) -> Job:
        import time
        self.driver.get(job.url)
        time.sleep(2)
        page_source = self.driver.page_source
        
        try:
            desc_elem = self.driver.find_elements(By.XPATH, "//*[contains(@class, 'job-description') or contains(@class, 'details')]")
            if desc_elem:
                job.description = desc_elem[0].text.strip()
        except:
            pass

        # Check for external apply links
        try:
            apply_links = self.driver.find_elements(By.XPATH, "//a[contains(translate(text(), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'apply')]")
            for link in apply_links:
                href = link.get_attribute("href")
                if href and "mailto:" not in href and "technopark" not in href:
                    job.apply_url = href
                    job.apply_type = ApplyType.EXTERNAL_LINK
                    break
        except:
            pass

        if job.apply_type == ApplyType.UNSUPPORTED:
            # Look for mailto: or plain text email
            mailtos = re.findall(r'href="mailto:([^"]+)"', page_source)
            if mailtos:
                job.hr_email = mailtos[0]
                job.apply_type = ApplyType.EMAIL
            else:
                emails = re.findall(r'[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+', page_source)
                emails = [e for e in emails if not e.endswith(('.png', '.jpg', '.jpeg', '.gif', '.svg', '.webp'))]
                if emails:
                    job.hr_email = emails[0]
                    job.apply_type = ApplyType.EMAIL
                else:
                    job.hr_email = None
        return job

    async def apply_in_platform(self, job: Job, profile: dict) -> str:
        return "success"

