#!/usr/bin/env python3
"""
Test script to add a vendor and verify persistence
"""
from database import SessionLocal
from models import Vendor
from datetime import date

def test_vendor_persistence():
    print("=== Testing Vendor Persistence ===")
    
    # Create a test vendor
    session = SessionLocal()
    
    try:
        # Check current vendor count
        current_count = session.query(Vendor).count()
        print(f"Current vendor count: {current_count}")
        
        # Add a test vendor
        test_vendor = Vendor(
            zonenumber='1',
            wardnumber='1', 
            entity_name='Test Vendor Persistence',
            permanent_phone_number='9876543210',
            email_id='test@example.com',
            gstin='TEST123456789',
            trade_license_number='TL123456',
            ENTITY_address='Test Address for Persistence'
        )
        
        session.add(test_vendor)
        session.commit()
        print("✅ Test vendor added successfully")
        
        # Verify vendor was added
        new_count = session.query(Vendor).count()
        print(f"New vendor count: {new_count}")
        
        # Get the vendor details
        vendor = session.query(Vendor).filter(Vendor.entity_name == 'Test Vendor Persistence').first()
        if vendor:
            print(f"✅ Vendor found: ID={vendor.id}, Name={vendor.entity_name}")
        else:
            print("❌ Vendor not found after adding")
            
    except Exception as e:
        print(f"❌ Error: {e}")
        session.rollback()
    finally:
        session.close()
        
    # Test persistence by creating a new session
    print("\n=== Testing Persistence ===")
    session2 = SessionLocal()
    try:
        vendor_count = session2.query(Vendor).count()
        print(f"Vendor count in new session: {vendor_count}")
        
        vendor = session2.query(Vendor).filter(Vendor.entity_name == 'Test Vendor Persistence').first()
        if vendor:
            print(f"✅ Vendor persists: ID={vendor.id}, Name={vendor.entity_name}")
        else:
            print("❌ Vendor does not persist")
            
    except Exception as e:
        print(f"❌ Error in persistence test: {e}")
    finally:
        session2.close()

if __name__ == "__main__":
    test_vendor_persistence()
