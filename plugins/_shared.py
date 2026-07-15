"""
plugins/_shared.py

Shared utilities used by multiple job portal plugins.
"""
import re


class AsyncJobIterator(list):
    """
    Subclasses list to support both synchronous list methods
    (len, indexing, iteration) and async iterator protocol
    (__aiter__, __anext__) for use in 'async for job in plugin.search()'.
    """
    def __init__(self, items=None):
        super().__init__(items or [])
        self._index = 0

    def __aiter__(self):
        self._index = 0
        return self

    async def __anext__(self):
        if self._index >= len(self):
            raise StopAsyncIteration
        item = self[self._index]
        self._index += 1
        return item


def extract_emails(page_source: str) -> list:
    """Extract email addresses from HTML page source, filtering image extensions."""
    emails = re.findall(r'[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+', page_source)
    return [e for e in emails if not e.endswith(
        ('.png', '.jpg', '.jpeg', '.gif', '.svg', '.webp', '.ico')
    )]


def extract_mailto(page_source: str) -> list:
    """Extract emails from mailto: href attributes."""
    return re.findall(r'href="mailto:([^"]+)"', page_source)
