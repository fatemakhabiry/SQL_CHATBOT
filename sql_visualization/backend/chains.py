# backend/chains.py
import json
from langchain_groq import ChatGroq
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from .db_config import db
from dotenv import load_dotenv
import os 
import re

load_dotenv()
## load the GROQ API Key
os.environ['GROQ_API_KEY']=os.getenv("GROQ_API_KEY")
groq_api_key=os.getenv("GROQ_API_KEY")
# LLM config
llm = ChatGroq(groq_api_key=groq_api_key,model="qwen/qwen3-32b", temperature=0.7,streaming=True)

# 1) Question -> SQL query
sql_prompt = ChatPromptTemplate.from_template("""
You are an expert PostgreSQL query writer.

You will be given:
- The database schema
- A user question in natural language

Your job:
- Write a SINGLE valid PostgreSQL SELECT query that answers the question.
- Do NOT explain, do NOT add comments.
- Do NOT use backticks or ```sql```. Just return the SQL.

DATABASE SCHEMA:
{schema}

USER QUESTION:
{question}

SQL QUERY:
""")

sql_prompt = ChatPromptTemplate.from_template("""
You are an expert PostgreSQL query writer.

You will be given:
- The database schema
- A user question

Your job:
- Write a SINGLE valid PostgreSQL SELECT query that answers the question.
- Do NOT explain.
- Do NOT add comments.
- Do NOT wrap it in any tags or markdown.
- Output ONLY the SQL query.

DATABASE SCHEMA:
{schema}

USER QUESTION:
{question}

SQL QUERY:
""")

sql_chain = sql_prompt | llm | StrOutputParser()

def clean_sql_output(raw: str) -> str:
    # 1) remove <think>...</think> blocks if present
    raw = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL | re.IGNORECASE).strip()

    # 2) remove code fences ```sql ... ```
    raw = re.sub(r"```.*?```", "", raw, flags=re.DOTALL).strip()

    # 3) find first SELECT and keep from there
    lower = raw.lower()
    idx = lower.find("select")
    if idx != -1:
        raw = raw[idx:]

    # 4) keep only up to first semicolon (optional but safer)
    if ";" in raw:
        raw = raw.split(";", 1)[0] + ";"

    return raw.strip()

def generate_sql_from_question(question: str) -> str:
    schema = db.get_table_info()
    raw = sql_chain.invoke({"schema": schema, "question": question})
    sql = clean_sql_output(raw)
    return sql

# 2) Answer chain: use result rows to answer in natural language
answer_prompt = ChatPromptTemplate.from_template("""
You are a data analyst.

User question:
{user_question}

SQL query executed:
{sql_query}

Result rows (JSON):
{rows_json}

Explain the answer clearly to a non-technical person.
If the result is empty, say that no data matches the question.
""")

answer_chain = answer_prompt | llm

# 3) Visualization planner chain
viz_prompt = ChatPromptTemplate.from_template("""
You are a data visualization expert.

User question:
{user_question}

SQL executed:
{sql_query}

Result rows (JSON):
{rows_json}

Your job is to choose the best visualization.

Important rules:
- Think about the data type of each column.
- If there are 2 numeric columns or a category + numeric, use bar or line chart.
- If it's just counts by category, bar or pie is okay.
- If the data is not suitable for a chart, choose "table".

Return ONLY valid JSON, nothing else. No explanation outside JSON.
JSON schema:
{{
  "chart_type": "bar|line|pie|table",
  "x_field": "column_name or null",
  "y_field": "column_name or null",
  "title": "short title",
  "explanation": "one short sentence"
}}
""")

# Make LLM return plain string
viz_chain = viz_prompt | llm | StrOutputParser()




def clean_and_parse_viz_json(raw_text: str) -> dict:
    # 1) remove <think>...</think>
    cleaned = re.sub(
        r"<think>.*?</think>",
        "",
        raw_text,
        flags=re.DOTALL | re.IGNORECASE,
    ).strip()

    # 2) keep only JSON between first { and last }
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        cleaned = cleaned[start : end + 1]

    # 3) try json.loads
    try:
        return json.loads(cleaned)
    except Exception:
        # last attempt: replace single quotes and try again
        try:
            cleaned2 = cleaned.replace("'", '"')
            return json.loads(cleaned2)
        except Exception:
            # final fallback handled in app.py
            return None

