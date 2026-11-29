import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))


import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def english_by_default():
    """Each test starts in English; Arabic tests switch on their own."""
    from core import i18n
    i18n.set_lang("en")
    yield
    i18n.set_lang("en")
