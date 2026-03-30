#!/usr/bin/env python3
"""
Script to check database configuration and environment variables
"""
import os
from dotenv import load_dotenv

def check_database_info():
    print("=== DATABASE CONFIGURATION CHECK ===")
    
    # Load environment variables
    load_dotenv()
    
    # print("\n📋 Environment Variables:")
    # print(f"DB_HOST: {os.getenv('DB_HOST', 'Not set (using default: 68.178.161.186)')}")
    # print(f"DB_PORT: {os.getenv('DB_PORT', 'Not set (using default: 3306)')}")
    # print(f"DB_USER: {os.getenv('DB_USER', 'Not set (using default: admin_nmf_db_D)')}")
    # print(f"DB_PASSWORD: {os.getenv('DB_PASSWORD', 'Not set (using default: Stem$#db2025)')}")
    # print(f"DB_NAME: {os.getenv('DB_NAME', 'Not set (using default: admin_nmf_db_D)')}")
    print("\n📋 Environment Variables:")
    print(f"DB_HOST: {os.getenv('DB_HOST', 'Not set (using default: 127.0.0.1)')}")
    print(f"DB_PORT: {os.getenv('DB_PORT', 'Not set (using default: 3306)')}")
    print(f"DB_USER: {os.getenv('DB_USER', 'Not set (using default: root)')}")
    print(f"DB_PASSWORD: {os.getenv('DB_PASSWORD', 'Not set (using default: root)')}")
    print(f"DB_NAME: {os.getenv('DB_NAME', 'Not set (using default: nmff)')}")
    # print("\n📋 Environment Variables:")
    # print(f"DB_HOST: {os.getenv('DB_HOST', 'Not set (using default:103.118.17.227)')}")
    # print(f"DB_PORT: {os.getenv('DB_PORT', 'Not set (using default: 3306)')}")
    # print(f"DB_USER: {os.getenv('DB_USER', 'Not set (using default: ourtestzone_nmgtest)')}")
    # print(f"DB_PASSWORD: {os.getenv('DB_PASSWORD', 'Not set (using default: Nmf$#db2026)')}")
    # print(f"DB_NAME: {os.getenv('DB_NAME', 'Not set (using default: nmftest)')}")
    
    print("\n📋 Current Database Configuration:")
    try:
        from database import DB_HOST, DB_PORT, DB_USER, DB_PASSWORD, DB_NAME, DATABASE_URL, DB_TYPE
        print(f"Host: {DB_HOST}")
        print(f"Port: {DB_PORT}")
        print(f"User: {DB_USER}")
        print(f"Password: {DB_PASSWORD}")
        print(f"Database: {DB_NAME}")
        print(f"Type: {DB_TYPE}")
        print(f"Full URL: {DATABASE_URL}")
    except Exception as e:
        print(f"Error loading database config: {e}")
    
    print("\n📋 Files to Check:")
    print("1. .env file (if exists)")
    print("2. database.py file")
    print("3. requirements.txt")
    
    print("\n📋 Database Connection Test:")
    try:
        from database import engine
        from sqlalchemy import text
        with engine.connect() as conn:
            result = conn.execute(text('SELECT VERSION()'))
            version = result.fetchone()[0]
            print(f"✅ Database connection successful!")
            print(f"MySQL Version: {version}")
    except Exception as e:
        print(f"❌ Database connection failed: {e}")
    
    # Check if .env file exists
    env_file = os.path.join(os.path.dirname(__file__), '..', '.env')
    if os.path.exists(env_file):
        print(f"\n✅ .env file found at: {env_file}")
        try:
            with open(env_file, 'r') as f:
                content = f.read()
                print("📄 .env file contents:")
                print(content)
        except Exception as e:
            print(f"❌ Error reading .env file: {e}")
    else:
        print(f"\n❌ .env file not found at: {env_file}")
        print("💡 You may need to create a .env file with your database credentials")

if __name__ == "__main__":
    check_database_info()
