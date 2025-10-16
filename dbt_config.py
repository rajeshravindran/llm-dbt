import os
from dotenv import load_dotenv

# Load environment variables (needed here and by llm_parser)
load_dotenv()

# --- 0. Shared Configuration & Globals ---

# Environment variables are loaded first
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY")
DBT_PROJECT_PATH_DEFAULT = os.environ.get("DBT_PROJECT_PATH", "/path/to/your/actual/dbt/project")
DBT_PROFILE_PATH_DEFAULT = os.environ.get("DBT_PROFILE_PATH", "/path/to/your/actual/dbt/profiles")
MODEL_NAME = 'gpt-4o-mini'

# Define mappings for multiple dbt projects
PROJECT_MAPPING = {
    # The 'default' project uses the paths defined in your .env file
    "default": {
        "project_dir": DBT_PROJECT_PATH_DEFAULT,
        "profile_dir": DBT_PROFILE_PATH_DEFAULT
    },
    # Example project 1: Marketing
    "marketing": {
        "project_dir": DBT_PROJECT_PATH_DEFAULT,
        "profile_dir": DBT_PROFILE_PATH_DEFAULT
    },
    # Example project 2: Finance
    "finance": {
        "project_dir": DBT_PROFILE_PATH_DEFAULT,
        "profile_dir":1
    },
    # Add more projects here as needed...
}
