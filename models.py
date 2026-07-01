from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey, Text, Date, Numeric, Enum
from sqlalchemy.orm import relationship
from datetime import datetime
import pytz
from database import Base, SessionLocal

# IST timezone for consistent timestamp handling
IST = pytz.timezone('Asia/Kolkata')

def generate_vendor_custom_id():
    """Generate custom vendor ID in format NMFV0001, NMFV0002, etc."""
    import time
    try:
        with SessionLocal() as db:
            # Get the highest custom_id
            last_vendor = db.query(Vendor).order_by(Vendor.id.desc()).first()
            
            if last_vendor and last_vendor.custom_id:
                # Extract number from existing custom_id
                try:
                    last_number = int(last_vendor.custom_id.replace('NMFV', ''))
                    new_number = last_number + 1
                except:
                    new_number = 1
            else:
                new_number = 1
                
            return f"NMFV{new_number:04d}"
    except Exception as e:
        print(f"Error generating custom ID: {e}")
        # Fallback to timestamp
        return f"NMFV{int(time.time())}"

def generate_collector_custom_id():
    """Generate custom collector ID in format NMFC0001, NMFC0002, etc."""
    with SessionLocal() as db:
        last_collector = db.query(Collector).order_by(Collector.custom_id.desc()).first()
        if last_collector and last_collector.custom_id:
            last_number = int(last_collector.custom_id[4:])
            new_number = last_number + 1
        else:
            new_number = 1
        return f"NMFC{new_number:04d}"

def generate_vehicle_custom_id():
    """Generate custom vehicle ID in format NMFVECH0001, NMFVECH0002, etc."""
    with SessionLocal() as db:
        last_vehicle = db.query(VehicleDetails).order_by(VehicleDetails.custom_vehicle_id.desc()).first()
        if last_vehicle and last_vehicle.custom_vehicle_id:
            last_number = int(last_vehicle.custom_vehicle_id[7:])
            new_number = last_number + 1
        else:
            new_number = 1
        return f"NMFVECH{new_number:04d}"

class Admin(Base):
    __tablename__ = "admins"
    id = Column(Integer, primary_key=True)
    username = Column(String(100), unique=True, nullable=False)
    password = Column(String(255), nullable=False)
    name = Column(String(200), nullable=True)
    email = Column(String(50), unique=True, nullable=True)
    role = Column(String(50), nullable=True, default="admin")

class Vendor(Base):
    __tablename__ = "vendors"
    id = Column(Integer, primary_key=True)
    custom_id = Column(String(20), unique=True, nullable=False)
    zonenumber = Column(String(10), nullable=False)
    wardnumber = Column(String(100), nullable=False)
    registered_entity_name = Column(String(200), nullable=False)
    business_name = Column(String(200), nullable=True) 
    permanent_phone_number = Column(String(10), nullable=False)
    permanent_whatsapp_number = Column(String(10), nullable=True)
    email_id = Column(String(200), nullable=False)
    gstin = Column(String(50), nullable=False)
    trade_license_number = Column(String(50), nullable=False)
    trade_licence_validity_date = Column(Date, nullable=True)
    ENTITY_address = Column(Text, nullable=False)
    pin_code_number = Column(String(6), nullable=True)
    qr_code_path = Column(String(300))
    # ✅ ADD THESE TWO LINES:
    revenue_tax_document_path = Column(String(500), nullable=True)
    revenue_tax_document_name = Column(String(255), nullable=True)

class Collector(Base):
    __tablename__ = "collectors"
    id = Column(Integer, primary_key=True)
    custom_id = Column(String(20), unique=True, nullable=False)
    collector_name = Column(String(200), nullable=False)
    mobile_number = Column(String(10), unique=True, nullable=False)
    password = Column(String(255), nullable=False)
class Submission(Base):
    __tablename__ = "submissions"
    id = Column(Integer, primary_key=True)
    timestamp = Column(DateTime, default=lambda: datetime.now(IST))
    vendor_id = Column(Integer, ForeignKey('vendors.id'))
    collector_id = Column(Integer, ForeignKey('collectors.id'))
    zone = Column(String(10))
    ward = Column(String(100))
    registered_entity_name = Column(String(200))  # CHANGED from entity_name
    vendor_business_name = Column(String(200), nullable=True) 
    vendor_phone = Column(String(50))
    vendor_email = Column(String(200))
    vendor_address = Column(Text)
    vendor_gstin = Column(String(50), nullable=True)
    vendor_trade_license = Column(String(50), nullable=True)
    collector_name = Column(String(200))
    collector_mobile = Column(String(50))
    type_of_waste = Column(String(20), nullable=False)
    quantity_kg = Column(Float)
    location = Column(String(500))
    image_path = Column(String(300))
    geo_lat = Column(String(50))
    geo_lon = Column(String(50))

    # 👇 ADD THESE 6 LINES HERE (EXACTLY AS SHOWN)
    dry_waste_total = Column(Float, default=0.0)
    wet_waste_total = Column(Float, default=0.0)
    entries_count = Column(Integer, default=0)
    dry_entries_count = Column(Integer, default=0)
    wet_entries_count = Column(Integer, default=0)
    multiple_image_paths = Column(Text, nullable=True)
    
    # NEW: Auto fields (from Bluetooth)
    auto_dry_waste_total = Column(Float, default=0.0)   # Auto Dry Total
    auto_wet_waste_total = Column(Float, default=0.0)   # Auto Wet Total
    auto_total = Column(Float, default=0.0)             # Auto Total
    weight_difference = Column(Float, default=0.0)      # |Manual - Auto|
    validation_status = Column(String(20), default='Pending')  # 'Accurate' or 'Problem'


    # 👇 THESE RELATIONSHIPS STAY AS THEY ARE
    vendor = relationship("Vendor")
    collector = relationship("Collector")

class VehicleDetails(Base):
    __tablename__ = "vehicle_details"
    id = Column(Integer, primary_key=True, autoincrement=True)
    vehicle_number = Column(String(50), unique=True, nullable=False)
    gps_id = Column(String(100), unique=True, nullable=True)  # Added: store GPS device ID
    custom_vehicle_id = Column(String(50), unique=True, nullable=False)

class GPSTracking(Base):
    __tablename__ = "gps_tracking"
    id = Column(Integer, primary_key=True, autoincrement=True)
    vehicle_number = Column(String(50), ForeignKey('vehicle_details.vehicle_number'), nullable=False)
    latitude = Column(Float)
    longitude = Column(Float)
    speed = Column(Float)
    direction = Column(String(20))
    satellite_count = Column(Integer)
    fix_status = Column(String(20))
    timestamp = Column(DateTime, default=lambda: datetime.now(IST))

    vehicle = relationship("VehicleDetails")

class VehicleDistanceSummary(Base):
    __tablename__ = "vehicle_distance_summary"
    id = Column(Integer, primary_key=True, autoincrement=True)
    vehicle_number = Column(String(50), ForeignKey('vehicle_details.vehicle_number'), nullable=False)
    period = Column(String(20))
    start_date = Column(Date)
    end_date = Column(Date)
    total_distance_km = Column(Float)

    vehicle = relationship("VehicleDetails")

class WeighingMachine(Base):
    __tablename__ = "weighing_machines"
    id = Column(Integer, primary_key=True)
    machine_id = Column(String(50), unique=True, nullable=False)  # NMFSCL0001 format
    machine_name = Column(String(100), nullable=False)
    bluetooth_name = Column(String(100), nullable=False)  # ESP32 Bluetooth name
    location = Column(String(200), nullable=True)
    is_active = Column(Integer, default=1)
    qr_code_path = Column(String(300), nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(IST))
    last_calibration = Column(Date, nullable=True) 


class CollectorDraftSession(Base):
    __tablename__ = "collector_draft_sessions"

    id = Column(Integer, primary_key=True, autoincrement=True)

    draft_session_id = Column(String(100), nullable=False, unique=True, index=True)

    collector_id = Column(Integer, nullable=False, index=True)
    vendor_id = Column(Integer, nullable=True, index=True)

    location = Column(Text, nullable=True)
    geo_lat = Column(String(50), nullable=True)
    geo_lon = Column(String(50), nullable=True)

    status = Column(
        Enum("draft", "submitted", "cancelled"),
        nullable=False,
        default="draft"
    )

    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)
    submitted_at = Column(DateTime, nullable=True)


class CollectorDraftEntry(Base):
    __tablename__ = "collector_draft_entries"

    id = Column(Integer, primary_key=True, autoincrement=True)

    draft_session_id = Column(String(100), nullable=False, index=True)

    collector_id = Column(Integer, nullable=False, index=True)
    vendor_id = Column(Integer, nullable=True, index=True)

    waste_type = Column(
        Enum("Dry Waste", "Wet Waste"),
        nullable=False
    )

    manual_weight = Column(Numeric(10, 2), nullable=False, default=0.00)
    auto_weight = Column(Numeric(10, 2), nullable=False, default=0.00)

    photo_path = Column(String(255), nullable=True)

    entry_index = Column(Integer, nullable=True)

    status = Column(
        Enum("draft", "submitted", "deleted"),
        nullable=False,
        default="draft"
    )

    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)


    
         