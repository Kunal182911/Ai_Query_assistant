"""
Pytest configuration for the BI Assistant project.

Provides an autouse session-scoped fixture that cleans up the
temporary MEDIA_ROOT directory after all tests finish running.
Test-generated chart PNGs, PDFs, and uploaded files all write
inside this temporary directory thanks to the MEDIA_ROOT override
in config/settings.py.
"""
import shutil
import pytest
from django.conf import settings


@pytest.fixture(autouse=True, scope="session")
def cleanup_media_after_tests():
    """
    Session-scoped fixture that deletes the temporary MEDIA_ROOT
    directory after the full test session ends.
    """
    yield
    shutil.rmtree(settings.MEDIA_ROOT, ignore_errors=True)