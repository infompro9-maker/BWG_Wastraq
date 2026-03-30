#!/usr/bin/env python3
"""
Script to check all database tables and their structure
"""
from database import engine
from sqlalchemy import text

def check_tables():
    print("=== Checking Database Tables ===")
    
    try:
        with engine.connect() as conn:
            # Check submissions table structure
            print("\n--- SUBMISSIONS TABLE STRUCTURE ---")
            result = conn.execute(text('DESCRIBE submissions'))
            for row in result:
                print(f"{row[0]:30} | {row[1]:15} | {row[2]:10} | {row[3]:10} | {row[4]:10} | {row[5]:10}")
            
            # Check vendors table structure
            print("\n--- VENDORS TABLE STRUCTURE ---")
            result = conn.execute(text('DESCRIBE vendors'))
            for row in result:
                print(f"{row[0]:30} | {row[1]:15} | {row[2]:10} | {row[3]:10} | {row[4]:10} | {row[5]:10}")
            
            # Check collectors table structure
            print("\n--- COLLECTORS TABLE STRUCTURE ---")
            result = conn.execute(text('DESCRIBE collectors'))
            for row in result:
                print(f"{row[0]:30} | {row[1]:15} | {row[2]:10} | {row[3]:10} | {row[4]:10} | {row[5]:10}")
                
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    check_tables()
