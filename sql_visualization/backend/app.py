# backend/app.py
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import json
import pandas as pd
import ast
from sqlalchemy import text

from .db_config import db
from .chains import generate_sql_from_question, answer_chain, viz_chain, clean_and_parse_viz_json

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

class QueryRequest(BaseModel):
    user_question: str

@app.post("/ask")
def ask_db(req: QueryRequest):
    user_question = req.user_question

    # 1) question -> SQL
    sql_query = generate_sql_from_question(user_question)

    # 2) run SQL on Postgres using pandas for convenience
    with db._engine.connect() as conn:
        try:
            df = pd.read_sql(text(sql_query), conn)
        except Exception as e:
            # If SQL fails, return error
            return {
                "error": str(e),
                "sql": sql_query,
                "answer": "The generated SQL caused an error.",
                "rows": [],
                "viz_plan": {
                    "chart_type": "table",
                    "x_field": None,
                    "y_field": None,
                    "title": "Error",
                    "explanation": "SQL execution failed."
                }
            }

    rows_jsonable = df.to_dict(orient="records")
    rows_json = json.dumps(rows_jsonable, default=str)

    # 3) natural language answer
    ans_msg = answer_chain.invoke({
        "user_question": user_question,
        "sql_query": sql_query,
        "rows_json": rows_json
    })
    answer_text = ans_msg.content

    # 4) visualization plan
    viz_raw = viz_chain.invoke({
        "user_question": user_question,
        "sql_query": sql_query,
        "rows_json": rows_json
    })

    viz_plan = clean_and_parse_viz_json(viz_raw)

    # If parsing failed or keys are missing → fallback
    if not isinstance(viz_plan, dict):
        viz_plan = {
            "chart_type": "table",
            "x_field": None,
            "y_field": None,
            "title": "Table view",
            "explanation": "Fallback visualization (JSON parse failed)."
        }

    # Validate chart_type and columns exist in df
    valid_chart_types = {"bar", "line", "pie", "table"}
    chart_type = viz_plan.get("chart_type", "table")
    x_field = viz_plan.get("x_field")
    y_field = viz_plan.get("y_field")

    if chart_type not in valid_chart_types:
        chart_type = "table"

    # if DataFrame is empty or columns not present -> table
    if df is None or df.empty:
        chart_type = "table"
        x_field = None
        y_field = None
    else:
        cols = set(df.columns.tolist())
        if x_field not in cols or (chart_type != "table" and y_field not in cols):
            # If LLM suggested wrong column names → just show table
            chart_type = "table"
            x_field = None
            y_field = None

    viz_plan["chart_type"] = chart_type
    viz_plan["x_field"] = x_field
    viz_plan["y_field"] = y_field

    return {
        "answer": answer_text,
        "sql": sql_query,
        "rows": rows_jsonable,
        "viz_plan": viz_plan
    }
