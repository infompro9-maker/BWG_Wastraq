#!/usr/bin/env python3
"""
Test script to test collector login functionality
"""
from database import SessionLocal
from models import Collector
from werkzeug.security import check_password_hash

def test_collector_login():
    print("=== Testing Collector Login ===")
    
    session = SessionLocal()
    
    try:
        # Get all collectors
        collectors = session.query(Collector).all()
        print(f"Found {len(collectors)} collectors in database")
        
        for collector in collectors:
            print(f"Collector ID: {collector.id}")
            print(f"Name: {collector.collector_name}")
            print(f"Mobile: {collector.mobile_number}")
            print(f"Password Hash: {collector.password[:20]}...")
            
            # Test password check
            test_password = "123456"  # Common test password
            password_valid = check_password_hash(collector.password, test_password)
            print(f"Password '123456' valid: {password_valid}")
            
            # Test with empty password
            empty_valid = check_password_hash(collector.password, "")
            print(f"Empty password valid: {empty_valid}")
            
            print("-" * 50)
            
    except Exception as e:
        print(f"❌ Error: {e}")
    finally:
        session.close()

if __name__ == "__main__":
    test_collector_login()
