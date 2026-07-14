"""
ActionExecutor — translates JSON action dicts into Selenium operations.
"""

from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait, Select
from selenium.webdriver.support import expected_conditions as EC
import time
import os


class ActionExecutor:
    """Executes browser actions dispatched by the AI planner."""

    def __init__(self, driver):
        self.driver = driver
        self.wait = WebDriverWait(driver, 10)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def execute(self, action: dict) -> str:
        """
        Execute a single action dict and return a human-readable result string.
        """
        action_type = action.get("action", "")
        dispatch = {
            "click": lambda: self._click(action["selector"]),
            "fill": lambda: self._fill(action["selector"], action["value"]),
            "select_dropdown": lambda: self._select_dropdown(action["selector"], action["value"]),
            "upload_file": lambda: self._upload_file(action["selector"], action["filePath"]),
            "check": lambda: self._check(action["selector"]),
            "fill_form": lambda: self._fill_form(action["fields"]),
        }

        handler = dispatch.get(action_type)
        if handler is None:
            return f"Unknown action type: {action_type}"

        try:
            return handler()
        except Exception as e:
            return f"Error executing '{action_type}': {e}"

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _scroll_into_view(self, element):
        """Scroll an element into the viewport."""
        self.driver.execute_script(
            "arguments[0].scrollIntoView({block: 'center', behavior: 'instant'});",
            element,
        )
        time.sleep(0.3)

    def _find(self, selector: str):
        """Wait for and return an element matching the CSS selector."""
        element = self.wait.until(
            EC.presence_of_element_located((By.CSS_SELECTOR, selector))
        )
        return element

    # ------------------------------------------------------------------
    # Action implementations
    # ------------------------------------------------------------------

    def _click(self, selector: str) -> str:
        """Scroll into view, try native click, fallback to JS click."""
        element = self._find(selector)
        self._scroll_into_view(element)
        try:
            element.click()
        except Exception:
            # Fallback: JS click for obscured / overlay-covered elements
            self.driver.execute_script("arguments[0].click();", element)
        return f"Clicked: {selector}"

    def _human_type(self, element, text: str) -> None:
        """Type text character by character with human-like delays (copied from AutoApply)."""
        import random
        for char in text:
            element.send_keys(char)
            time.sleep(random.uniform(0.03, 0.08))

    def _fill(self, selector: str, value: str) -> str:
        """Scroll into view, clear existing text, type new value with human delays."""
        element = self._find(selector)
        self._scroll_into_view(element)
        try:
            element.clear()
        except Exception:
            # Some fields don't support .clear(); select-all + delete instead
            element.send_keys(Keys.CONTROL + "a")
            element.send_keys(Keys.DELETE)
        
        self._human_type(element, value)
        return f"Filled '{selector}' with '{value}'"

    def _select_dropdown(self, selector: str, value: str) -> str:
        """
        Detect native <select> vs custom dropdown and handle accordingly.

        Strategy:
        1. Native <select> → use Selenium Select class.
        2. Custom .ui.dropdown → click search input, type value, press Enter.
        3. Fallback → inject value via JavaScript.
        """
        element = self._find(selector)
        self._scroll_into_view(element)

        # --- Native <select> ---
        if element.tag_name.lower() == "select":
            try:
                sel = Select(element)
                sel.select_by_visible_text(value)
                return f"Selected '{value}' from native <select> '{selector}'"
            except Exception:
                # Try by value attribute as fallback
                try:
                    sel.select_by_value(value)
                    return f"Selected value='{value}' from native <select> '{selector}'"
                except Exception:
                    pass

        # --- Custom .ui.dropdown (Semantic UI / similar) ---
        try:
            # Look for a search input inside the dropdown container
            search_input = element.find_element(By.CSS_SELECTOR, "input.search, input[type='search']")
            search_input.click()
            time.sleep(0.3)
            search_input.clear()
            search_input.send_keys(value)
            time.sleep(0.5)
            search_input.send_keys(Keys.ENTER)
            return f"Selected '{value}' via custom dropdown search on '{selector}'"
        except Exception:
            pass

        # --- Fallback: JS value injection ---
        try:
            self.driver.execute_script(
                """
                var el = document.querySelector(arguments[0]);
                if (el) {
                    el.value = arguments[1];
                    el.dispatchEvent(new Event('change', {bubbles: true}));
                    el.dispatchEvent(new Event('input', {bubbles: true}));
                }
                """,
                selector,
                value,
            )
            return f"Set '{selector}' to '{value}' via JS fallback"
        except Exception as e:
            return f"Failed to select dropdown '{selector}': {e}"

    def _upload_file(self, selector: str, file_path: str) -> str:
        """Validate the file path exists and send it to the file input."""
        if not os.path.isfile(file_path):
            return f"File not found: {file_path}"

        element = self._find(selector)
        self._scroll_into_view(element)
        abs_path = os.path.abspath(file_path)
        try:
            element.send_keys(abs_path)
            return f"Uploaded '{file_path}' to '{selector}'"
        except Exception:
            try:
                # Make hidden file inputs visible
                self.driver.execute_script(
                    "arguments[0].style.display = 'block';"
                    "arguments[0].style.visibility = 'visible';"
                    "arguments[0].style.opacity = 1;",
                    element
                )
                element.send_keys(abs_path)
                return f"Uploaded '{file_path}' to '{selector}' via JS visibility fallback"
            except Exception as e:
                return f"Failed to upload '{file_path}' to '{selector}': {e}"

    def _check(self, selector: str) -> str:
        """Click a checkbox / radio only if it is not already selected."""
        element = self._find(selector)
        self._scroll_into_view(element)
        if not element.is_selected():
            try:
                element.click()
            except Exception:
                self.driver.execute_script("arguments[0].click();", element)
            return f"Checked: {selector}"
        return f"Already checked: {selector}"

    def _fill_form(self, fields: list) -> str:
        """Batch-fill a list of fields, dispatching each to the right handler."""
        results = []
        for field in fields:
            selector = field["selector"]
            field_type = field.get("type", "fill")
            value = field.get("value", "")

            try:
                if field_type == "fill":
                    result = self._fill(selector, value)
                elif field_type == "select":
                    result = self._select_dropdown(selector, value)
                elif field_type == "check":
                    result = self._check(selector)
                elif field_type == "click":
                    result = self._click(selector)
                else:
                    result = f"Unknown field type '{field_type}' for '{selector}'"
                results.append(result)
            except Exception as e:
                results.append(f"Error on '{selector}': {e}")

        return " | ".join(results)
