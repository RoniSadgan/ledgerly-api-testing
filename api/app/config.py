"""Settings for the API, read from environment variables.

docker-compose.yml sets these from the .env file.
"""

import os

# os.environ[...] fails at startup if the setting is missing, so a broken setup shows early.
DATABASE_URL = os.environ["DATABASE_URL"]

# Signs and checks access tokens. Anyone who knows it can make a valid token.
JWT_SECRET = os.environ["JWT_SECRET"]

# The admin user that the API creates at startup. Admins cannot register through the API.
ADMIN_EMAIL = os.environ["ADMIN_EMAIL"]
ADMIN_PASSWORD = os.environ["ADMIN_PASSWORD"]
