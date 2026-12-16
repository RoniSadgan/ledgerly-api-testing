"""Settings for the API, read from environment variables.

docker-compose.yml sets these from the .env file.
"""

import os

# os.environ[...] fails at startup if the setting is missing, so a broken setup shows early.
DATABASE_URL = os.environ["DATABASE_URL"]
