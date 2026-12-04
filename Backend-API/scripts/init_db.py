"""Run from Backend-API/: python scripts/init_db.py"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import logging
logging.basicConfig(level=logging.INFO)
from app.db.init_db import init_db
init_db()
print("Database initialised successfully.")
