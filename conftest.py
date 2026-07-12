import shutil

import pytest
from django.conf import settings


@pytest.fixture(autouse=True, scope="session")
def cleanup_media_after_tests():
    yield
    shutil.rmtree(settings.MEDIA_ROOT, ignore_errors=True)
