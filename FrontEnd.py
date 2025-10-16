import streamlit as st
import os
import json
from typing import Dict, Any

# Import modular components
from llm_parser import call_openai_agent
from dbt_executor import build_cli_command, execute_dbt_command
from dbt_config import PROJECT_MAPPING, OPENAI_API_KEY, MODEL_NAME

# --- 4. Streamlit UI and Chat Application ---

def render_chat_message(message: Dict[str, Any]):
    """Renders a single message in the Streamlit chat."""
    role = message['role']
    content = message['content']

    with st.chat_message(role):
        if message.get('type') == 'command':
            try:
                # Display LLM Structured Output and the derived CLI command
                parsed_data = content['parsed']
                cli_command = content['cli']

                st.markdown(
                    f"**✅ Command Parsed:** `{parsed_data['intent']}` on project `{parsed_data['project_name'] or 'default'}`")

                st.markdown("**Generated CLI Command:**")
                st.code(cli_command, language='bash')

                st.markdown("**Raw LLM Output:**")
                st.code(json.dumps(parsed_data, indent=2), language='json')
            except KeyError as e:
                # Gracefully handle corrupted session history
                st.error(f"Error rendering command message: Corrupted message content (Missing key: {e}). Please clear chat history.")
                st.code(str(content))


        elif message.get('type') == 'result':
            # Display DBT Execution Result
            status = content['status']

            # Use success/error containers for clear visual feedback
            if status == 'Success':
                container = st.success
                title = "**DBT Execution Success**"
            elif status == 'Configuration Error' or status == 'System Error':
                container = st.exception
                title = f"**{status}**"
            else:  # Execution Error
                container = st.error
                title = "**DBT Execution Error**"

            with container(f"{title}: {content['message']}"):
                st.markdown(f"**Command Attempted:** `{content['dbt_command']}`")
                st.markdown("**Output Details (truncated):**")
                # Use st.code for raw output to preserve formatting and stack trace appearance
                st.code(content['details'], language='bash')

        else:
            # Simple text message
            st.markdown(content)


def main():
    st.set_page_config(page_title="Conversational DBT Agent", layout="wide")
    st.title("🗣️ Conversational DBT Agent (Highly Modular)")
    st.caption(
        f"Executes real dbt commands using the system CLI. Powered by OpenAI {MODEL_NAME} for intent recognition.")

    # Retrieve default paths for display/initial check
    DBT_PROJECT_PATH = PROJECT_MAPPING["default"]["project_dir"]
    DBT_PROFILE_PATH = PROJECT_MAPPING["default"]["profile_dir"]

    # ⚠️ Configuration Warning Section ⚠️
    if not OPENAI_API_KEY:
        st.error("FATAL: OPENAI_API_KEY environment variable is not set. The LLM will not work.")
        st.stop()

    if not os.path.exists(os.path.join(DBT_PROJECT_PATH, "dbt_project.yml")):
        st.warning(
            f"**WARNING: Default DBT_PROJECT_PATH may be invalid.** "
            f"Please ensure all paths in `PROJECT_MAPPING` are correct. (Default path: `{DBT_PROJECT_PATH}`)."
        )

    if not os.path.exists(os.path.join(DBT_PROFILE_PATH, "profiles.yml")):
        st.warning(
            f"**WARNING: Default DBT_PROFILE_PATH may be invalid.** "
            f"Please ensure all paths in `PROJECT_MAPPING` are correct. (Default path: `{DBT_PROFILE_PATH}`)."
        )

    # --- Display Configuration for Debugging ---
    st.markdown("---")
    st.markdown("**Current DBT Configuration (Default Paths):**")
    st.code(f"DBT_PROJECT_PATH (Default): {DBT_PROJECT_PATH}\nDBT_PROFILE_PATH (Default): {DBT_PROFILE_PATH}",
            language='python')
    st.markdown("**Available Projects:** " + ", ".join(p.capitalize() for p in PROJECT_MAPPING.keys()))
    st.markdown("---")
    # --- END Display Configuration for Debugging ---

    # Initialize chat history in Streamlit's session state
    if "messages" not in st.session_state:
        st.session_state.messages = [
            {"role": "assistant",
             "content": "Hello! I am your Conversational dbt Agent. I will now show you the full CLI command before execution. What task can I perform?",
             "type": "text"}
        ]

    # Display all previous messages
    for message in st.session_state.messages:
        render_chat_message(message)

    # Handle user input
    if prompt := st.chat_input("e.g., Build stage models in marketing with a full refresh..."):

        # 1. Add user message
        st.session_state.messages.append({"role": "user", "content": prompt, "type": "text"})
        render_chat_message({"role": "user", "content": prompt, "type": "text"})

        # Use the Streamlit spinner for loading state
        with st.spinner('Agent is translating command via OpenAI...'):
            # 2. Call LLM Agent (IMPORTED)
            llm_output = call_openai_agent(prompt)

        # 3. Check for LLM errors
        if isinstance(llm_output, dict) and not llm_output.get("success"):
            error_message = f"LLM Error: {llm_output['error']}"
            st.session_state.messages.append({"role": "assistant", "content": error_message, "type": "text"})
            render_chat_message({"role": "assistant", "content": error_message, "type": "text"})
            return  # Stop execution for this turn

        # 4. LLM succeeded: Generate the CLI command string based on the parsed output (IMPORTED)
        structured_command = llm_output
        dbt_cli_command_or_error = build_cli_command(structured_command)

        if isinstance(dbt_cli_command_or_error, dict):
            # Handle config error immediately after parsing
            error_message = f"Configuration Error (Pre-Execution): {dbt_cli_command_or_error['error']}"
            st.session_state.messages.append({"role": "assistant", "content": error_message, "type": "text"})
            render_chat_message({"role": "assistant", "content": error_message, "type": "text"})
            return

        dbt_cli_command = dbt_cli_command_or_error

        # Add structured command and generated CLI to history
        st.session_state.messages.append({
            "role": "system",
            "content": {
                # Access model_dump() method, which is available on the Pydantic model object
                "parsed": structured_command.model_dump(),
                "cli": dbt_cli_command
            },
            "type": "command"
        })
        render_chat_message({
            "role": "system",
            "content": {
                "parsed": structured_command.model_dump(),
                "cli": dbt_cli_command
            },
            "type": "command"
        })

        # 5. Execute command (IMPORTED, Real DBT Call)
        with st.spinner('Executing dbt command on system CLI...'):
            # Pass the constructed command string to the execution function
            execution_result = execute_dbt_command(structured_command, dbt_cli_command)

        # 6. Add execution result to history
        st.session_state.messages.append({"role": "assistant", "content": execution_result, "type": "result"})
        render_chat_message({"role": "assistant", "content": execution_result, "type": "result"})


if __name__ == "__main__":
    main()