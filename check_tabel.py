#!/usr/bin/env python3
from database import engine
from sqlalchemy import inspect

def check_tables():
    inspector = inspect(engine)
    tables = inspector.get_table_names()
    
    print("Existing tables:", tables)
    
    if 'weighing_machines' in tables:
        print("✅ weighing_machines table exists!")
    else:
        print("❌ weighing_machines table does NOT exist!")
        print("You need to run the app once to create the table.")

if __name__ == "__main__":
    check_tables()