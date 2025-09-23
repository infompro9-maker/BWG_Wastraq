#!/usr/bin/env python3
"""
Script to check Google Sheets headers and compare with our data structure
"""

import os
import sys
from google.oauth2.service_account import Credentials
from googleapiclient.discovery import build
import json

# Add backend directory to path
sys.path.append('backend')

def check_google_sheets_headers():
    """Check the headers in Google Sheets and compare with our data structure"""
    
    # Google Sheets configuration
    SPREADSHEET_ID = "1Pj5DsCT0S9XyvUMJX4cl4qKxDqmmqHBHmF7mGdgZ_4k"
    CREDS_FILE = "backend/Creds.json"
    
    # Check if credentials file exists
    if not os.path.exists(CREDS_FILE):
        print(f"❌ Credentials file not found: {CREDS_FILE}")
        return
    
    try:
        # Load credentials
        credentials = Credentials.from_service_account_file(
            CREDS_FILE,
            scopes=['https://www.googleapis.com/auth/spreadsheets']
        )
        
        # Build the service
        service = build('sheets', 'v4', credentials=credentials)
        
        # Get the spreadsheet
        sheet = service.spreadsheets()
        
        # Get the first row (headers)
        result = sheet.values().get(
            spreadsheetId=SPREADSHEET_ID,
            range='Sheet1!A1:S1'  # Get first row, columns A to S
        ).execute()
        
        headers = result.get('values', [[]])[0] if result.get('values') else []
        
        print("📊 GOOGLE SHEETS HEADERS:")
        print("=" * 50)
        for i, header in enumerate(headers, 1):
            print(f"{i:2d}. {header}")
        
        print(f"\n📋 Total headers found: {len(headers)}")
        
        # Expected headers based on our data structure
        expected_headers = [
            "submission_id",
            "submission_datetime", 
            "vendor_id",
            "vendor_entity_name",
            "vendor_phone",
            "vendor_whatsapp",
            "vendor_email",
            "vendor_gstin",
            "vendor_trade_license",
            "vendor_trade_license_validity_date",
            "vendor_address",
            "pin_code_number",
            "vendor_zone",
            "vendor_ward",
            "collector_id",
            "collector_name",
            "collector_mobile",
            "type_of_waste",
            "quantity_kg"
        ]
        
        print("\n🎯 EXPECTED HEADERS (from our code):")
        print("=" * 50)
        for i, header in enumerate(expected_headers, 1):
            print(f"{i:2d}. {header}")
        
        print(f"\n📋 Total expected headers: {len(expected_headers)}")
        
        # Compare headers
        print("\n🔍 COMPARISON:")
        print("=" * 50)
        
        if len(headers) == len(expected_headers):
            print("✅ Header count matches!")
        else:
            print(f"❌ Header count mismatch: Sheets has {len(headers)}, Expected {len(expected_headers)}")
        
        # Check each header
        mismatches = []
        for i, (sheet_header, expected_header) in enumerate(zip(headers, expected_headers)):
            if sheet_header == expected_header:
                print(f"✅ {i+1:2d}. '{sheet_header}' ✓")
            else:
                print(f"❌ {i+1:2d}. '{sheet_header}' ≠ '{expected_header}'")
                mismatches.append((i+1, sheet_header, expected_header))
        
        if mismatches:
            print(f"\n⚠️  Found {len(mismatches)} header mismatches:")
            for row, sheet_val, expected_val in mismatches:
                print(f"   Row {row}: '{sheet_val}' should be '{expected_val}'")
        else:
            print("\n🎉 All headers match perfectly!")
        
        # Check if there are any extra headers in sheets
        if len(headers) > len(expected_headers):
            print(f"\n➕ Extra headers in Google Sheets:")
            for i in range(len(expected_headers), len(headers)):
                print(f"   {i+1}. '{headers[i]}'")
        
        # Check if we're missing any headers
        if len(headers) < len(expected_headers):
            print(f"\n➖ Missing headers in Google Sheets:")
            for i in range(len(headers), len(expected_headers)):
                print(f"   {i+1}. '{expected_headers[i]}'")
        
    except Exception as e:
        print(f"❌ Error checking Google Sheets: {e}")
        return

if __name__ == "__main__":
    check_google_sheets_headers()
