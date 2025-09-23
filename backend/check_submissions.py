#!/usr/bin/env python3
"""
Script to check all submissions and verify all fields are saved correctly
"""
from database import SessionLocal
from models import Submission, Vendor, Collector

def check_submissions():
    print("=== Checking All Submissions ===")
    
    session = SessionLocal()
    
    try:
        submissions = session.query(Submission).all()
        print(f"Total submissions found: {len(submissions)}")
        
        for i, submission in enumerate(submissions, 1):
            print(f"\n--- Submission {i} ---")
            print(f"ID: {submission.id}")
            print(f"Timestamp: {submission.timestamp}")
            print(f"Vendor ID: {submission.vendor_id}")
            print(f"Collector ID: {submission.collector_id}")
            print(f"Zone: {submission.zone}")
            print(f"Ward: {submission.ward}")
            print(f"Entity Name: {submission.entity_name}")
            print(f"Vendor Phone: {submission.vendor_phone}")
            print(f"Vendor Email: {submission.vendor_email}")
            print(f"Vendor Address: {submission.vendor_address}")
            print(f"Vendor GSTIN: {submission.vendor_gstin}")
            print(f"Vendor Trade License: {submission.vendor_trade_license}")
            print(f"Collector Name: {submission.collector_name}")
            print(f"Collector Mobile: {submission.collector_mobile}")
            print(f"Type of Waste: {submission.type_of_waste}")
            print(f"Quantity (KG): {submission.quantity_kg}")
            print(f"Location: {submission.location}")
            print(f"Image Path: {submission.image_path}")
            print(f"Geo Latitude: {submission.geo_lat}")
            print(f"Geo Longitude: {submission.geo_lon}")
            
            # Check if vendor exists and get additional details
            if submission.vendor_id:
                vendor = session.query(Vendor).get(submission.vendor_id)
                if vendor:
                    print(f"Vendor Pin Code: {vendor.pin_code_number}")
                    print(f"Vendor WhatsApp: {vendor.permanent_whatsapp_number}")
                    print(f"Vendor Trade License Validity: {vendor.trade_licence_validity_date}")
                else:
                    print("Vendor not found in database!")
            
            # Check if collector exists
            if submission.collector_id:
                collector = session.query(Collector).get(submission.collector_id)
                if collector:
                    print(f"Collector Name (from Collector table): {collector.collector_name}")
                    print(f"Collector Mobile (from Collector table): {collector.mobile_number}")
                else:
                    print("Collector not found in database!")
            
            print("-" * 50)
            
    except Exception as e:
        print(f"Error: {e}")
    finally:
        session.close()

if __name__ == "__main__":
    check_submissions()
