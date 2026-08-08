import streamlit as st
import requests
import os
import pandas as pd
import plotly.express as px
import uuid

st.set_page_config(page_title="AI Data Analyst", page_icon="📊", layout="wide")

# Custom CSS for Premium Aesthetics
st.markdown(
    """
<style>
    /* Hide default Streamlit branding */
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}
    header {visibility: hidden;}
    
    /* Clean typography */
    html, body, [class*="css"] {
        font-family: 'Inter', sans-serif !important;
    }
</style>
""",
    unsafe_allow_html=True,
)

BACKEND_URL = os.environ.get("BACKEND_URL", "http://localhost:8000")


def render_chart(chart_spec, records):
    """Render a validated backend chart specification."""
    if not chart_spec or not records:
        return

    try:
        chart_type = chart_spec["chart_type"]
        dataframe = pd.DataFrame(records)
        common = {
            "x": chart_spec["x"],
            "title": chart_spec.get("title", "Analysis chart"),
        }

        if chart_type == "line":
            figure = px.line(
                dataframe,
                y=chart_spec["y"],
                color=chart_spec.get("color"),
                **common,
            )
        elif chart_type == "bar":
            figure = px.bar(
                dataframe,
                y=chart_spec["y"],
                color=chart_spec.get("color"),
                **common,
            )
        elif chart_type == "scatter":
            figure = px.scatter(
                dataframe,
                y=chart_spec["y"],
                color=chart_spec.get("color"),
                **common,
            )
        elif chart_type == "pie":
            figure = px.pie(
                dataframe,
                names=chart_spec["x"],
                values=chart_spec["y"],
                title=common["title"],
            )
        elif chart_type == "histogram":
            figure = px.histogram(
                dataframe,
                y=chart_spec.get("y"),
                color=chart_spec.get("color"),
                **common,
            )
        else:
            st.warning(f"Unsupported chart type: {chart_type}")
            return

        st.plotly_chart(figure, use_container_width=True)
    except (KeyError, TypeError, ValueError) as exc:
        st.warning(f"Could not render chart: {exc}")


def render_result_table(records, download_key):
    """Render result rows and a stable CSV download button."""
    if not records:
        return

    st.dataframe(records, use_container_width=True, hide_index=True)
    csv_data = pd.DataFrame(records).to_csv(index=False)
    st.download_button(
        "📥 Download CSV",
        data=csv_data,
        file_name="results.csv",
        mime="text/csv",
        key=download_key,
    )


def check_backend_health():
    try:
        response = requests.get(f"{BACKEND_URL}/health", timeout=2)
        return response.status_code == 200
    except requests.RequestException:
        return False


# Session State Initialization
if "session_id" not in st.session_state:
    st.session_state.session_id = None
if "dataset_id" not in st.session_state:
    st.session_state.dataset_id = None
if "dataset_schema" not in st.session_state:
    st.session_state.dataset_schema = None
if "dataset_filename" not in st.session_state:
    st.session_state.dataset_filename = None
if "datasets" not in st.session_state:
    st.session_state.datasets = []
if "messages" not in st.session_state:
    st.session_state.messages = []
if "initial_prompt" not in st.session_state:
    st.session_state.initial_prompt = None
if "pending_quick_action" not in st.session_state:
    st.session_state.pending_quick_action = None
if "dashboard_items" not in st.session_state:
    st.session_state.dashboard_items = []
if "view_mode" not in st.session_state:
    st.session_state.view_mode = "Chat"
if "api_key" not in st.session_state:
    st.session_state.api_key = None


def get_auth_headers():
    if st.session_state.api_key:
        return {"X-API-Key": st.session_state.api_key}
    return {}


def refresh_datasets():
    if st.session_state.session_id:
        try:
            resp = requests.get(
                f"{BACKEND_URL}/api/datasets/{st.session_state.session_id}",
                headers=get_auth_headers(),
                timeout=5,
            )
            if resp.status_code == 200:
                st.session_state.datasets = resp.json()["datasets"]

                valid_ids = [d["dataset_id"] for d in st.session_state.datasets]
                if st.session_state.dataset_id not in valid_ids and valid_ids:
                    st.session_state.dataset_id = valid_ids[0]

                active_ds = next(
                    (
                        d
                        for d in st.session_state.datasets
                        if d["dataset_id"] == st.session_state.dataset_id
                    ),
                    None,
                )
                if active_ds:
                    st.session_state.dataset_schema = active_ds["schema"]
                    st.session_state.dataset_filename = active_ds["original_filename"]
        except requests.RequestException:
            pass


# Sidebar for Upload

# Login Screen
if "auth_required" not in st.session_state:
    try:
        resp = requests.get(f"{BACKEND_URL}/api/config/auth", timeout=2)
        if resp.status_code == 200:
            st.session_state.auth_required = resp.json()["auth_required"]
        else:
            st.session_state.auth_required = False
    except requests.RequestException:
        st.session_state.auth_required = False

# Try to get API key from OS environment or Streamlit secrets
if st.session_state.api_key is None:
    st.session_state.api_key = os.environ.get("APP_API_KEY")


if st.session_state.auth_required and st.session_state.api_key is None:
    st.title("AI Data Analyst 🔒")
    st.info("Authentication required. Please enter your API Key to continue.")

    with st.form("login_form"):
        api_key = st.text_input("API Key", type="password")
        submitted = st.form_submit_button("Login")

        if submitted:
            try:
                resp = requests.post(
                    f"{BACKEND_URL}/api/sessions/",
                    headers={"X-API-Key": api_key},
                    timeout=5,
                )
                if resp.status_code == 200:
                    st.session_state.api_key = api_key
                    st.session_state.session_id = resp.json()["session_id"]
                    st.rerun()
                elif resp.status_code == 401:
                    st.error("Invalid API Key")
                else:
                    st.error("Failed to authenticate.")
            except Exception as e:
                st.error(f"Network error: {e}")

    st.stop()

with st.sidebar:
    st.title("📁 Data Upload")

    if not check_backend_health():
        st.error("⚠️ Backend service is unreachable. Start the backend on port 8000.")
    else:
        st.success("✅ Backend Connected")

        # Initialize session if needed
        if not st.session_state.session_id:
            try:
                resp = requests.post(
                    f"{BACKEND_URL}/api/sessions/",
                    headers=get_auth_headers(),
                    timeout=15,
                )
                if resp.status_code == 200:
                    st.session_state.session_id = resp.json()["session_id"]
                else:
                    st.error(
                        f"Failed to create session. Status: {resp.status_code}, Response: {resp.text}"
                    )
            except requests.RequestException as e:
                st.error(f"Failed to create session: {e}")

        if st.session_state.session_id:
            # Refresh if we have a session but datasets is empty (page reload)
            if not st.session_state.datasets:
                refresh_datasets()

            if len(st.session_state.datasets) < 5:
                uploaded_file = st.file_uploader("Upload CSV File", type=["csv"])

                if uploaded_file:
                    already_uploaded = any(
                        d["original_filename"] == uploaded_file.name
                        for d in st.session_state.datasets
                    )
                    if not already_uploaded:
                        with st.spinner("Uploading and profiling..."):
                            try:
                                files = {
                                    "file": (
                                        uploaded_file.name,
                                        uploaded_file.getvalue(),
                                        "text/csv",
                                    )
                                }
                                resp = requests.post(
                                    f"{BACKEND_URL}/api/datasets/{st.session_state.session_id}/upload",
                                    files=files,
                                    headers=get_auth_headers(),
                                    timeout=30,
                                )

                                if resp.status_code == 200:
                                    result = resp.json()
                                    st.session_state.dataset_id = result["dataset_id"]
                                    refresh_datasets()
                                    st.rerun()
                                else:
                                    st.error(f"Upload failed: {resp.text}")
                            except requests.RequestException as e:
                                st.error(f"Network error during upload: {e}")
            else:
                st.info("Maximum of 5 files uploaded for this session.")

            if st.session_state.datasets:
                st.divider()
                st.subheader("🗃️ Active Dataset")

                dataset_options = {
                    d["dataset_id"]: d["original_filename"]
                    for d in st.session_state.datasets
                }
                valid_ids = list(dataset_options.keys())
                current_idx = (
                    valid_ids.index(st.session_state.dataset_id)
                    if st.session_state.dataset_id in valid_ids
                    else 0
                )

                def on_dataset_change():
                    st.session_state.dataset_id = st.session_state.dataset_selector
                    refresh_datasets()

                selected_id = st.selectbox(
                    "Select dataset for analysis",
                    options=valid_ids,
                    index=current_idx,
                    format_func=lambda x: dataset_options[x],
                    key="dataset_selector",
                    on_change=on_dataset_change,
                )

                st.json(st.session_state.dataset_schema)

                if st.button("🗑️ Clear All Datasets"):
                    st.session_state.session_id = None
                    st.session_state.dataset_id = None
                    st.session_state.dataset_schema = None
                    st.session_state.dataset_filename = None
                    st.session_state.datasets = []
                    st.session_state.messages = []
                    st.rerun()

# Main Interface
st.title("AI Data Analyst 📊")

view_mode = st.radio(
    "View Mode", ["Chat", "Dashboard"], horizontal=True, key="view_mode_radio"
)
st.session_state.view_mode = view_mode

if st.session_state.view_mode == "Dashboard":
    st.subheader("📌 Dashboard")
    if not st.session_state.dashboard_items:
        st.info("Your dashboard is empty. Pin items from the chat to see them here.")
    else:
        for idx, item in enumerate(st.session_state.dashboard_items):
            with st.container():
                st.markdown(f"### {item.get('question', f'Item {idx+1}')}")

                render_chart(item.get("chart"), item.get("data"))

                # Data table
                if item.get("data"):
                    st.dataframe(
                        item["data"], use_container_width=True, hide_index=True
                    )

                if st.button("🗑️ Remove", key=f"remove_dash_{idx}"):
                    st.session_state.dashboard_items.pop(idx)
                    st.rerun()
            st.divider()

elif not st.session_state.dataset_id:
    st.info("👈 Upload a CSV file in the sidebar to start analyzing your data.")
    st.markdown(
        """
        **How it works:**
        1. Upload a CSV file in the sidebar
        2. Ask natural-language questions about your data
        3. Get answers backed by SQL and data tables
        """
    )
else:
    # Quick Start Buttons if no messages yet
    if len(st.session_state.messages) == 0:
        st.markdown("### Quick Start")
        col1, col2, col3, col4 = st.columns(4)

        def run_quick_action(action, prompt_text):
            st.session_state.pending_quick_action = action
            st.session_state.initial_prompt = prompt_text

        if col1.button("📊 Show me a summary of this data"):
            run_quick_action("summary", "Show me a summary of this data")
            st.rerun()
        if col2.button("📈 Are there any trends?"):
            run_quick_action("trend", "Are there any trends over time?")
            st.rerun()
        if col3.button("🚨 Detect anomalies"):
            run_quick_action("anomaly", "Detect anomalies in this dataset")
            st.rerun()
        if col4.button("🧹 Data Quality Checks"):
            run_quick_action("quality", "Run data quality checks on this dataset")
            st.rerun()
        st.divider()

    # Display Chat History
    for message_index, msg in enumerate(st.session_state.messages):
        message_id = msg.get("message_id", f"history_{message_index}")
        with st.chat_message(msg["role"]):
            if msg["role"] == "user":
                st.write(msg["content"])
            else:
                # Answer text
                if "answer" in msg and msg["answer"]:
                    st.markdown(msg["answer"])
                render_chart(msg.get("chart"), msg.get("data"))

                # Data table
                if "data" in msg and msg["data"]:
                    render_result_table(msg["data"], f"download_{message_id}")
                # SQL
                if "sql" in msg and msg["sql"]:
                    with st.expander("🔍 View Generated SQL"):
                        st.code(msg["sql"], language="sql")
                # Pandas
                if "pandas" in msg and msg["pandas"]:
                    with st.expander("🐼 View Pandas Code"):
                        st.code(msg["pandas"], language="python")
                # Plan details
                if "plan" in msg and msg["plan"]:
                    with st.expander("📋 View Analysis Plan"):
                        st.json(msg["plan"])
                # Warnings
                if "warnings" in msg and msg["warnings"]:
                    for w in msg["warnings"]:
                        st.warning(w)
                # Error
                if "error" in msg and msg["error"]:
                    st.error(msg["error"])

                # Pin to Dashboard
                if "answer" in msg and "error" not in msg:
                    if st.button("📌 Pin to Dashboard", key=f"pin_{message_id}"):
                        previous_question = next(
                            (
                                item["content"]
                                for item in reversed(
                                    st.session_state.messages[:message_index]
                                )
                                if item["role"] == "user"
                            ),
                            "Analysis",
                        )
                        st.session_state.dashboard_items.append(
                            {
                                "question": previous_question,
                                "answer": msg.get("answer"),
                                "chart": msg.get("chart"),
                                "data": msg.get("data"),
                            }
                        )
                        st.success("Pinned to Dashboard!")

    # Chat Input
    prompt = st.chat_input("Ask a question about your data...")
    if st.session_state.initial_prompt:
        prompt = st.session_state.initial_prompt
        st.session_state.initial_prompt = None

    if prompt:
        # Add user message
        st.session_state.messages.append(
            {
                "message_id": uuid.uuid4().hex,
                "role": "user",
                "content": prompt,
            }
        )
        with st.chat_message("user"):
            st.write(prompt)

        with st.chat_message("assistant"):
            with st.spinner("🤔 Analyzing your data..."):
                try:
                    if st.session_state.pending_quick_action:
                        payload = {
                            "action": st.session_state.pending_quick_action,
                            "dataset_id": st.session_state.dataset_id,
                        }
                        url = f"{BACKEND_URL}/api/analysis/{st.session_state.session_id}/quick"
                        st.session_state.pending_quick_action = None
                    else:
                        history = []
                        for m in st.session_state.messages[:-1]:
                            if m["role"] == "user":
                                history.append(
                                    {"role": "user", "content": m["content"]}
                                )
                            elif m["role"] == "assistant" and "answer" in m:
                                history.append(
                                    {"role": "assistant", "content": m["answer"]}
                                )

                        payload = {
                            "question": prompt,
                            "dataset_ids": [st.session_state.dataset_id],
                            "history": history,
                        }
                        url = f"{BACKEND_URL}/api/analysis/{st.session_state.session_id}/ask"

                    resp = requests.post(
                        url, json=payload, headers=get_auth_headers(), timeout=90
                    )
                    resp.raise_for_status()

                    data = resp.json()
                    answer_text = data.get(
                        "answer",
                        f"Analysis complete ({data.get('row_count', 0)} rows).",
                    )
                    response_message_id = uuid.uuid4().hex
                    st.markdown(answer_text)

                    render_chart(data.get("chart"), data.get("preview_rows"))

                    if data.get("preview_rows"):
                        render_result_table(
                            data["preview_rows"],
                            f"download_{response_message_id}",
                        )

                    if data.get("sql"):
                        with st.expander("🔍 View Generated SQL"):
                            st.code(data["sql"], language="sql")

                    if data.get("pandas"):
                        with st.expander("🐼 View Pandas Code"):
                            st.code(data["pandas"], language="python")

                    if "plan" in data and data["plan"]:
                        with st.expander("📋 View Analysis Plan"):
                            st.json(data["plan"])

                    if "warnings" in data and data["warnings"]:
                        for w in data["warnings"]:
                            st.warning(w)

                    # Save to history
                    st.session_state.messages.append(
                        {
                            "message_id": response_message_id,
                            "role": "assistant",
                            "answer": answer_text,
                            "sql": data.get("sql"),
                            "pandas": data.get("pandas"),
                            "chart": data.get("chart"),
                            "data": data.get("preview_rows", []),
                            "plan": data.get("plan"),
                            "warnings": data.get("warnings", []),
                        }
                    )
                except requests.exceptions.HTTPError as e:
                    error_msg = "An error occurred."
                    try:
                        err_data = e.response.json()
                        if "detail" in err_data and "message" in err_data["detail"]:
                            error_msg = err_data["detail"]["message"]
                        elif "message" in err_data:
                            error_msg = err_data["message"]
                    except (TypeError, ValueError):
                        pass
                    st.error(f"Analysis failed: {error_msg}")
                    st.session_state.messages.append(
                        {
                            "message_id": uuid.uuid4().hex,
                            "role": "assistant",
                            "error": f"Analysis failed: {error_msg}",
                        }
                    )
                except requests.RequestException as e:
                    st.error(f"❌ Network error: {e}")
                    st.session_state.messages.append(
                        {
                            "message_id": uuid.uuid4().hex,
                            "role": "assistant",
                            "error": f"Network error: {e}",
                        }
                    )
                except Exception as e:
                    st.error(f"Analysis failed: {e}")
                    st.session_state.messages.append(
                        {
                            "message_id": uuid.uuid4().hex,
                            "role": "assistant",
                            "error": f"Analysis failed: {e}",
                        }
                    )
