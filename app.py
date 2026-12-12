"""Streamlit chat UI:  streamlit run app.py"""
import json

import streamlit as st
from dotenv import load_dotenv

from mission_control.agent import AgentError, MissionControlAgent
from mission_control.config import ConfigError, load_llm_config

load_dotenv()
st.set_page_config(page_title="Mission Control Agent", page_icon="🛰️")
st.title("🛰️ Mission Control Agent")
st.caption("Ask about satellites: where they are now, when they pass over you, and whether you can see them.")

try:
    config = load_llm_config()
except ConfigError as exc:
    st.error(f"{exc} Then restart the app.")
    st.stop()

if "agent" not in st.session_state:
    st.session_state.agent = MissionControlAgent(config=config)
    st.session_state.history = []  # list of (role, text, tool_calls)

for role, text, calls in st.session_state.history:
    with st.chat_message(role):
        st.markdown(text)
        if calls:
            with st.expander(f"Agent used {len(calls)} tool call(s)"):
                for c in calls:
                    st.markdown(f"**{c.name}**")
                    st.code(json.dumps(c.input, indent=2), language="json")
                    st.code(json.dumps(c.output, indent=2)[:3000], language="json")

if question := st.chat_input("When can I see the ISS from Prayagraj this week?"):
    st.session_state.history.append(("user", question, None))
    with st.chat_message("user"):
        st.markdown(question)
    with st.chat_message("assistant"):
        try:
            with st.spinner("Contacting Mission Control..."):
                result = st.session_state.agent.ask(question)
        except AgentError as exc:
            st.error(str(exc))
            st.stop()
        st.markdown(result.answer)
    st.session_state.history.append(("assistant", result.answer, result.tool_calls))
    st.rerun()
