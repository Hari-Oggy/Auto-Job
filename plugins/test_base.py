import unittest
import asyncio
from typing import AsyncIterator
from plugins.base import ApplyType, Job, JobSourcePlugin, PluginError, LoginError, SearchError, ApplyError

class DummyPlugin(JobSourcePlugin):
    name = "dummy"
    DEFAULT_BASE_URL = "http://example.com"

    async def login(self) -> None:
        pass

    async def search(self, query: dict) -> AsyncIterator[Job]:
        yield Job(
            external_id="1",
            portal="dummy",
            url="http://example.com/1",
            title="title",
            company="company"
        )

    async def fetch_details(self, job: Job) -> Job:
        job.description = "Fetched details"
        return job

    async def apply_in_platform(self, job: Job, profile: dict) -> str:
        return "applied"


class TestBaseInterface(unittest.TestCase):
    def test_apply_type_enum(self):
        self.assertEqual(ApplyType.IN_PLATFORM, "in_platform")
        self.assertEqual(ApplyType.EMAIL, "email")
        self.assertEqual(ApplyType.HYBRID, "hybrid")
        self.assertEqual(ApplyType.EXTERNAL_LINK, "external_link")
        self.assertEqual(ApplyType.UNSUPPORTED, "unsupported")

    def test_job_dataclass_defaults(self):
        job = Job(
            external_id="123",
            portal="test_portal",
            url="http://test.com/job/123",
            title="Software Engineer",
            company="Acme Corp"
        )
        self.assertEqual(job.external_id, "123")
        self.assertEqual(job.portal, "test_portal")
        self.assertEqual(job.url, "http://test.com/job/123")
        self.assertEqual(job.title, "Software Engineer")
        self.assertEqual(job.company, "Acme Corp")
        self.assertIsNone(job.location)
        self.assertIsNone(job.description)
        self.assertEqual(job.skills, [])
        self.assertIsNone(job.experience)
        self.assertIsNone(job.posted_at)
        self.assertEqual(job.apply_type, ApplyType.UNSUPPORTED)
        self.assertIsNone(job.hr_email)
        self.assertIsNone(job.apply_url)

    def test_job_serialization(self):
        job = Job(
            external_id="123",
            portal="test_portal",
            url="http://test.com/job/123",
            title="Software Engineer",
            company="Acme Corp",
            location="Remote",
            description="Best job",
            skills=["Python", "Go"],
            experience="3 years",
            posted_at="2026-06-30",
            apply_type=ApplyType.EMAIL,
            hr_email="hr@test.com",
            apply_url="http://test.com/apply"
        )

        job_dict = job.to_dict()
        self.assertEqual(job_dict["external_id"], "123")
        self.assertEqual(job_dict["apply_type"], "email")
        self.assertEqual(job_dict["skills"], ["Python", "Go"])

        deserialized = Job.from_dict(job_dict)
        self.assertEqual(deserialized.external_id, "123")
        self.assertEqual(deserialized.portal, "test_portal")
        self.assertEqual(deserialized.apply_type, ApplyType.EMAIL)
        self.assertEqual(deserialized.skills, ["Python", "Go"])

        # Verify that copying skills list prevents reference sharing
        job_dict["skills"].append("Rust")
        self.assertNotIn("Rust", deserialized.skills)

    def test_exceptions_hierarchy(self):
        self.assertTrue(issubclass(LoginError, PluginError))
        self.assertTrue(issubclass(SearchError, PluginError))
        self.assertTrue(issubclass(ApplyError, PluginError))
        self.assertTrue(issubclass(PluginError, Exception))

    def test_plugin_base_url_resolution(self):
        # Override URL passed
        plugin_override = DummyPlugin(base_url="http://mock-server.local")
        self.assertEqual(plugin_override.base_url, "http://mock-server.local")

        # Fallback to default
        plugin_default = DummyPlugin()
        self.assertEqual(plugin_default.base_url, "http://example.com")

        # Empty string override respected
        plugin_empty = DummyPlugin(base_url="")
        self.assertEqual(plugin_empty.base_url, "")

    def test_dummy_plugin_methods(self):
        plugin = DummyPlugin()
        
        # Test login
        asyncio.run(plugin.login())
        
        # Test search
        async def run_search():
            jobs = []
            async for job in plugin.search({"keyword": "Python"}):
                jobs.append(job)
            return jobs
            
        jobs = asyncio.run(run_search())
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0].external_id, "1")
        self.assertEqual(jobs[0].portal, "dummy")
        
        # Test fetch_details
        job = jobs[0]
        fetched_job = asyncio.run(plugin.fetch_details(job))
        self.assertEqual(fetched_job.description, "Fetched details")
        
        # Test apply_in_platform
        result = asyncio.run(plugin.apply_in_platform(job, {"name": "Test"}))
        self.assertEqual(result, "applied")


if __name__ == "__main__":
    unittest.main()
