import time
import json
from openai import OpenAI
from pydantic import BaseModel, Field
from typing import Optional, Dict, Any, Union

# Import configuration and keys
from dbt_config import OPENAI_API_KEY, MODEL_NAME

# --- 1. Pydantic Schema (Structured Output Definition) ---

class DBTCommand(BaseModel):
    """
    Structured command derived from a user's conversational input.
    Used by the LLM to provide a clean JSON output.
    """
    intent: str = Field(
        ...,
        description="The primary action. Must be one of: 'dbt_run', 'dbt_build', 'dbt_test', 'get_run_status', or 'analyze_failure', 'dbt_full_refresh'."
    )
    model_selector: Optional[str] = Field(
        None,
        description="The dbt model selector (e.g., 'tag:marts', 'stg_users', 'state:modified'). Use an empty string ('') if the user requests running all models."
    )
    project_name: Optional[str] = Field(
        None,
        description="The logical name of the dbt project (e.g., 'marketing', 'finance', 'default'). If not provided, assume the default project."
    )
    full_refresh: bool = Field(
        False,
        description="Set to true if the user explicitly requests a full-refresh (e.g., 'full refresh', 'rebuild all'). Defaults to false."
    )


# --- 2. LLM API Configuration and Call Logic (OpenAI) ---

def call_openai_agent(prompt: str) -> Union[Dict[str, Any], DBTCommand]:
    """
    Calls the OpenAI API to parse natural language into a structured DBTCommand object.
    Returns the parsed DBTCommand or a dictionary containing an error.
    """
    if not OPENAI_API_KEY:
        return {"success": False, "error": "OPENAI_API_KEY environment variable is not set."}

    try:
        client = OpenAI(api_key=OPENAI_API_KEY)
    except Exception as e:
        return {"success": False, "error": f"OpenAI client initialization failed: {e}"}

    system_instruction = (
        "You are an expert DBT Orchestration Agent. Your sole purpose is to analyze the user's request "
        "and determine the exact dbt operation, model selection, target project, and full refresh status. "
        "You must respond ONLY with a JSON object that strictly contains four keys: 'intent', 'model_selector', 'project_name', and 'full_refresh'. "
        "1. 'intent' (string, MANDATORY): The primary action. Must be one of: "
        "'dbt_run', 'dbt_build', 'dbt_test', 'get_run_status', or 'analyze_failure'. "
        "2. 'model_selector' (string or null): The dbt selector string. Use an empty string ('') if the user asks to run all models."
        "3. 'project_name' (string or null): The logical project name (e.g., 'marketing', 'finance'). If no specific project is mentioned, set this to null."
        "4. 'full_refresh' (boolean, MANDATORY): Set to true if the user explicitly mentions 'full refresh', 'rebuild', or similar intent. Otherwise, set to false."
        "Do NOT include any other keys, descriptions, or conversational text."
    )

    max_attempts = 3
    for attempt in range(max_attempts):
        try:
            response = client.chat.completions.create(
                model=MODEL_NAME,
                messages=[
                    {"role": "system", "content": system_instruction},
                    {"role": "user", "content": prompt}
                ],
                response_format={"type": "json_object"},
                timeout=15
            )

            json_text = response.choices[0].message.content
            # Use Pydantic to validate and parse the JSON response
            parsed_command = DBTCommand.model_validate_json(json_text)
            return parsed_command

        except Exception as e:
            error_details = f"LLM API call or Pydantic validation failed: {e}"
            if 'json_text' in locals():
                # Include the raw LLM output if available for debugging
                error_details += f"\nRaw LLM Output (Debug): {json_text.strip()}"

            if attempt < max_attempts - 1:
                # Use print for non-Streamlit logging
                print(f"DEBUG: API request failed (Attempt {attempt + 1}/{max_attempts}). Retrying in {2 ** (attempt + 1)}s...")
                time.sleep(2 ** (attempt + 1))
                continue
            return {"success": False, "error": error_details}

    return {"success": False, "error": "Maximum API attempts reached without a valid response."}