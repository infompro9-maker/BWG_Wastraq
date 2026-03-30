#!/usr/bin/env python3
"""
Script to send existing submission data to Google Sheets
"""
from database import SessionLocal
from models import Submission, Vendor, Collector
from google_sheets_service import google_sheets_service
from datetime import datetime
import pytz

def send_submission_to_sheets():
    print("=== Sending Existing Submission to Google Sheets ===")
    
    # Initialize Google Sheets service
    google_sheets_service.set_spreadsheet_id('1Pj5DsCT0S9XyvUMJX4cl4qKxDqmmqHBHmF7mGdgZ_4k')
    
    session = SessionLocal()
    
    try:
        # Get the first submission
        submission = session.query(Submission).first()
        if not submission:
            print("No submissions found in database")
            return
        
        print(f"Found submission ID: {submission.id}")
        
        # Get related vendor data
        vendor = session.query(Vendor).get(submission.vendor_id) if submission.vendor_id else None
        collector = session.query(Collector).get(submission.collector_id) if submission.collector_id else None
        
        # Prepare submission data for Google Sheets (matching current headers)
        submission_data = {
            "timestamp": submission.timestamp,
            "collector_id": submission.collector_id,
            "collector_custom_id": collector.custom_id if collector else '',  # NMFC0001 format
            "vendor_custom_id": vendor.custom_id if vendor else '',  # NMFV0001 format
            "collector_name": submission.collector_name,
            "collector_mobile": submission.collector_mobile,
            "entity_name": submission.entity_name,
            "vendor_permanent_phone_number": submission.vendor_phone,
            "vendor_permanent_whatsapp_number": vendor.permanent_whatsapp_number if vendor else '',
            "vendor_email": submission.vendor_email,
            "vendor_gstin": submission.vendor_gstin,
            "vendor_trade_license": submission.vendor_trade_license,
            "vendor_trade_license_validity_date": vendor.trade_licence_validity_date if vendor else '',
            "zone": submission.zone,
            "ward": submission.ward,
            "vendor_address": submission.vendor_address,
            "type_of_waste": submission.type_of_waste,
            "quantity_kg": submission.quantity_kg,
            "location": submission.location,
            "pin_code_number": vendor.pin_code_number if vendor else '',
            "image_path": submission.image_path,
            "geo_lat": submission.geo_lat,
            "geo_lon": submission.geo_lon
        }
        
        print("Submission data prepared:")
        print(f"  - Timestamp: {submission_data['timestamp']}")
        print(f"  - Vendor: {submission_data['entity_name']}")
        print(f"  - Collector: {submission_data['collector_name']}")
        print(f"  - Type: {submission_data['type_of_waste']}")
        print(f"  - Quantity: {submission_data['quantity_kg']} KG")
        print(f"  - Pin Code: {submission_data['pin_code_number']}")
        
        # Send to Google Sheets
        print("\nSending to Google Sheets...")
        success = google_sheets_service.append_submission_data(submission_data)
        
        if success:
            print("Successfully sent submission to Google Sheets!")
        else:
            print("Failed to send submission to Google Sheets")
            
    except Exception as e:
        print(f"Error: {e}")
    finally:
        session.close()

if __name__ == "__main__":
    send_submission_to_sheets()
