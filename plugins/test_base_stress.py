import unittest
import asyncio
from typing import Any
from plugins.base import ApplyType, Job, PluginError, LoginError, SearchError, ApplyError

class TestBaseInterfaceStress(unittest.TestCase):
    
    # --- Target 1: Extreme or unexpected inputs to Job.from_dict ---
    
    def test_from_dict_with_none(self):
        """Passing None to from_dict should raise AttributeError."""
        with self.assertRaises(AttributeError):
            Job.from_dict(None)  # type: ignore

    def test_from_dict_missing_required_fields(self):
        """Missing required fields in dictionary should raise KeyError."""
        required_fields = ["external_id", "portal", "url", "title", "company"]
        base_data = {
            "external_id": "123",
            "portal": "linkedin",
            "url": "http://example.com",
            "title": "Software Engineer",
            "company": "Tech Corp"
        }
        for field_name in required_fields:
            data = base_data.copy()
            del data[field_name]
            with self.assertRaises(KeyError) as ctx:
                Job.from_dict(data)
            self.assertEqual(ctx.exception.args[0], field_name)

    def test_from_dict_non_hashable_apply_type(self):
        """Passing a dict or unhashable type as apply_type should raise TypeError (not ValueError)."""
        data = {
            "external_id": "123",
            "portal": "linkedin",
            "url": "http://example.com",
            "title": "Software Engineer",
            "company": "Tech Corp",
            "apply_type": {"nested": "type"}  # Unhashable type
        }
        # Since ApplyType(apply_type_val) will raise TypeError, and from_dict only catches ValueError,
        # this will propagate out as a TypeError.
        with self.assertRaises(TypeError):
            Job.from_dict(data)

    def test_from_dict_with_string_skills(self):
        """Passing a string to skills gets converted into list of characters (Python gotcha)."""
        data = {
            "external_id": "123",
            "portal": "linkedin",
            "url": "http://example.com",
            "title": "Software Engineer",
            "company": "Tech Corp",
            "skills": "Python"
        }
        job = Job.from_dict(data)
        # "Python" becomes ['P', 'y', 't', 'h', 'o', 'n']
        self.assertEqual(job.skills, ['P', 'y', 't', 'h', 'o', 'n'])

    def test_from_dict_with_non_iterable_skills(self):
        """Passing a non-iterable/non-sequence to skills (like int) raises TypeError."""
        data = {
            "external_id": "123",
            "portal": "linkedin",
            "url": "http://example.com",
            "title": "Software Engineer",
            "company": "Tech Corp",
            "skills": 12345
        }
        with self.assertRaises(TypeError):
            Job.from_dict(data)

    def test_from_dict_with_dict_skills(self):
        """Passing a dict to skills results in a list of its keys."""
        data = {
            "external_id": "123",
            "portal": "linkedin",
            "url": "http://example.com",
            "title": "Software Engineer",
            "company": "Tech Corp",
            "skills": {"python": True, "java": False}
        }
        job = Job.from_dict(data)
        self.assertEqual(sorted(job.skills), ["java", "python"])

    def test_from_dict_with_none_values_for_required(self):
        """Passing None for required string fields results in Job instance with None values (no type checking)."""
        data = {
            "external_id": None,
            "portal": None,
            "url": None,
            "title": None,
            "company": None
        }
        job = Job.from_dict(data)  # type: ignore
        self.assertIsNone(job.external_id)
        self.assertIsNone(job.portal)
        self.assertIsNone(job.url)
        self.assertIsNone(job.title)
        self.assertIsNone(job.company)

    # --- Target 2: Deep nested skills mutations and lists of different types ---

    def test_skills_shallow_copy_mutation(self):
        """Mutating a nested list/dictionary inside the skills list propagates to Job.skills."""
        nested_list = ["Django", "Flask"]
        nested_dict = {"database": "Postgres"}
        data = {
            "external_id": "123",
            "portal": "linkedin",
            "url": "http://example.com",
            "title": "Software Engineer",
            "company": "Tech Corp",
            "skills": [nested_list, nested_dict]
        }
        job = Job.from_dict(data)
        
        # Verify shallow copy holds references to original nested structures
        self.assertIs(job.skills[0], nested_list)
        self.assertIs(job.skills[1], nested_dict)

        # Mutate nested elements in data
        nested_list.append("FastAPI")
        nested_dict["cache"] = "Redis"

        # Verify Job.skills got mutated too
        self.assertIn("FastAPI", job.skills[0])
        self.assertEqual(job.skills[1]["cache"], "Redis")

    def test_skills_mixed_types(self):
        """Skills list can hold any arbitrary data types without validation."""
        mixed_skills = ["Python", 42, 3.14, True, None, object()]
        data = {
            "external_id": "123",
            "portal": "linkedin",
            "url": "http://example.com",
            "title": "Software Engineer",
            "company": "Tech Corp",
            "skills": mixed_skills
        }
        job = Job.from_dict(data)
        self.assertEqual(job.skills, mixed_skills)

    def test_to_dict_reference_leak(self):
        """Mutating the skills list in the serialized dict mutates the original Job instance."""
        job = Job(
            external_id="123",
            portal="linkedin",
            url="http://example.com",
            title="Software Engineer",
            company="Tech Corp",
            skills=["Python", "Go"]
        )
        job_dict = job.to_dict()
        self.assertIs(job_dict["skills"], job.skills)
        job_dict["skills"].append("Rust")
        self.assertIn("Rust", job.skills)

    # --- Target 3: Exception hierarchy propagation ---

    def test_exception_catch_behavior(self):
        """Verify subclass exceptions are caught by their parent exceptions."""
        
        # Test LoginError
        try:
            raise LoginError("Auth failed")
        except PluginError as e:
            self.assertIsInstance(e, LoginError)
            self.assertEqual(str(e), "Auth failed")
        except Exception:
            self.fail("LoginError should have been caught by PluginError")

        # Test SearchError
        try:
            raise SearchError("Search failed")
        except PluginError as e:
            self.assertIsInstance(e, SearchError)
            self.assertEqual(str(e), "Search failed")
        except Exception:
            self.fail("SearchError should have been caught by PluginError")

        # Test ApplyError
        try:
            raise ApplyError("Apply failed")
        except PluginError as e:
            self.assertIsInstance(e, ApplyError)
            self.assertEqual(str(e), "Apply failed")
        except Exception:
            self.fail("ApplyError should have been caught by PluginError")

    def test_exception_differentiation(self):
        """Verify catching specific exceptions does not catch others."""
        with self.assertRaises(LoginError):
            try:
                raise LoginError("Auth failed")
            except ApplyError:
                self.fail("ApplyError should not catch LoginError")

        with self.assertRaises(SearchError):
            try:
                raise SearchError("Search failed")
            except LoginError:
                self.fail("LoginError should not catch SearchError")


if __name__ == "__main__":
    unittest.main()
