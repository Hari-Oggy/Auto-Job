import sys
import os
import subprocess
import time
import urllib.request
import unittest
import asyncio

# Ensure project root is in sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

# Pre-override config settings to avoid popups and downloader delay
import config.settings
config.settings.run_in_background = True
config.settings.stealth_mode = False
config.settings.safe_mode = True

# Mock pyautogui to prevent blocking GUI alerts in headless test environments
from unittest.mock import MagicMock
sys.modules['pyautogui'] = MagicMock()

# Now import the driver and wait from open_chrome
from modules.open_chrome import driver, wait

# Import plugins
from plugins.base import ApplyType, Job
from plugins.technopark.plugin import TechnoparkPlugin
from plugins.infopark.plugin import InfoparkPlugin
from plugins.remote.plugin import RemotePlugin

# Global process reference for cleanup
server_process = None

def start_mock_server():
    global server_process
    print("Starting Flask Mock Server...")
    # On Windows, we should make sure we launch the subprocess in a new process group or simple popen
    server_process = subprocess.Popen([sys.executable, "tests/mock_server.py"])
    
    # Wait for the mock server to start and become responsive
    url = "http://127.0.0.1:5001/api/paginated-jobs?search=empty"
    start_time = time.time()
    while time.time() - start_time < 10:
        try:
            with urllib.request.urlopen(url) as response:
                if response.status == 200:
                    print("Flask Mock Server is active on port 5001.")
                    return True
        except Exception:
            pass
        time.sleep(0.5)
    return False

class E2EMultiPortalTest(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.driver = driver
        cls.wait = wait

    async def test_tier1_launch_chrome(self):
        """Tier 1: Launch Chrome successfully and navigate to mock server."""
        self.assertIsNotNone(self.driver, "WebDriver should not be None")
        self.driver.get("http://127.0.0.1:5001/api/paginated-jobs?search=empty")
        body_text = self.driver.find_element("tag name", "body").text
        self.assertIn("jobs", body_text)

    async def test_tier1_technopark_list_scraping(self):
        """Tier 1: Technopark list scraping parses job details."""
        plugin = TechnoparkPlugin(self.driver, self.wait)
        jobs = []
        async for job in plugin.search({"keywords": "Python"}):
            jobs.append(job)
        self.assertTrue(len(jobs) > 0, "Should find jobs")
        job = jobs[0]
        self.assertEqual(job.external_id, "tp1")
        self.assertEqual(job.title, "Technopark Python Developer")
        self.assertEqual(job.company, "TP Company A")
        self.assertEqual(job.url, "http://127.0.0.1:5001/technopark/job/tp1")

    async def test_tier1_technopark_detail_scraping(self):
        """Tier 1: Technopark detail scraping extracts recruiter email."""
        plugin = TechnoparkPlugin(self.driver, self.wait)
        
        # Test case 1: Email in plain text
        job1 = Job("tp1", "technopark", "http://127.0.0.1:5001/technopark/job/tp1", "", "", "", "", ApplyType.EMAIL)
        updated_job1 = await plugin.fetch_details(job1)
        self.assertEqual(updated_job1.hr_email, "hr@company.com")

        # Test case 2: Email in mailto link
        job2 = Job("tp2", "technopark", "http://127.0.0.1:5001/technopark/job/tp2", "", "", "", "", ApplyType.EMAIL)
        updated_job2 = await plugin.fetch_details(job2)
        self.assertEqual(updated_job2.hr_email, "recruiter@tech.com")

    async def test_tier1_infopark_list_scraping(self):
        """Tier 1: Infopark list scraping parses jobs from table."""
        plugin = InfoparkPlugin(self.driver, self.wait)
        jobs = []
        async for job in plugin.search({"keywords": "Python"}):
            jobs.append(job)
        self.assertTrue(len(jobs) > 0, "Should find jobs")
        job = jobs[0]
        self.assertEqual(job.external_id, "ip1")
        self.assertEqual(job.title, "Infopark Python Dev")
        self.assertEqual(job.company, "IP Company A")

    async def test_tier1_infopark_detail_scraping(self):
        """Tier 1: Infopark detail scraping extracts email."""
        plugin = InfoparkPlugin(self.driver, self.wait)
        job = Job("ip1", "infopark", "http://127.0.0.1:5001/infopark/job/ip1", "", "", "", "", ApplyType.EMAIL)
        updated_job = await plugin.fetch_details(job)
        self.assertEqual(updated_job.hr_email, "jobs@infopark.com")

    async def test_tier1_remote_template_scraping(self):
        """Tier 1: Remote template plugin parses jobs using configured selectors."""
        # Using default selectors
        plugin = RemotePlugin(self.driver, self.wait)
        jobs = []
        async for job in plugin.search({"keywords": "Remote"}):
            jobs.append(job)
        self.assertTrue(len(jobs) > 0, "Should find remote jobs")
        job = jobs[0]
        self.assertEqual(job.external_id, "rem1")
        self.assertEqual(job.title, "Remote Fullstack Dev")
        self.assertEqual(job.company, "Remote Co")
        
        # Test detail scraping for Remote
        updated_job = await plugin.fetch_details(job)
        self.assertEqual(updated_job.hr_email, "careers@remote.com")
        self.assertEqual(updated_job.apply_type, ApplyType.EMAIL)

    async def test_tier2_empty_search_results(self):
        """Tier 2: Empty search results handling across portals."""
        # Technopark empty search
        tp_plugin = TechnoparkPlugin(self.driver, self.wait)
        tp_jobs = []
        async for job in tp_plugin.search({"keywords": "empty"}):
            tp_jobs.append(job)
        self.assertEqual(len(tp_jobs), 0)

        # Infopark empty search
        ip_plugin = InfoparkPlugin(self.driver, self.wait)
        ip_jobs = []
        async for job in ip_plugin.search({"keywords": "empty"}):
            ip_jobs.append(job)
        self.assertEqual(len(ip_jobs), 0)

        # Remote empty search
        rem_plugin = RemotePlugin(self.driver, self.wait)
        rem_jobs = []
        async for job in rem_plugin.search({"keywords": "empty"}):
            rem_jobs.append(job)
        self.assertEqual(len(rem_jobs), 0)

    async def test_tier2_malformed_api_json(self):
        """Tier 2: Malformed API JSON responses should raise ValueError."""
        plugin = TechnoparkPlugin(self.driver, self.wait)
        # 1. jobs is not a list
        with self.assertRaises(ValueError):
            async for job in plugin.search({"keywords": "malformed"}):
                pass
        # 2. invalid json syntax
        with self.assertRaises(ValueError):
            async for job in plugin.search({"keywords": "badjson"}):
                pass

    async def test_tier2_missing_recruiter_email(self):
        """Tier 2: Missing recruiter email on detail page is handled gracefully (returns None)."""
        plugin = TechnoparkPlugin(self.driver, self.wait)
        job = Job("tp3", "technopark", "http://127.0.0.1:5001/technopark/job/tp3", "", "", "", "", ApplyType.EMAIL)
        updated_job = await plugin.fetch_details(job)
        self.assertIsNone(updated_job.hr_email)

    async def test_tier2_incomplete_infopark_columns(self):
        """Tier 2: Incomplete/missing table columns on Infopark raises ValueError."""
        plugin = InfoparkPlugin(self.driver, self.wait)
        with self.assertRaises(ValueError):
            async for job in plugin.search({"keywords": "incomplete"}):
                pass

    async def test_tier2_remote_selector_configuration_error(self):
        """Tier 2: Remote selector configuration error handling."""
        # 1. Missing keys in selector config
        invalid_selectors_1 = {"job_container": ".job-item"}  # missing title, company, link
        plugin1 = RemotePlugin(self.driver, self.wait, selectors=invalid_selectors_1)
        with self.assertRaises(ValueError):
            async for job in plugin1.search({"keywords": "Remote"}):
                pass

        # 2. Invalid CSS selector causing element lookup error
        invalid_selectors_2 = {
            "job_container": ".job-item",
            "title": "invalid:::css",
            "company": ".job-company",
            "link": ".job-link"
        }
        plugin2 = RemotePlugin(self.driver, self.wait, selectors=invalid_selectors_2)
        with self.assertRaises(ValueError):
            async for job in plugin2.search({"keywords": "Remote"}):
                pass

    async def test_tier3_sequential_scraping_same_session(self):
        """Tier 3: Run scraping on multiple portals sequentially in the same browser session."""
        tp_plugin = TechnoparkPlugin(self.driver, self.wait)
        ip_plugin = InfoparkPlugin(self.driver, self.wait)
        rem_plugin = RemotePlugin(self.driver, self.wait)

        tp_jobs = []
        async for job in tp_plugin.search({"keywords": "Python"}):
            tp_jobs.append(job)
        self.assertGreater(len(tp_jobs), 0)

        ip_jobs = []
        async for job in ip_plugin.search({"keywords": "Python"}):
            ip_jobs.append(job)
        self.assertGreater(len(ip_jobs), 0)

        rem_jobs = []
        async for job in rem_plugin.search({"keywords": "Remote"}):
            rem_jobs.append(job)
        self.assertGreater(len(rem_jobs), 0)

        # Session should still be active and usable
        self.driver.get("http://127.0.0.1:5001/api/paginated-jobs?search=empty")
        self.assertIn("jobs", self.driver.find_element("tag name", "body").text)

    async def test_tier3_search_parameter_propagation(self):
        """Tier 3: Search parameter propagation to the mock server."""
        # Technopark: Search for Frontend -> should only match "Frontend"
        tp_plugin = TechnoparkPlugin(self.driver, self.wait)
        tp_jobs = []
        async for job in tp_plugin.search({"keywords": "Frontend"}):
            tp_jobs.append(job)
        self.assertEqual(len(tp_jobs), 1)
        self.assertEqual(tp_jobs[0].title, "Technopark Frontend Engineer")

        # Infopark: Search for QA -> verify current URL contains search=QA
        ip_plugin = InfoparkPlugin(self.driver, self.wait)
        async for job in ip_plugin.search({"keywords": "QA"}):
            pass
        self.assertIn("search=QA", self.driver.current_url)

    async def test_tier4_real_world_application_workload(self):
        """Tier 4: Simulate a complete job scraping and data validation run for multiple portals using asyncio."""
        tp_plugin = TechnoparkPlugin(self.driver, self.wait)
        ip_plugin = InfoparkPlugin(self.driver, self.wait)
        rem_plugin = RemotePlugin(self.driver, self.wait)

        plugins = [tp_plugin, ip_plugin, rem_plugin]
        
        async def run_pipeline():
            all_scraped_jobs = []
            for plugin in plugins:
                # 1. Search jobs
                jobs = []
                async for job in plugin.search({"keywords": "Python"}):
                    jobs.append(job)
                # 2. Fetch details sequentially to avoid concurrent Selenium calls
                processed_jobs = []
                for job in jobs:
                    details = await plugin.fetch_details(job)
                    processed_jobs.append(details)
                all_scraped_jobs.extend(processed_jobs)
            return all_scraped_jobs

        # Run the async workload
        jobs = await run_pipeline()

        # Validate results
        self.assertGreater(len(jobs), 0, "Pipeline should scrape at least one job")
        for job in jobs:
            self.assertIsNotNone(job.title, "Job title cannot be None")
            self.assertIsNotNone(job.company, "Job company cannot be None")
            self.assertIsNotNone(job.url, "Job url cannot be None")
            self.assertIsNotNone(job.external_id, "Job external_id cannot be None")
            if job.hr_email:
                self.assertIn("@", job.hr_email, "Email should be valid format if present")
            
        print(f"\n--- Tier 4 Workload Summary ---")
        print(f"Total jobs successfully scraped & validated: {len(jobs)}")
        for j in jobs:
            print(f"- [{j.portal.upper()}] {j.title} at {j.company} (Email: {j.hr_email})")

def cleanup():
    # Teardown the browser
    print("Quitting Selenium Chrome driver...")
    try:
        driver.quit()
    except Exception as e:
        print(f"Error quitting driver: {e}")

    # Teardown the mock server
    print("Stopping Flask Mock Server...")
    if server_process:
        try:
            req = urllib.request.Request("http://127.0.0.1:5001/shutdown", data=b"", method="POST")
            with urllib.request.urlopen(req) as resp:
                print(resp.read().decode())
        except Exception:
            pass
        
        try:
            server_process.terminate()
            server_process.wait(timeout=2)
        except Exception:
            try:
                server_process.kill()
            except Exception:
                pass
    print("Cleanup completed.")

if __name__ == '__main__':
    if not start_mock_server():
        sys.exit(1)
        
    try:
        suite = unittest.TestLoader().loadTestsFromTestCase(E2EMultiPortalTest)
        runner = unittest.TextTestRunner(verbosity=2)
        result = runner.run(suite)
        if not result.wasSuccessful():
            sys.exit(1)
        else:
            sys.exit(0)
    finally:
        cleanup()

