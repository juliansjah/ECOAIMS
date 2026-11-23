import os
import sys

from slowapi import Limiter
from slowapi.util import get_remote_address

limiter = Limiter(key_func=get_remote_address)
if "pytest" in sys.modules or os.getenv("PYTEST_CURRENT_TEST"):
    limiter.enabled = False
