import streamlit as st
import requests
import os
import pandas as pd
import plotly.express as px
import uuid
import time
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

st.set_page_config(page_title="AI Data Analyst", page_icon="📊", layout="wide")

# Custom CSS for Premium Aesthetics
st.markdown("""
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
""", unsafe_allow_html=True)

RAW_BACKEND_URL = os.environ.get("BACKEND_URL", "http://localhost:8000").strip()
# Render exposes RENDER_EXTERNAL_HOSTNAME without a URL scheme. Local Docker
# and Cloud Run provide complete URLs, so keep those unchanged.
if "://" not in RAW_BACKEND_URL:
    RAW_BACKEND_URL = f"https://{RAW_BACKEND_URL}"
BACKEND_URL = RAW_BACKEND_URL.rstrip("/")
# This is a server-to-server credential. In production it must be injected into
# both the frontend and backend services; it is never sent to the browser.
SERVER_API_KEY = os.environ.get("APP_API_KEY", "").strip() or None

HTTP = requests.Session()
HTTP.mount(
    "https://",
    HTTPAdapter(
        max_retries=Retry(
            total=2,
            connect=2,
            read=0,
            status=2,
            backoff_factor=0.8,
            status_forcelist=(502, 503, 504),
            allowed_methods=frozenset({"GET", "HEAD"}),
            raise_on_status=False,
        )
    ),
)
HTTP.mount("http://", HTTP.adapters["https://"])


def get_persisted_session_id():
    """Restore the opaque backend session after a browser/WebSocket reconnect."""
    raw_session_id = st.query_params.get("session")
    if isinstance(raw_session_id, list):
        raw_session_id = raw_session_id[0] if raw_session_id else None

    if not raw_session_id:
        return None

    try:
        return str(uuid.UUID(str(raw_session_id)))
    except (ValueError, TypeError, AttributeError):
        return None


def persist_session_id(session_id):
    if session_id:
        st.query_params["session"] = session_id
    elif "session" in st.query_params:
        del st.query_params["session"]


def check_backend_health():
    try:
        # Readiness verifies the database and storage, whereas /health only
        # proves that the process is alive.
        response = HTTP.get(f"{BACKEND_URL}/ready", timeout=(4, 15))
        return response.status_code == 200
    except requests.RequestException:
        return False


def fetch_auth_required():
    """Return True/False, or None while the backend is unavailable."""
    try:
        response = HTTP.get(f"{BACKEND_URL}/api/config/auth", timeout=(4, 15))
        if response.status_code == 200:
            return bool(response.json().get("auth_required"))
    except (requests.RequestException, ValueError):
        pass
    return None


def post_analysis_request(url, payload):
    """Submit a read-only analysis with one bounded cold-start retry."""
    headers = {**get_auth_headers(), "X-Request-ID": str(uuid.uuid4())}
    for attempt in range(2):
        try:
            response = HTTP.post(
                url,
                json=payload,
                headers=headers,
                timeout=(5, 85),
            )
        except (requests.ConnectionError, requests.ConnectTimeout):
            if attempt == 0:
                time.sleep(1.5)
                continue
            raise

        if response.status_code in (502, 503, 504) and attempt == 0:
            time.sleep(1.5)
            continue
        return response

    raise requests.ConnectionError("Backend did not return a response.")


def build_chart(chart_spec, records):
    """Build a supported Plotly chart from already JSON-safe records."""
    frame = pd.DataFrame(records)
    chart_type = chart_spec.get("chart_type")
    common = {
        "color": chart_spec.get("color"),
        "title": chart_spec.get("title"),
    }
    if chart_type == "line":
        return px.line(frame, x=chart_spec["x"], y=chart_spec["y"], **common)
    if chart_type == "bar":
        return px.bar(frame, x=chart_spec["x"], y=chart_spec["y"], **common)
    if chart_type == "scatter":
        return px.scatter(frame, x=chart_spec["x"], y=chart_spec["y"], **common)
    if chart_type == "pie":
        return px.pie(
            frame,
            names=chart_spec["x"],
            values=chart_spec["y"],
            title=chart_spec.get("title"),
        )
    if chart_type == "histogram":
        return px.histogram(frame, x=chart_spec["x"], y=chart_spec.get("y"), **common)
    return None


# Session State Initialization
if "session_id" not in st.session_state:
    st.session_state.session_id = get_persisted_session_id()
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
if "last_failed_request" not in st.session_state:
    st.session_state.last_failed_request = None
if "api_key" not in st.session_state:
    st.session_state.api_key = SERVER_API_KEY
elif not st.session_state.api_key and SERVER_API_KEY:
    # Repopulate the credential if Streamlit kept partial state during a
    # reconnect. The environment remains stable across Streamlit reruns.
    st.session_state.api_key = SERVER_API_KEY


def clear_dataset_state(clear_messages=False):
    st.session_state.dataset_id = None
    st.session_state.dataset_schema = None
    st.session_state.dataset_filename = None
    st.session_state.datasets = []
    if clear_messages:
        st.session_state.messages = []


def clear_active_session(clear_messages=False):
    st.session_state.session_id = None
    clear_dataset_state(clear_messages=clear_messages)
    persist_session_id(None)

def get_auth_headers():
    if st.session_state.api_key:
        return {"X-API-Key": st.session_state.api_key}
    return {}

def refresh_datasets():
    if st.session_state.session_id:
        try:
            resp = HTTP.get(
                f"{BACKEND_URL}/api/datasets/{st.session_state.session_id}",
                headers=get_auth_headers(),
                timeout=(4, 15),
            )
            if resp.status_code == 200:
                st.session_state.datasets = resp.json()["datasets"]
                
                valid_ids = [d["dataset_id"] for d in st.session_state.datasets]
                if st.session_state.dataset_id not in valid_ids and valid_ids:
                    st.session_state.dataset_id = valid_ids[0]
                    
                active_ds = next((d for d in st.session_state.datasets if d["dataset_id"] == st.session_state.dataset_id), None)
                if active_ds:
                    st.session_state.dataset_schema = active_ds["schema"]
                    st.session_state.dataset_filename = active_ds["original_filename"]
                return "ok"
            if resp.status_code == 404:
                clear_dataset_state(clear_messages=True)
                return "expired"
            if resp.status_code == 401:
                return "unauthorized"
        except requests.RequestException:
            return "unavailable"
    return "empty"


def create_backend_session():
    try:
        resp = HTTP.post(
            f"{BACKEND_URL}/api/sessions/",
            headers=get_auth_headers(),
            timeout=(4, 20),
        )
    except requests.RequestException:
        return "unavailable"

    if resp.status_code == 200:
        st.session_state.session_id = resp.json()["session_id"]
        persist_session_id(st.session_state.session_id)
        return "ok"
    if resp.status_code == 401:
        return "unauthorized"
    return "failed"


def recover_backend_session():
    """Renew or recreate the persisted UUID without an auth/login rerun."""
    if not st.session_state.session_id:
        return create_backend_session()
    try:
        resp = HTTP.put(
            f"{BACKEND_URL}/api/sessions/{st.session_state.session_id}",
            headers=get_auth_headers(),
            timeout=(4, 20),
        )
    except requests.RequestException:
        return "unavailable"

    if resp.status_code == 200:
        clear_dataset_state(clear_messages=True)
        persist_session_id(st.session_state.session_id)
        return "ok"
    if resp.status_code == 401:
        return "unauthorized"
    return "failed"

# Sidebar for Upload

# Login Screen
if "auth_required" not in st.session_state:
    auth_required = fetch_auth_required()
    if auth_required is None:
        st.title("AI Data Analyst 📊")
        st.warning("The backend is starting or temporarily unavailable.")
        if st.button("Retry connection", type="primary"):
            st.rerun()
        st.stop()
    st.session_state.auth_required = auth_required

if st.session_state.auth_required and st.session_state.api_key is None:
    st.title("AI Data Analyst ⚙️")
    st.error(
        "The frontend service credential is missing. This is a deployment "
        "configuration issue—not a user login. The Blueprint must supply the "
        "backend-generated SERVICE_API_KEY to the frontend as APP_API_KEY."
    )
    if st.button("Retry configuration", type="primary"):
        del st.session_state.auth_required
        st.rerun()
    st.stop()

with st.sidebar:
    st.title("📁 Data Upload")

    if not check_backend_health():
        st.error("⚠️ Backend service is unreachable. Start the backend on port 8000.")
    else:
        st.success("✅ Backend Connected")

        # Initialize session if needed
        if not st.session_state.session_id:
            create_status = create_backend_session()
            if create_status == "unauthorized":
                st.error(
                    "The frontend/backend service credentials do not match. "
                    "Sync the Blueprint so both services use SERVICE_API_KEY."
                )
            elif create_status != "ok":
                st.error("The backend is starting. Retry in a few seconds.")

        if st.session_state.session_id:
            # Refresh if we have a session but datasets is empty (page reload)
            if not st.session_state.datasets:
                refresh_status = refresh_datasets()
                if refresh_status == "expired":
                    recovery_status = recover_backend_session()
                    if recovery_status == "ok":
                        st.warning(
                            "The backend restarted and your session was recovered. "
                            "If the dataset is not listed, upload the CSV again."
                        )
                    elif recovery_status == "unauthorized":
                        st.error(
                            "The frontend/backend service credentials do not match. "
                            "Sync the Blueprint so both services use SERVICE_API_KEY."
                        )
                    else:
                        st.error("The backend is still recovering. Retry in a few seconds.")
                elif refresh_status == "unauthorized":
                    st.error(
                        "The frontend/backend service credentials do not match. "
                        "Sync the Blueprint so both services use SERVICE_API_KEY."
                    )

            if len(st.session_state.datasets) < 5:
                uploaded_file = st.file_uploader("Upload CSV File", type=["csv"])

                if uploaded_file:
                    already_uploaded = any(d["original_filename"] == uploaded_file.name for d in st.session_state.datasets)
                    if not already_uploaded:
                        with st.spinner("Uploading and profiling..."):
                            try:
                                files = {"file": (uploaded_file.name, uploaded_file.getvalue(), "text/csv")}
                                resp = HTTP.post(
                                    f"{BACKEND_URL}/api/datasets/{st.session_state.session_id}/upload",
                                    files=files,
                                    headers=get_auth_headers(),
                                    timeout=(5, 60),
                                )

                                if resp.status_code == 200:
                                    result = resp.json()
                                    st.session_state.dataset_id = result["dataset_id"]
                                    refresh_datasets()
                                    st.rerun()
                                elif resp.status_code == 404:
                                    recovery_status = recover_backend_session()
                                    if recovery_status == "ok":
                                        st.warning(
                                            "The backend restarted and the session was recovered. "
                                            "Please select the CSV once more."
                                        )
                                    else:
                                        st.error("The backend is still recovering. Retry shortly.")
                                elif resp.status_code == 401:
                                    st.error(
                                        "The frontend/backend service credentials do not match. "
                                        "Sync the Blueprint so both services use SERVICE_API_KEY."
                                    )
                                else:
                                    st.error(f"Upload failed: {resp.text}")
                            except requests.RequestException as e:
                                st.error(f"Network error during upload: {e}")
            else:
                st.info("Maximum of 5 files uploaded for this session.")

            if st.session_state.datasets:
                st.divider()
                st.subheader("🗃️ Active Dataset")
                
                dataset_options = {d["dataset_id"]: d["original_filename"] for d in st.session_state.datasets}
                valid_ids = list(dataset_options.keys())
                current_idx = valid_ids.index(st.session_state.dataset_id) if st.session_state.dataset_id in valid_ids else 0
                
                def on_dataset_change():
                    st.session_state.dataset_id = st.session_state.dataset_selector
                    refresh_datasets()
                    
                selected_id = st.selectbox(
                    "Select dataset for analysis",
                    options=valid_ids,
                    index=current_idx,
                    format_func=lambda x: dataset_options[x],
                    key="dataset_selector",
                    on_change=on_dataset_change
                )

                st.json(st.session_state.dataset_schema)

                if st.button("🗑️ Clear All Datasets"):
                    clear_active_session(clear_messages=True)
                    st.rerun()

# Main Interface
st.title("AI Data Analyst 📊")

view_mode = st.radio("View Mode", ["Chat", "Dashboard"], horizontal=True, key="view_mode_radio")
st.session_state.view_mode = view_mode

if st.session_state.view_mode == "Dashboard":
    st.subheader("📌 Dashboard")
    if not st.session_state.dashboard_items:
        st.info("Your dashboard is empty. Pin items from the chat to see them here.")
    else:
        for idx, item in enumerate(st.session_state.dashboard_items):
            with st.container():
                st.markdown(f"### {item.get('question', f'Item {idx+1}')}")
                
                # Chart
                if item.get("chart") and item.get("data"):
                    cs = item["chart"]
                    try:
                        fig = build_chart(cs, item["data"])
                        if fig:
                            st.plotly_chart(fig, use_container_width=True)
                    except Exception as e:
                        st.warning(f"Could not render chart: {e}")

                # Data table
                if item.get("data"):
                    st.dataframe(item["data"], use_container_width=True, hide_index=True)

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
    # Keep Quick Start actions mounted after the first answer. Streamlit button
    # callbacks run before the automatic rerun, so no extra st.rerun() is
    # needed and every displayed button remains actionable.
    st.markdown("### Quick Start")
    col1, col2, col3, col4 = st.columns(4)

    def queue_quick_action(action, prompt_text):
        st.session_state.pending_quick_action = action
        st.session_state.initial_prompt = prompt_text

    col1.button(
        "📊 Show me a summary of this data",
        on_click=queue_quick_action,
        args=("summary", "Show me a summary of this data"),
    )
    col2.button(
        "📈 Are there any trends?",
        on_click=queue_quick_action,
        args=("trend", "Are there any trends over time?"),
    )
    col3.button(
        "🚨 Detect anomalies",
        on_click=queue_quick_action,
        args=("anomaly", "Detect anomalies in this dataset"),
    )
    col4.button(
        "🧹 Data Quality Checks",
        on_click=queue_quick_action,
        args=("quality", "Run data quality checks on this dataset"),
    )
    st.divider()

    # Display Chat History
    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            if msg["role"] == "user":
                st.write(msg["content"])
            else:
                # Answer text
                if "answer" in msg and msg["answer"]:
                    st.markdown(msg["answer"])
                # Chart
                if "chart" in msg and msg["chart"] and "data" in msg and msg["data"]:
                    cs = msg["chart"]
                    try:
                        fig = build_chart(cs, msg["data"])
                        if fig:
                            st.plotly_chart(fig, use_container_width=True)
                    except Exception as e:
                        st.warning(f"Could not render chart: {e}")

                # Data table
                if "data" in msg and msg["data"]:
                    st.dataframe(msg["data"], use_container_width=True, hide_index=True)
                    csv = pd.DataFrame(msg["data"]).to_csv(index=False)
                    st.download_button("📥 Download CSV", data=csv, file_name="results.csv", mime="text/csv", key=f"dl_{id(msg)}")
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
                    if st.button("📌 Pin to Dashboard", key=f"pin_{id(msg)}"):
                        st.session_state.dashboard_items.append({
                            "question": st.session_state.messages[st.session_state.messages.index(msg)-1]["content"] if st.session_state.messages.index(msg) > 0 else "Analysis",
                            "answer": msg.get("answer"),
                            "chart": msg.get("chart"),
                            "data": msg.get("data")
                        })
                        st.success("Pinned to Dashboard!")

    if st.session_state.last_failed_request:
        if st.button("↻ Retry last analysis", type="secondary"):
            failed_request = st.session_state.last_failed_request
            st.session_state.initial_prompt = failed_request["prompt"]
            st.session_state.pending_quick_action = failed_request.get("action")
            st.session_state.last_failed_request = None

    # Chat Input
    prompt = st.chat_input("Ask a question about your data...")
    if st.session_state.initial_prompt:
        prompt = st.session_state.initial_prompt
        st.session_state.initial_prompt = None
        
    if prompt:
        # Add user message
        st.session_state.messages.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.write(prompt)

        with st.chat_message("assistant"):
            with st.spinner("🤔 Analyzing your data..."):
                active_quick_action = st.session_state.pending_quick_action
                try:
                    if active_quick_action:
                        payload = {
                            "action": active_quick_action,
                            "dataset_id": st.session_state.dataset_id,
                        }
                        url = f"{BACKEND_URL}/api/analysis/{st.session_state.session_id}/quick"
                    else:
                        history = []
                        for m in st.session_state.messages[:-1]:
                            if m["role"] == "user":
                                history.append({"role": "user", "content": m["content"]})
                            elif m["role"] == "assistant" and "answer" in m:
                                history.append({"role": "assistant", "content": m["answer"]})

                        payload = {
                            "question": prompt,
                            "dataset_ids": [st.session_state.dataset_id],
                            "history": history,
                        }
                        url = f"{BACKEND_URL}/api/analysis/{st.session_state.session_id}/ask"

                    resp = post_analysis_request(url, payload)
                    resp.raise_for_status()
                    
                    data = resp.json()
                    answer_text = data.get("answer", f"Analysis complete ({data.get('row_count', 0)} rows).")
                    st.markdown(answer_text)

                    if data.get("chart") and data.get("preview_rows"):
                        cs = data["chart"]
                        try:
                            fig = build_chart(cs, data["preview_rows"])
                            if fig:
                                st.plotly_chart(fig, use_container_width=True)
                        except Exception as e:
                            st.warning(f"Could not render chart: {e}")

                    if data.get("preview_rows"):
                        st.dataframe(data["preview_rows"], use_container_width=True, hide_index=True)
                        csv = pd.DataFrame(data["preview_rows"]).to_csv(index=False)
                        st.download_button("📥 Download CSV", data=csv, file_name="results.csv", mime="text/csv")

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
                    st.session_state.messages.append({
                        "role": "assistant",
                        "answer": answer_text,
                        "sql": data.get("sql"),
                        "pandas": data.get("pandas"),
                        "chart": data.get("chart"),
                        "data": data.get("preview_rows", []),
                        "plan": data.get("plan"),
                        "warnings": data.get("warnings", []),
                    })
                    st.session_state.last_failed_request = None
                except requests.exceptions.HTTPError as e:
                    error_msg = "An error occurred."
                    error_code = None
                    try:
                        err_data = e.response.json()
                        error_code = err_data.get("error_code")
                        detail = err_data.get("detail")
                        if isinstance(detail, dict) and detail.get("message"):
                            error_msg = detail["message"]
                        elif isinstance(detail, str):
                            error_msg = detail
                        elif "message" in err_data:
                            error_msg = err_data["message"]
                    except (ValueError, TypeError, requests.JSONDecodeError):
                        pass

                    if e.response.status_code == 401:
                        error_msg = (
                            "The frontend/backend service credentials do not match. "
                            "Sync the Blueprint so both services use SERVICE_API_KEY."
                        )
                    elif (
                        e.response.status_code in (404, 410)
                        or error_code in {
                            "SESSION_NOT_FOUND",
                            "DATASET_NOT_FOUND",
                            "DATASET_CONTENT_MISSING",
                        }
                    ):
                        recovery_status = recover_backend_session()
                        if recovery_status == "ok":
                            error_msg = (
                                "The backend session was recovered. Please upload the CSV "
                                "again if it is not listed, then retry the analysis."
                            )
                        else:
                            error_msg = "The backend is recovering. Retry in a few seconds."

                    st.error(f"Analysis failed: {error_msg}")
                    st.session_state.messages.append({"role": "assistant", "error": f"Analysis failed: {error_msg}"})
                    if e.response.status_code != 401:
                        st.session_state.last_failed_request = {
                            "prompt": prompt,
                            "action": active_quick_action,
                        }
                except requests.RequestException as e:
                    if isinstance(e, requests.ReadTimeout):
                        error_msg = "The analysis timed out safely. Your session is still active."
                    else:
                        error_msg = "The backend connection was interrupted. Your session is still active."
                    st.error(f"❌ {error_msg}")
                    st.session_state.messages.append({"role": "assistant", "error": error_msg})
                    st.session_state.last_failed_request = {
                        "prompt": prompt,
                        "action": active_quick_action,
                    }
                except Exception as e:
                    st.error(f"Analysis failed: {e}")
                    st.session_state.messages.append({"role": "assistant", "error": f"Analysis failed: {e}"})
                    st.session_state.last_failed_request = {
                        "prompt": prompt,
                        "action": active_quick_action,
                    }
                finally:
                    st.session_state.pending_quick_action = None
