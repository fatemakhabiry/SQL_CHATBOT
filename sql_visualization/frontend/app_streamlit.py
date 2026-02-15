# frontend/app_streamlit.py

import streamlit as st
import requests
import pandas as pd
import plotly.express as px

# If backend is local:
API_URL = "http://127.0.0.1:8000"
# If later you use ngrok, replace this with your ngrok https URL.

st.set_page_config(page_title="DB Insight Chatbot", layout="wide")
st.title("📊 DB Insight Chatbot (PostgreSQL + LangChain)")

st.write("Ask questions about your PostgreSQL database in natural language, and get answers + charts.")

# --- Session state for history ---
if "history" not in st.session_state:
    st.session_state.history = []

# --- Sidebar: history ---
with st.sidebar:
    st.header("History")
    if st.session_state.history:
        for i, h in enumerate(reversed(st.session_state.history), start=1):
            st.markdown(f"**Q{i}:** {h['question']}")
            st.code(h["sql"], language="sql")
    else:
        st.write("No queries yet.")

# --- Main input ---
st.subheader("Ask a question")
question = st.text_input("Your question about the data:")

st.caption("Examples:")
st.write("- Show all products")
st.write("- What is the total revenue for each product?")
st.write("- How many orders did each customer make?")
st.write("- Show total sales per category.")
st.write("- What is the daily revenue in November?")

if st.button("Ask") and question:
    if not question.strip():
        st.warning("Please enter a question.")
    else:
        with st.spinner("Thinking..."):
            try:
                res = requests.post(f"{API_URL}/ask", json={"user_question": question})
            except Exception as e:
                st.error(f"Could not reach backend API: {e}")
                st.stop()

        if res.status_code != 200:
            st.error(f"Backend error: {res.status_code} - {res.text}")
            st.stop()

        data = res.json()

        # Handle possible SQL error from backend
        if "error" in data and data["error"]:
            st.error("SQL execution error:")
            st.code(data["error"])
            st.write("Generated SQL:")
            st.code(data.get("sql", ""), language="sql")
        else:
            # --- Show answer ---
            st.subheader("Answer")
            st.write(data.get("answer", "No answer returned."))

            # --- Show SQL ---
            st.subheader("SQL Used")
            st.code(data.get("sql", ""), language="sql")

            # --- Show data table ---
            rows = data.get("rows", [])
            df = None
            if isinstance(rows, list) and rows:
                if isinstance(rows[0], dict):
                    df = pd.DataFrame(rows)
                else:
                    df = pd.DataFrame(rows)

            if df is not None and not df.empty:
                st.subheader("Data")
                st.dataframe(df, use_container_width=True)
            else:
                st.write("No data returned.")

            # --- Show visualization ---
            viz = data.get("viz_plan", {}) or {}
            chart_type = viz.get("chart_type", "table")
            x_field = viz.get("x_field")
            y_field = viz.get("y_field")
            title = viz.get("title", "Chart")
            explanation = viz.get("explanation", "")

            if df is not None and not df.empty:
                st.subheader("Suggested Visualization")
                if explanation:
                    st.write(explanation)

                if chart_type == "bar" and x_field in df.columns and y_field in df.columns:
                    fig = px.bar(df, x=x_field, y=y_field, title=title)
                    st.plotly_chart(fig, use_container_width=True)
                elif chart_type == "line" and x_field in df.columns and y_field in df.columns:
                    fig = px.line(df, x=x_field, y=y_field, title=title)
                    st.plotly_chart(fig, use_container_width=True)
                elif chart_type == "pie" and x_field in df.columns and y_field in df.columns:
                    fig = px.pie(df, names=x_field, values=y_field, title=title)
                    st.plotly_chart(fig, use_container_width=True)
                else:
                    st.write("Showing as table (no suitable chart type or invalid columns).")
                    st.dataframe(df, use_container_width=True)

            # --- Save to history ---
            st.session_state.history.append({
                "question": question,
                "sql": data.get("sql", "")
            })
