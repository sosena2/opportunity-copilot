"""Browser UI for Opportunity Copilot (run with ``streamlit run client/web.py``)."""
import asyncio
import html
import logging
import os
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import altair as alt
import pandas as pd
import streamlit as st
from dotenv import load_dotenv

from client.agent import (
    MAX_ROUNDS,
    SCOPE_RESPONSE,
    SYSTEM_PROMPT,
    WRITE_TOOLS,
    connect_mcp,
    execute_tools,
    is_in_scope,
    result_text,
)
from client.llm import GeminiLLM, LLMError
from server import cv, db

load_dotenv(ROOT / ".env")

MCP_TRANSPORT = os.environ.get("MCP_TRANSPORT", "stdio").strip().lower() or "stdio"
MCP_URL = os.environ.get("MCP_URL", "http://127.0.0.1:8000/mcp").strip()

st.set_page_config(
    page_title="Opportunity Copilot",
    page_icon="🎓",
    layout="wide",
    initial_sidebar_state="expanded",
)

if "dark_mode" not in st.session_state:
    st.session_state.dark_mode = True

BASE_CSS = """
<style>
header[data-testid="stHeader"] {
    background: transparent;
}
.block-container {
    padding-top: 1.5rem;
    padding-bottom: 2rem;
    padding-left: 2.5rem;
    padding-right: 2rem;
    max-width: 100%;
}

/* Left Sidebar */
section[data-testid="stSidebar"] p,
section[data-testid="stSidebar"] span,
section[data-testid="stSidebar"] label,
section[data-testid="stSidebar"] div {
    color: #F5F2EE !important;
}
section[data-testid="stSidebar"] .block-container {
    padding: 1.5rem 1rem;
}
.sidebar-title {
    font-size: 1.35rem;
    font-weight: 700;
    line-height: 1.25;
    color: #FFFFFF !important;
    margin-bottom: 1.5rem;
    padding-left: 0.35rem;
}

/* Sidebar navigation buttons */
section[data-testid="stSidebar"] div.stButton {
    width: 100% !important;
}
section[data-testid="stSidebar"] div.stButton > button {
    width: 100% !important;
    text-align: left;
    justify-content: flex-start;
    border-radius: 10px;
    padding: 0.45rem 0.85rem;
    font-weight: 500;
    font-size: 0.92rem;
    border: none;
    background-color: transparent;
    color: #E5E0DA;
    margin-bottom: 0.15rem;
}
section[data-testid="stSidebar"] div.stButton > button:hover {
    background-color: rgba(255, 255, 255, 0.08);
    color: #FFFFFF;
}
section[data-testid="stSidebar"] div.stButton > button[kind="primary"] {
    background-color: #B54908 !important;
    color: #FFFFFF !important;
    font-weight: 600;
}
section[data-testid="stSidebar"] div.stButton > button[kind="primary"]:hover {
    background-color: #9A3D06 !important;
}

.sidebar-footer {
    position: fixed;
    bottom: 1.35rem;
    left: 1.35rem;
    font-size: 0.8rem;
    color: #B5ADA5 !important;
    line-height: 1.6;
}
.sidebar-footer .dot {
    color: #D4A373 !important;
    margin-right: 0.25rem;
}

/* Main headings */
.hero-heading {
    font-size: 2.65rem;
    font-weight: 700;
    letter-spacing: -0.025em;
    margin-top: 2rem;
    margin-bottom: 0.4rem;
    line-height: 1.15;
}
.hero-sub {
    font-size: 1rem;
    margin-bottom: 1.6rem;
}

/* Prompt box container */
div[data-testid="stForm"] {
    border: 1.5px solid #B54908;
    border-radius: 14px;
    padding: 1.25rem 1.35rem 1.35rem 1.35rem;
    min-height: 220px;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
}
div[data-testid="stForm"] [data-baseweb="input"],
div[data-testid="stForm"] [data-baseweb="base-input"] {
    border: none !important;
    background: transparent !important;
    box-shadow: none !important;
}
div[data-testid="stForm"] [data-testid="InputInstructions"] {
    display: none !important;
}
div[data-testid="stForm"] .stTextInput label {
    font-size: 0.85rem;
    font-weight: 500;
    margin-bottom: 0.75rem;
}
div[data-testid="stForm"] .stTextInput input {
    border: none !important;
    background: transparent !important;
    box-shadow: none !important;
    outline: none !important;
    padding-left: 0 !important;
    font-size: 0.96rem;
}
div[data-testid="stForm"] button[kind="primaryFormSubmit"] {
    background-color: #B54908 !important;
    color: #FFFFFF !important;
    border: none !important;
    border-radius: 8px !important;
    font-weight: 600 !important;
    font-size: 0.9rem !important;
    padding: 0.45rem 1.2rem !important;
}
div[data-testid="stForm"] button[kind="primaryFormSubmit"]:hover {
    background-color: #9A3D06 !important;
}

/* Quick-start cards */
.starter-row div.stButton > button {
    border-radius: 12px;
    padding: 0.9rem 1rem;
    text-align: left;
    justify-content: flex-start;
    min-height: 76px;
    white-space: pre-line;
    line-height: 1.4;
}
.starter-row div.stButton > button:hover {
    border-color: #B54908 !important;
}

.approval-note {
    font-size: 0.82rem;
    margin-top: 0.85rem;
}

/* Right panel cards */
.cv-card {
    border-radius: 12px;
    padding: 0.95rem 1.05rem;
    margin-bottom: 0.75rem;
}
.cv-card-name {
    font-weight: 700;
    font-size: 0.95rem;
    margin-bottom: 0.15rem;
}
.cv-card-sub {
    font-size: 0.8rem;
}
.right-section-title {
    font-size: 1.02rem;
    font-weight: 700;
    margin-top: 0.5rem;
    margin-bottom: 0.65rem;
}
.right-muted {
    font-size: 0.86rem;
    line-height: 1.5;
}
.deadline-item {
    border-radius: 10px;
    padding: 0.65rem 0.85rem;
    margin-bottom: 0.5rem;
}
.deadline-title {
    font-weight: 600;
    font-size: 0.88rem;
}
.deadline-meta {
    font-size: 0.78rem;
    color: #D97736;
    font-weight: 500;
    margin-top: 0.15rem;
}

/* Primary action buttons */
div.stButton > button[kind="primary"] {
    background-color: #B54908;
    border-color: #B54908;
    color: #FFFFFF;
    border-radius: 10px;
}
div.stButton > button[kind="primary"]:hover {
    background-color: #9A3D06;
    border-color: #9A3D06;
}
</style>
"""

LIGHT_THEME_CSS = """
<style>
.stApp, [data-testid="stAppViewContainer"] { background-color: #FAF8F5 !important; color: #1E1B18 !important; }
section[data-testid="stSidebar"] { background-color: #231F1D !important; border-right: none; }
[data-testid="stColumn"]:has(.cv-card) {
    background-color: #FFFFFF;
    border-left: 1px solid #EAE4DC;
    padding: 1.5rem 1.5rem 2rem 1.5rem;
    min-height: 92vh;
    border-radius: 0;
}
.hero-heading, .right-section-title, .cv-card-name, .deadline-title { color: #1E1B18 !important; }
.hero-sub, .approval-note, .cv-card-sub, .right-muted { color: #6E655F !important; }
[data-testid="stMainBlockContainer"] .stMarkdown,
[data-testid="stMainBlockContainer"] label,
[data-testid="stMainBlockContainer"] p,
[data-testid="stMainBlockContainer"] h1,
[data-testid="stMainBlockContainer"] h2,
[data-testid="stMainBlockContainer"] h3,
[data-testid="stMainBlockContainer"] h4 { color: #1E1B18 !important; }
div[data-testid="stForm"] { background-color: #FFFFFF !important; box-shadow: 0 2px 10px rgba(30,27,24,0.04); }
div[data-testid="stForm"] [data-testid="stTextInputRootElement"],
div[data-testid="stForm"] [data-baseweb="input"],
div[data-testid="stForm"] [data-baseweb="base-input"],
div[data-testid="stForm"] [data-baseweb="base-input"] > div,
div[data-testid="stForm"] .stTextInput input {
    background-color: #FFFFFF !important;
    color: #1E1B18 !important;
}
div[data-testid="stForm"] .stTextInput label { color: #6E655F !important; }
div[data-testid="stForm"] .stTextInput input::placeholder { color: #8A817A !important; -webkit-text-fill-color: #8A817A !important; }
.block-container button[kind="secondary"],
.block-container button[data-testid="stBaseButton-secondary"],
.block-container [data-testid="stButton"] button:not([kind="primary"]):not([data-testid="stBaseButton-primary"]) {
    background-color: #FFFFFF !important;
    border: 1px solid #E8E2DA !important;
    color: #1E1B18 !important;
    border-radius: 10px !important;
    padding: 0.6rem 0.9rem !important;
    text-align: left !important;
    justify-content: flex-start !important;
    height: auto !important;
    min-height: 0 !important;
    white-space: pre-line !important;
    line-height: 1.35 !important;
}
.block-container button[kind="secondary"] p,
.block-container button[data-testid="stBaseButton-secondary"] p {
    color: #6E655F !important;
    font-size: 0.8rem !important;
    margin: 0 !important;
}
.block-container button[kind="secondary"] strong,
.block-container button[data-testid="stBaseButton-secondary"] strong {
    color: #1E1B18 !important;
    font-size: 0.92rem !important;
    font-weight: 700 !important;
}
.block-container button[kind="secondary"]:hover,
.block-container button[data-testid="stBaseButton-secondary"]:hover {
    background-color: #FFFDFB !important;
    border-color: #B54908 !important;
}
.cv-card { background-color: #F9E8DF; }
.deadline-item { background-color: #FFFFFF; border: 1px solid #EAE4DC; }
[data-testid="stFileUploader"] label,
[data-testid="stFileUploader"] label p { color: #1E1B18 !important; }
[data-testid="stFileUploaderDropzone"] {
    background-color: #FFFFFF !important;
    border: 1px dashed #D6CFC7 !important;
    border-radius: 10px;
    color: #1E1B18 !important;
}
[data-testid="stFileUploaderDropzone"] * { color: #1E1B18 !important; }
[data-testid="stFileUploaderDropzone"] button {
    background-color: #FAF8F5 !important;
    border: 1px solid #D6CFC7 !important;
    color: #1E1B18 !important;
}
[data-testid="stMetric"] { background-color: #FFFFFF; border: 1px solid #E8E2DA; border-radius: 12px; padding: 0.85rem 1rem; }
[data-testid="stMetricLabel"], [data-testid="stMetricValue"] { color: #1E1B18 !important; }
html body [data-testid="stSelectbox"] [data-baseweb="select"],
html body [data-testid="stSelectbox"] [data-baseweb="select"] > div,
html body [data-testid="stSelectbox"] [data-baseweb="select"] div {
    background: #FFFFFF !important;
    background-color: #FFFFFF !important;
    color: #1E1B18 !important;
}
html body [data-testid="stSelectbox"] [data-baseweb="select"] > div {
    border: 1px solid #E8E2DA !important;
    border-radius: 10px !important;
}
html body [data-testid="stSelectbox"] [data-baseweb="select"] *,
html body [data-testid="stSelectbox"] svg {
    color: #1E1B18 !important;
    fill: #1E1B18 !important;
}
html body [data-baseweb="popover"],
html body [data-baseweb="popover"] > div,
html body [data-baseweb="popover"] ul,
html body [data-baseweb="popover"] li,
html body ul[data-testid="stSelectboxVirtualDropdown"],
html body ul[role="listbox"],
html body li[role="option"] {
    background: #FFFFFF !important;
    background-color: #FFFFFF !important;
    color: #1E1B18 !important;
}
html body [data-baseweb="popover"] * {
    color: #1E1B18 !important;
}
html body li[role="option"]:hover,
html body li[role="option"][aria-selected="true"] {
    background: #F9E8DF !important;
    background-color: #F9E8DF !important;
    color: #9A3D06 !important;
}
.opp-table-wrap {
    overflow-x: auto;
    border: 1px solid #E8E2DA;
    border-radius: 10px;
    background-color: #FFFFFF;
}
.opp-table {
    width: 100%;
    border-collapse: collapse;
    font-size: 0.88rem;
    color: #1E1B18;
}
.opp-table th {
    text-align: left;
    padding: 0.65rem 0.85rem;
    background-color: #FAF8F5;
    color: #6E655F;
    font-weight: 600;
    border-bottom: 1px solid #E8E2DA;
}
.opp-table td {
    padding: 0.65rem 0.85rem;
    border-bottom: 1px solid #F0EBE4;
    color: #1E1B18;
}
.opp-table tr:last-child td { border-bottom: none; }
.opp-table a { color: #B54908; text-decoration: none; font-weight: 500; }
.opp-table a:hover { text-decoration: underline; }
.stage-pill {
    display: inline-block;
    padding: 0.15rem 0.55rem;
    border-radius: 999px;
    font-size: 0.78rem;
    font-weight: 600;
    background-color: #F9E8DF;
    color: #9A3D06;
}
</style>
"""

DARK_THEME_CSS = """
<style>
.stApp, [data-testid="stAppViewContainer"] { background-color: #1C1917 !important; color: #F5F2EE !important; }
section[data-testid="stSidebar"] { background-color: #110F0E !important; border-right: 1px solid #26221F; }
[data-testid="stColumn"]:has(.cv-card) {
    background-color: #221E1B;
    border-left: 1px solid #2F2A26;
    padding: 1.5rem 1.5rem 2rem 1.5rem;
    min-height: 92vh;
    border-radius: 0;
}
.hero-heading, .right-section-title, .cv-card-name, .deadline-title { color: #F5F2EE; }
.hero-sub, .approval-note, .cv-card-sub, .right-muted { color: #A89F96; }
div[data-testid="stForm"] { background-color: #24201D !important; box-shadow: 0 4px 16px rgba(0,0,0,0.25); }
div[data-testid="stForm"] [data-testid="stTextInputRootElement"],
div[data-testid="stForm"] [data-baseweb="input"],
div[data-testid="stForm"] [data-baseweb="base-input"],
div[data-testid="stForm"] [data-baseweb="base-input"] > div,
div[data-testid="stForm"] .stTextInput input {
    background-color: #24201D !important;
    color: #F5F2EE !important;
}
div[data-testid="stForm"] .stTextInput label { color: #C2B8AF; }
div[data-testid="stForm"] .stTextInput input::placeholder { color: #7D746D; -webkit-text-fill-color: #7D746D; }
.block-container button[kind="secondary"],
.block-container button[data-testid="stBaseButton-secondary"],
.block-container [data-testid="stButton"] button:not([kind="primary"]):not([data-testid="stBaseButton-primary"]) {
    background-color: #24201D !important;
    border: 1px solid #35302B !important;
    color: #F5F2EE !important;
    border-radius: 10px !important;
    padding: 0.6rem 0.9rem !important;
    text-align: left !important;
    justify-content: flex-start !important;
    height: auto !important;
    min-height: 0 !important;
    white-space: pre-line !important;
    line-height: 1.35 !important;
}
.block-container button[kind="secondary"] p,
.block-container button[data-testid="stBaseButton-secondary"] p {
    color: #A89F96 !important;
    font-size: 0.8rem !important;
    margin: 0 !important;
}
.block-container button[kind="secondary"] strong,
.block-container button[data-testid="stBaseButton-secondary"] strong {
    color: #F5F2EE !important;
    font-size: 0.92rem !important;
    font-weight: 700 !important;
}
.block-container button[kind="secondary"]:hover,
.block-container button[data-testid="stBaseButton-secondary"]:hover {
    background-color: #2C2723 !important;
    border-color: #B54908 !important;
}
.cv-card { background-color: #3B2B22; }
.deadline-item { background-color: #24201D; border: 1px solid #35302B; }
[data-testid="stFileUploaderDropzone"] { background-color: #221E1B; border: 1px dashed #4A443F; border-radius: 10px; color: #E5E0DA; }
[data-testid="stFileUploaderDropzone"] * { color: #E5E0DA; }
[data-testid="stFileUploaderDropzone"] button { background-color: #2C2723 !important; border: 1px solid #4A443F !important; color: #F5F2EE !important; }
[data-testid="stMetric"] { background-color: #24201D; border: 1px solid #35302B; border-radius: 12px; padding: 0.85rem 1rem; }
[data-testid="stMetricLabel"], [data-testid="stMetricValue"] { color: #F5F2EE; }
html body [data-testid="stSelectbox"] [data-baseweb="select"],
html body [data-testid="stSelectbox"] [data-baseweb="select"] > div,
html body [data-testid="stSelectbox"] [data-baseweb="select"] div {
    background: #24201D !important;
    background-color: #24201D !important;
    color: #F5F2EE !important;
}
html body [data-testid="stSelectbox"] [data-baseweb="select"] > div {
    border: 1px solid #35302B !important;
    border-radius: 10px !important;
}
html body [data-testid="stSelectbox"] [data-baseweb="select"] *,
html body [data-testid="stSelectbox"] svg {
    color: #F5F2EE !important;
    fill: #F5F2EE !important;
}
html body [data-baseweb="popover"],
html body [data-baseweb="popover"] > div,
html body [data-baseweb="popover"] ul,
html body [data-baseweb="popover"] li,
html body ul[data-testid="stSelectboxVirtualDropdown"],
html body ul[role="listbox"],
html body li[role="option"] {
    background: #24201D !important;
    background-color: #24201D !important;
    color: #F5F2EE !important;
}
html body [data-baseweb="popover"] * {
    color: #F5F2EE !important;
}
html body li[role="option"]:hover,
html body li[role="option"][aria-selected="true"] {
    background: #3B2B22 !important;
    background-color: #3B2B22 !important;
    color: #F4A261 !important;
}
.opp-table-wrap {
    overflow-x: auto;
    border: 1px solid #35302B;
    border-radius: 10px;
    background-color: #24201D;
}
.opp-table {
    width: 100%;
    border-collapse: collapse;
    font-size: 0.88rem;
    color: #F5F2EE;
}
.opp-table th {
    text-align: left;
    padding: 0.65rem 0.85rem;
    background-color: #1C1917;
    color: #A89F96;
    font-weight: 600;
    border-bottom: 1px solid #35302B;
}
.opp-table td {
    padding: 0.65rem 0.85rem;
    border-bottom: 1px solid #2F2A26;
    color: #F5F2EE;
}
.opp-table tr:last-child td { border-bottom: none; }
.opp-table a { color: #E07A38; text-decoration: none; font-weight: 500; }
.opp-table a:hover { text-decoration: underline; }
.stage-pill {
    display: inline-block;
    padding: 0.15rem 0.55rem;
    border-radius: 999px;
    font-size: 0.78rem;
    font-weight: 600;
    background-color: #3B2B22;
    color: #F4A261;
}
[data-testid="stMainBlockContainer"] .stMarkdown,
[data-testid="stMainBlockContainer"] .stCaption,
[data-testid="stMainBlockContainer"] label,
[data-testid="stMainBlockContainer"] p,
[data-testid="stMainBlockContainer"] h1,
[data-testid="stMainBlockContainer"] h2,
[data-testid="stMainBlockContainer"] h3,
[data-testid="stMainBlockContainer"] h4 { color: #F5F2EE; }
</style>
"""

st.markdown(BASE_CSS + (DARK_THEME_CSS if st.session_state.dark_mode else LIGHT_THEME_CSS), unsafe_allow_html=True)


def _current_user_id() -> str:
    user = st.session_state.get("user")
    return str(user["id"]) if user else "default"


def _ensure_chat_session(first_prompt: str = "") -> int:
    sid = st.session_state.get("chat_session_id")
    if sid is not None:
        return sid
    title = (first_prompt.strip()[:48] + "...") if len(first_prompt.strip()) > 48 else (first_prompt.strip() or "New conversation")
    sid = db.create_chat_session(_current_user_id(), title=title)
    st.session_state.chat_session_id = sid
    return sid


def _append_message(role: str, content: str) -> None:
    st.session_state.messages.append({"role": role, "content": content})
    sid = _ensure_chat_session(content if role == "user" else "")
    db.add_chat_message(sid, _current_user_id(), role, content)


def _reset_chat_state() -> None:
    st.session_state.messages = []
    st.session_state.chat_session_id = None
    st.session_state.llm = None
    st.session_state.pending = None
    st.session_state.pending_prompt = None


def _safe_save_cv(uploaded_file) -> tuple[bool, str]:
    """Validate, extract text, and save an uploaded CV to the user's DB storage."""
    try:
        filename = cv.validate_cv_filename(uploaded_file.name)
        data = uploaded_file.getvalue()
        text = cv.extract_text_from_bytes(filename, data)
        db.save_user_cv(_current_user_id(), filename, text)
        return True, f"Saved `{filename}` to your profile."
    except Exception as exc:
        return False, str(exc)


async def _run_chat_turn(prompt: str, status_container) -> str:
    """Run one user prompt through the MCP + Gemini agent loop."""
    if not is_in_scope(prompt):
        return SCOPE_RESPONSE

    status_container.write("Connecting to MCP server...")
    async with connect_mcp(MCP_TRANSPORT, MCP_URL, user_id=_current_user_id()) as session:
        tools = (await session.list_tools()).tools
        known = {t.name for t in tools}
        llm = st.session_state.get("llm")
        if llm is None:
            llm = GeminiLLM(SYSTEM_PROMPT, tools)
            st.session_state.llm = llm

        mark = llm.mark()
        llm.add_user(prompt)
        try:
            for _ in range(MAX_ROUNDS):
                status_container.write("Asking Gemini...")
                turn = await asyncio.to_thread(llm.generate)
                if not turn.tool_calls:
                    return turn.text or "(No answer returned.)"

                write_call = next((c for c in turn.tool_calls if c.name in WRITE_TOOLS), None)
                if write_call is not None:
                    st.session_state.pending = (write_call.name, write_call.args)
                    llm.rollback(mark)
                    return (
                        f"I'm ready to run **`{write_call.name}`** with the details below. "
                        "Please review and approve or cancel."
                    )

                tool_names = ", ".join(c.name for c in turn.tool_calls)
                status_container.write(f"Running MCP tools: `{tool_names}`")
                results = await execute_tools(session, turn.tool_calls, known)
                failed_search = next(
                    (text for name, text, is_error in results if is_error and name == "web_search_opportunities"),
                    None,
                )
                if failed_search:
                    llm.add_tool_results(results)
                    return f"⚠️ Search could not complete: {failed_search}"
                llm.add_tool_results(results)

            return "I stopped because this needed too many tool steps. Try a more specific request."
        except LLMError as exc:
            llm.rollback(mark)
            return str(exc)
        except Exception:
            llm.rollback(mark)
            raise


async def _run_write_tool(name: str, args: dict) -> str:
    """Execute an approved mutating MCP tool."""
    async with connect_mcp(MCP_TRANSPORT, MCP_URL, user_id=_current_user_id()) as session:
        result = await session.call_tool(name, args)
        return result_text(result)


def _queue_prompt(prompt: str) -> None:
    """Queue a user prompt so it survives UI reruns (e.g. theme toggles)."""
    prompt = prompt.strip()
    if not prompt:
        return
    _append_message("user", prompt)
    st.session_state.pending_prompt = prompt
    st.rerun()


def _format_exception(exc: BaseException) -> str:
    """Unwrap ExceptionGroup sub-exceptions so the real cause is visible."""
    if isinstance(exc, BaseExceptionGroup) and exc.exceptions:
        parts = [_format_exception(sub) for sub in exc.exceptions]
        return "; ".join(parts)
    return f"{type(exc).__name__}: {exc}"


def _process_pending_prompt() -> None:
    """Run any queued prompt and store the assistant reply."""
    prompt = st.session_state.get("pending_prompt")
    if not prompt:
        return
    with st.chat_message("assistant", avatar="🎓"):
        with st.status("Thinking with MCP tools...", expanded=True) as status:
            try:
                answer = asyncio.run(asyncio.wait_for(_run_chat_turn(prompt, status), timeout=180))
                status.update(label="Done", state="complete", expanded=False)
            except (TimeoutError, asyncio.TimeoutError, asyncio.CancelledError):
                status.update(label="Timed out", state="error", expanded=False)
                answer = "⚠️ The request timed out after 180 seconds. Please try again."
            except Exception as exc:
                logging.getLogger("copilot.webui").error("chat request failed\n%s", traceback.format_exc())
                status.update(label="Request failed", state="error", expanded=False)
                answer = f"Could not complete the request: {_format_exception(exc)}"
        st.markdown(answer)
    _append_message("assistant", answer)
    st.session_state.pending_prompt = None
    st.rerun()


def _render_auth_gate() -> None:
    """Render separate Sign in and Create account pages when no user is logged in."""
    if "auth_mode" not in st.session_state:
        st.session_state.auth_mode = "login"

    _, center, _ = st.columns([1, 1.25, 1])
    with center:
        if st.session_state.auth_mode == "login":
            st.markdown('<div class="hero-heading" style="margin-top:2rem;">Sign in</div>', unsafe_allow_html=True)
            st.markdown(
                '<div class="hero-sub">Sign in to Opportunity Copilot to access your saved opportunities, CV, and chats.</div>',
                unsafe_allow_html=True,
            )
            with st.form("login_form", clear_on_submit=False):
                username = st.text_input("Username or email", placeholder="e.g. ada@example.com")
                password = st.text_input("Password", type="password")
                submitted = st.form_submit_button("Sign in", type="primary", use_container_width=True)
                if submitted:
                    try:
                        user = db.authenticate_user(username, password)
                        st.session_state.user = user
                        _reset_chat_state()
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))

            st.write("")
            if st.button("Don't have an account? Register", type="secondary", use_container_width=True):
                st.session_state.auth_mode = "signup"
                st.rerun()
        else:
            st.markdown('<div class="hero-heading" style="margin-top:2rem;">Create account</div>', unsafe_allow_html=True)
            st.markdown(
                '<div class="hero-sub">Create your Opportunity Copilot account to save your own opportunities, CV, and chats.</div>',
                unsafe_allow_html=True,
            )
            with st.form("signup_form", clear_on_submit=False):
                display_name = st.text_input("Full name (optional)", placeholder="e.g. Ada Lovelace")
                new_user = st.text_input("Username or email", placeholder="e.g. ada@example.com")
                new_pw = st.text_input("Password (min 6 characters)", type="password")
                confirm_pw = st.text_input("Confirm password", type="password")
                created = st.form_submit_button("Create account", type="primary", use_container_width=True)
                if created:
                    if new_pw != confirm_pw:
                        st.error("Passwords do not match.")
                    else:
                        try:
                            user = db.create_user(new_user, new_pw, display_name)
                            st.session_state.user = user
                            _reset_chat_state()
                            st.rerun()
                        except Exception as exc:
                            st.error(str(exc))

            st.write("")
            if st.button("Already have an account? Sign in", type="secondary", use_container_width=True):
                st.session_state.auth_mode = "login"
                st.rerun()


if "messages" not in st.session_state:
    st.session_state.messages = []
if "chat_session_id" not in st.session_state:
    st.session_state.chat_session_id = None
if "page" not in st.session_state:
    st.session_state.page = "Chat"
if "user" not in st.session_state:
    st.session_state.user = None

db.init_db()

if st.session_state.user is None:
    _render_auth_gate()
    st.stop()

ACTIVE_USER = st.session_state.user
USER_ID = str(ACTIVE_USER["id"])

# --- Left Sidebar ---
with st.sidebar:
    st.markdown('<div class="sidebar-title">Opportunity<br/>Copilot</div>', unsafe_allow_html=True)

    if st.button(
        "Chat",
        type="primary" if st.session_state.page == "Chat" else "secondary",
        use_container_width=True,
    ):
        st.session_state.page = "Chat"
        st.rerun()

    if st.button(
        "Application tracker",
        type="primary" if st.session_state.page == "Tracker" else "secondary",
        use_container_width=True,
    ):
        st.session_state.page = "Tracker"
        st.rerun()

    if st.button("New conversation", type="secondary", use_container_width=True):
        _reset_chat_state()
        st.session_state.page = "Chat"
        st.rerun()

    sessions = db.list_chat_sessions(USER_ID, limit=8)
    if sessions:
        st.write("")
        st.caption("Saved chats")
        for sess in sessions:
            is_active = st.session_state.chat_session_id == sess["id"]
            label = f"● {sess['title']}" if is_active else sess["title"]
            if st.button(label, key=f"sess_{sess['id']}", type="secondary", use_container_width=True):
                st.session_state.chat_session_id = sess["id"]
                st.session_state.messages = [
                    {"role": m["role"], "content": m["content"]}
                    for m in db.get_chat_messages(sess["id"], USER_ID)
                ]
                st.session_state.llm = None
                st.session_state.pending = None
                st.session_state.pending_prompt = None
                st.session_state.page = "Chat"
                st.rerun()

    st.write("")
    st.toggle("Dark mode", key="dark_mode")

    st.markdown(
        f"""
        <div class="sidebar-footer">
            <div>Signed in as <strong>{html.escape(ACTIVE_USER['display_name'])}</strong></div>
            <div><span class="dot">●</span>MCP connected ({MCP_TRANSPORT})</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if st.button("Sign out", type="secondary", use_container_width=True):
        st.session_state.user = None
        _reset_chat_state()
        st.rerun()

# --- Main + Right Context Panel ---
main_col, right_col = st.columns([2.6, 1.0], gap="large")

with main_col:
    if st.session_state.page == "Chat":
        if not st.session_state.messages:
            st.markdown('<div class="hero-heading">Find your next opportunity</div>', unsafe_allow_html=True)
            st.markdown(
                '<div class="hero-sub">Scholarships, internships, jobs and fellowships, matched to your CV.</div>',
                unsafe_allow_html=True,
            )

            with st.form("hero_prompt_form", clear_on_submit=True):
                q_col, btn_col = st.columns([5.2, 1.1], vertical_alignment="bottom")
                user_query = q_col.text_input(
                    "What are you looking for?",
                    placeholder="e.g. remote ML internships for students",
                )
                submitted = btn_col.form_submit_button("Send", type="primary", use_container_width=True)

            if submitted and user_query.strip():
                _queue_prompt(user_query)

            st.markdown('<div class="starter-row">', unsafe_allow_html=True)
            c1, c2, c3 = st.columns(3, gap="medium")
            starter = None
            if c1.button("**Find ML internships**  \nSearch 2026 openings", use_container_width=True):
                starter = "Search for 3 machine learning internships open in 2026."
            if c2.button("**Rank saved**  \nBest CV match first", use_container_width=True):
                starter = "Rank my saved opportunities against my CV and explain the top match."
            if c3.button("**Check deadlines**  \nSee what closes soon", use_container_width=True):
                starter = "What deadlines are coming up in the next 30 days?"
            st.markdown("</div>", unsafe_allow_html=True)

            if starter:
                _queue_prompt(starter)

            st.markdown(
                '<div class="approval-note">The copilot asks for your approval before it takes actions.</div>',
                unsafe_allow_html=True,
            )
        else:
            for message in st.session_state.messages:
                avatar = "👤" if message["role"] == "user" else "🎓"
                with st.chat_message(message["role"], avatar=avatar):
                    st.markdown(message["content"])

            _process_pending_prompt()

            pending = st.session_state.get("pending")
            if pending:
                name, args = pending
                with st.container(border=True):
                    st.warning(f"**Approval required:** `{name}`")
                    st.json(args)
                    yes, no = st.columns(2)
                    if yes.button("Approve & Save", type="primary", use_container_width=True):
                        try:
                            result = asyncio.run(_run_write_tool(name, args))
                        except Exception as exc:
                            result = f"Action failed: {exc}"
                        _append_message("assistant", result)
                        st.session_state.pending = None
                        st.rerun()
                    if no.button("Cancel", use_container_width=True):
                        st.session_state.pending = None
                        _append_message("assistant", "Cancelled — no changes were made to your tracker.")
                        st.rerun()

            if prompt := st.chat_input("Ask about opportunities, your CV, GitHub profiles, or deadlines..."):
                _queue_prompt(prompt)

    else:
        st.markdown('<div class="hero-heading" style="margin-top:0.5rem;">Application tracker</div>', unsafe_allow_html=True)
        st.markdown(
            '<div class="hero-sub">Track saved opportunities, pipeline progress, and upcoming deadlines.</div>',
            unsafe_allow_html=True,
        )

        counts = db.status_counts(user_id=USER_ID)
        total = sum(counts.values())

        m1, m2, m3, m4, m5 = st.columns(5)
        m1.metric("Total", total)
        m2.metric("Saved", counts.get("saved", 0))
        m3.metric("Applied", counts.get("applied", 0))
        m4.metric("Interview", counts.get("interview", 0))
        m5.metric("Accepted", counts.get("accepted", 0))

        st.write("")
        if total == 0:
            with st.container(border=True):
                st.info("Your tracker is empty. Switch to **Chat** to search and save your first opportunity.")
        else:
            chart_bg = "#24201D" if st.session_state.dark_mode else "#FFFFFF"
            chart_text = "#A89F96" if st.session_state.dark_mode else "#6E655F"
            chart_grid = "#35302B" if st.session_state.dark_mode else "#EAE4DC"
            cat_bar_color = "#7D746D" if st.session_state.dark_mode else "#4A443F"

            chart_left, chart_right = st.columns(2)
            with chart_left:
                with st.container(border=True):
                    st.subheader("Pipeline by stage")
                    stage_df = pd.DataFrame(
                        {"Stage": db.STATUS_ORDER, "Count": [counts[s] for s in db.STATUS_ORDER]}
                    )
                    stage_chart = (
                        alt.Chart(stage_df)
                        .mark_bar(color="#B54908", cornerRadiusTopLeft=4, cornerRadiusTopRight=4)
                        .encode(
                            x=alt.X("Stage:N", sort=db.STATUS_ORDER, axis=alt.Axis(labelAngle=0, title=None)),
                            y=alt.Y("Count:Q", axis=alt.Axis(tickMinStep=1, title=None)),
                        )
                        .properties(height=240, background=chart_bg)
                        .configure_view(strokeWidth=0, fill=chart_bg)
                        .configure_axis(labelColor=chart_text, gridColor=chart_grid, domainColor=chart_grid)
                    )
                    st.altair_chart(stage_chart, theme=None, use_container_width=True)
            with chart_right:
                with st.container(border=True):
                    st.subheader("By category")
                    cat_counts = db.category_counts(user_id=USER_ID)
                    if cat_counts:
                        cat_df = pd.DataFrame(
                            {"Category": list(cat_counts.keys()), "Count": list(cat_counts.values())}
                        )
                        cat_chart = (
                            alt.Chart(cat_df)
                            .mark_bar(color=cat_bar_color, cornerRadiusTopLeft=4, cornerRadiusTopRight=4)
                            .encode(
                                x=alt.X("Category:N", axis=alt.Axis(labelAngle=0, title=None)),
                                y=alt.Y("Count:Q", axis=alt.Axis(tickMinStep=1, title=None)),
                            )
                            .properties(height=240, background=chart_bg)
                            .configure_view(strokeWidth=0, fill=chart_bg)
                            .configure_axis(labelColor=chart_text, gridColor=chart_grid, domainColor=chart_grid)
                        )
                        st.altair_chart(cat_chart, theme=None, use_container_width=True)

            with st.container(border=True):
                st.subheader("Saved opportunities")
                f1, f2 = st.columns(2)
                status_filter = f1.selectbox("Status", ["all", *db.STATUS_ORDER])
                cat_filter = f2.selectbox("Category", ["all", "scholarship", "internship", "job", "fellowship"])
                rows = db.fetch_opportunities(
                    "" if status_filter == "all" else status_filter,
                    "" if cat_filter == "all" else cat_filter,
                    50,
                    user_id=USER_ID,
                )
                if rows:
                    trs = []
                    for r in rows:
                        url = r.get("url") or ""
                        link_html = (
                            f'<a href="{html.escape(url, quote=True)}" target="_blank">Open ↗</a>'
                            if url.startswith(("http://", "https://"))
                            else "—"
                        )
                        trs.append(
                            "<tr>"
                            f"<td>{int(r['id'])}</td>"
                            f'<td><span class="stage-pill">{html.escape(str(r["status"]))}</span></td>'
                            f"<td>{html.escape(str(r['title']))}</td>"
                            f"<td>{html.escape(str(r['organization']))}</td>"
                            f"<td>{html.escape(str(r['category']))}</td>"
                            f"<td>{html.escape(str(r.get('deadline') or '—'))}</td>"
                            f"<td>{link_html}</td>"
                            "</tr>"
                        )
                    table_html = (
                        '<div class="opp-table-wrap"><table class="opp-table">'
                        "<thead><tr><th>ID</th><th>Status</th><th>Title</th><th>Organization</th>"
                        "<th>Category</th><th>Deadline</th><th>Link</th></tr></thead>"
                        f"<tbody>{''.join(trs)}</tbody></table></div>"
                    )
                    st.markdown(table_html, unsafe_allow_html=True)
                else:
                    st.caption("No opportunities match the selected filters.")

# --- Right Context Panel ---
with right_col:
    st.markdown('<div class="right-section-title">Your CV</div>', unsafe_allow_html=True)
    cv_files = db.list_user_cvs(USER_ID)
    if cv_files:
        active_cv = html.escape(cv_files[0])
        st.markdown(
            f"""
            <div class="cv-card">
                <div class="cv-card-name">{active_cv}</div>
                <div class="cv-card-sub">Saved to your profile for matching</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            """
            <div class="cv-card">
                <div class="cv-card-name">No CV uploaded</div>
                <div class="cv-card-sub">Add a TXT, MD, or PDF file below</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    uploaded = st.file_uploader(
        "Replace CV (TXT, MD, PDF)",
        type=["txt", "md", "pdf"],
        label_visibility="visible",
    )
    if uploaded is not None:
        ok, msg = _safe_save_cv(uploaded)
        if ok:
            st.success(msg)
        else:
            st.error(msg)

    st.write("")
    st.markdown('<div class="right-section-title">Upcoming deadlines</div>', unsafe_allow_html=True)
    due_soon = db.upcoming(30, user_id=USER_ID)
    if not due_soon:
        st.markdown(
            '<div class="right-muted">Nothing to show yet. Save an opportunity and its deadline appears here.</div>',
            unsafe_allow_html=True,
        )
    else:
        for item in due_soon[:5]:
            st.markdown(
                f"""
                <div class="deadline-item">
                    <div class="deadline-title">{item['title']}</div>
                    <div class="deadline-meta">{item['organization']} · {item['deadline']}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
