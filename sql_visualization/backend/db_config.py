
import os
from dotenv import load_dotenv
from sqlalchemy import create_engine
from langchain_community.utilities import SQLDatabase

load_dotenv()

DB_URL = os.getenv("DB_URL")

# SQLAlchemy engine for PostgreSQL
engine = create_engine(DB_URL)

# LangChain SQLDatabase wrapper
db = SQLDatabase(engine)
