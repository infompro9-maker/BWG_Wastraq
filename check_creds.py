#!/usr/bin/env python3
"""
Script to check Google Sheets credentials
"""
import json
import os

def check_credentials():
    print("=== Checking Google Sheets Credentials ===")
    
    creds_path = '../Creds.json'
    
    try:
        print(f"File exists: {os.path.exists(creds_path)}")
        print(f"File size: {os.path.getsize(creds_path)} bytes")
        
        with open(creds_path, 'r') as f:
            data = json.load(f)
        
        print(f"Has client_email: {'client_email' in data}")
        print(f"Has private_key: {'private_key' in data}")
        print(f"Has project_id: {'project_id' in data}")
        print(f"Has type: {'type' in data}")
        
        if 'client_email' in data:
            print(f"Client email: {data['client_email']}")
        if 'project_id' in data:
            print(f"Project ID: {data['project_id']}")
        if 'type' in data:
            print(f"Type: {data['type']}")
            
    except Exception as e:
        print(f"Error reading credentials: {e}")

if __name__ == "__main__":
    check_credentials()
