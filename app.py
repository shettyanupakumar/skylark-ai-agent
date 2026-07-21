"""
Streamlit chat interface for the Skylark Drones BI Agent.

Run locally with:  streamlit run app.py
Deploy on Streamlit Community Cloud by pointing it at this file - set
MONDAY_API_TOKEN, MONDAY_DEALS_BOARD_ID, MONDAY_WORK_ORDERS_BOARD_ID, and
ANTHROPIC_API_KEY as "Secrets" in the app settings (see README).
"""

import os

import streamlit as st
from dotenv import load_dotenv

load_dotenv()

from agent import BIAgent  # noqa: E402  (import after load_dotenv)

st.set_page_config(page_title="Skylark BI Agent", page_icon="📊", layout="centered")

st.title("📊 Skylark Drones — BI Agent")
st.caption(
    "Ask founder-level questions about pipeline, revenue, or sector performance. "
    "Answers are pulled live from monday.com, not cached spreadsheets."
)

missing = [
    var for var in (
        "GROQ_API_KEY", "MONDAY_API_TOKEN",
        "MONDAY_DEALS_BOARD_ID", "MONDAY_WORK_ORDERS_BOARD_ID",
    )
    if not os.environ.get(var)
]
if missing:
    st.error(
        "Missing required configuration: " + ", ".join(missing) +
        ".\n\nSet these as environment variables (locally, in a `.env` file) "
        "or as Secrets (if deployed on Streamlit Cloud). See README.md."
    )
    st.stop()

if "agent" not in st.session_state:
    st.session_state.agent = BIAgent()
if "display_messages" not in st.session_state:
    st.session_state.display_messages = []

with st.sidebar:
    st.subheader("Try asking")
    st.markdown(
        "- How's our pipeline looking for the energy sector this quarter?\n"
        "- What's our total receivable amount right now?\n"
        "- Which sector has the most deals stuck in negotiation?\n"
        "- Give me a leadership update on revenue and pipeline\n"
        "- How much have we collected vs billed in Mining?"
    )
    if st.button("🔄 Reset conversation"):
        st.session_state.agent.reset()
        st.session_state.display_messages = []
        st.rerun()

for msg in st.session_state.display_messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

prompt = st.chat_input("Ask a business question…")
if prompt:
    st.session_state.display_messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        with st.spinner("Pulling live data from monday.com…"):
            try:
                answer = st.session_state.agent.ask(prompt)
            except Exception as e:  # noqa: BLE001
                answer = (
                    f"⚠️ Something went wrong talking to monday.com or Claude: {e}\n\n"
                    "If this mentions authentication, double check your API tokens "
                    "and board IDs in the app configuration."
                )
        st.markdown(answer)
    st.session_state.display_messages.append({"role": "assistant", "content": answer})
