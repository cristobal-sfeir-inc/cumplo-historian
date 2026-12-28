"""Environment-backed constants for cumplo-historian."""

import os

from dotenv import load_dotenv

load_dotenv()

# Basics
PROJECT_ID = os.getenv("PROJECT_ID", "")
LOG_FORMAT = "\n%(levelname)s: %(message)s"
IS_TESTING = bool(os.getenv("IS_TESTING"))

# Firestore
MARKET_DATABASE = os.getenv("MARKET_DATABASE", "market")
