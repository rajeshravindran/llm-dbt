import os
import subprocess
import shlex
from typing import Dict, Any, Union

# Import configuration and the Pydantic model
from dbt_config import PROJECT_MAPPING
from llm_parser import DBTCommand

# --- 3. DBT Command Construction and Execution Logic ---
def build_cli_command(command: DBTCommand) -> Union[str, Dict[str, str]]:
    """
    Constructs the full dbt CLI command string based on the structured input.
    Returns the command string or a dictionary with an error message if config paths are bad.
    """
    intent = command.intent
    model_selector = command.model_selector

    # Determine the target project configuration
    requested_project = command.project_name.lower() if command.project_name else "default"
    project_config = PROJECT_MAPPING.get(requested_project, PROJECT_MAPPING["default"])

    project_path = project_config["project_dir"]
    profile_path = project_config["profile_dir"]

    # Minimal config check for command generation (full check happens in execution)
    if not os.path.exists(os.path.join(project_path, "dbt_project.yml")):
        return {
            "error": f"Configuration Error: Cannot find 'dbt_project.yml' for project '{requested_project}' in {project_path}."}

    # Conditionally add --full-refresh option only if intent is run/build
    is_run_or_build = intent in ['dbt_run', 'dbt_build']
    full_refresh_option = " --full-refresh" if command.full_refresh and is_run_or_build else ""

    # Base options for project and profile directories
    base_options = f"--project-dir {project_path} --profiles-dir {profile_path}"

    selector = model_selector if model_selector not in ('', None) else ''

    dbt_cli_command = None

    if intent == 'dbt_run':
        dbt_cli_command = f"dbt run {base_options}{full_refresh_option}"
    elif intent == 'dbt_build':
        dbt_cli_command = f"dbt build {base_options}{full_refresh_option}"
    elif intent == 'dbt_test':
        dbt_cli_command = f"dbt test {base_options}"
    elif intent == 'get_run_status':
        dbt_cli_command = f"dbt compile {base_options}"
    elif intent == 'analyze_failure':
        dbt_cli_command = f"dbt debug {base_options}"
    else:
        return {"error": f"Unknown intent: {intent}"}

    # Append selector if provided for the command
    if dbt_cli_command and selector:
        dbt_cli_command += f" --select {selector}"

    return dbt_cli_command


def execute_dbt_command(command: DBTCommand, dbt_cli_command: str) -> Dict[str, Any]:
    """
    Executes an actual dbt command using the system shell (subprocess).
    Returns a dictionary with execution status, message, and details.
    """
    requested_project = command.project_name.lower() if command.project_name else "default"
    project_config = PROJECT_MAPPING.get(requested_project, PROJECT_MAPPING["default"])
    project_path = project_config["project_dir"]
    profile_path = project_config["profile_dir"]

    # Full Configuration Check (Ensuring both paths are valid before execution)
    if not os.path.exists(os.path.join(project_path, "dbt_project.yml")):
        return {
            "status": "Configuration Error",
            "message": f"DBT Project path for '{requested_project}' is invalid.",
            "details": f"Cannot find 'dbt_project.yml' in: {project_path}.",
            "dbt_command": dbt_cli_command
        }

    if not os.path.exists(os.path.join(profile_path, "profiles.yml")):
        return {
            "status": "Configuration Error",
            "message": f"DBT Profile path for '{requested_project}' is invalid.",
            "details": f"Cannot find 'profiles.yml' in: {profile_path}.",
            "dbt_command": dbt_cli_command
        }

    # 2. Execute the command
    command_list = shlex.split(dbt_cli_command)

    try:
        MAX_OUTPUT_LENGTH = 5000

        process = subprocess.run(
            command_list,
            capture_output=True,
            text=True,
            check=False,
            timeout=300,  # Set a max timeout for dbt commands (5 minutes)
            cwd=project_path
        )

        return_code = process.returncode
        stdout_output = process.stdout
        stderr_output = process.stderr

        def truncate(text):
            return text if len(text) <= MAX_OUTPUT_LENGTH else text[:MAX_OUTPUT_LENGTH] + "\n... (Output truncated)"

        is_success = return_code == 0

        if is_success:
            message = f"Command executed successfully on '{requested_project}' project (Return Code {return_code})."
            details = truncate(stdout_output)
            status = 'Success'
        else:
            message = f"Command FAILED on '{requested_project}' project (Return Code {return_code})."
            details = truncate(stderr_output if stderr_output else stdout_output)
            status = 'Execution Error'

        return {
            "status": status,
            "message": message,
            "details": details,
            "dbt_command": dbt_cli_command
        }

    except FileNotFoundError:
        return {
            "status": "System Error",
            "message": "DBT executable not found.",
            "details": "The 'dbt' command is not accessible in your environment's PATH. Check your dbt installation.",
            "dbt_command": dbt_cli_command
        }
    except subprocess.TimeoutExpired:
        return {
            "status": "System Error",
            "message": "DBT Command timed out after 300 seconds.",
            "details": "The dbt process exceeded the maximum execution time.",
            "dbt_command": dbt_cli_command
        }
    except Exception as e:
        return {
            "status": "System Error",
            "message": f"An unexpected error occurred during execution: {e}",
            "details": str(e),
            "dbt_command": dbt_cli_command
        }