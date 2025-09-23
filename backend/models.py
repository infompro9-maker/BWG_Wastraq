from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey, Text, Date
from sqlalchemy.orm import relationship
from datetime import datetime
import pytz  # Added for IST timezone handling
from database import Base

# IST timezone for consistent timestamp handling
IST = pytz.timezone('Asia/Kolkata')

class Admin(Base):
    __tablename__ = "admins"
    id = Column(Integer, primary_key=True)
    username = Column(String(100), unique=True, nullable=False)
    password = Column(String(255), nullable=False)  # Increased to 255 for hashed passwords
    name = Column(String(200), nullable=True)
    email = Column(String(50), unique=True, nullable=True)
    role = Column(String(50), nullable=True, default="admin")

class Vendor(Base):
    __tablename__ = "vendors"
    id = Column(Integer, primary_key=True)
    zonenumber = Column(String(10), nullable=False)
    wardnumber = Column(String(100), nullable=False)
    entity_name = Column(String(200), nullable=False)
    permanent_phone_number = Column(String(10), nullable=False)
    permanent_whatsapp_number = Column(String(10), nullable=True)
    email_id = Column(String(200), nullable=False)
    gstin = Column(String(50), nullable=False)
    trade_license_number = Column(String(50), nullable=False)
    trade_licence_validity_date = Column(Date, nullable=True)  # Fixed with proper Date import
    ENTITY_address = Column(Text, nullable=False)
    pin_code_number = Column(String(6), nullable=True)
    qr_code_path = Column(String(300))

class Collector(Base):
    __tablename__ = "collectors"
    id = Column(Integer, primary_key=True)
    collector_name = Column(String(200), nullable=False)
    mobile_number = Column(String(10), unique=True, nullable=False)
    password = Column(String(255), nullable=False)

class Submission(Base):
    __tablename__ = "submissions"
    id = Column(Integer, primary_key=True)
    timestamp = Column(DateTime, default=lambda: datetime.now(IST))  # Use IST instead of UTC
    vendor_id = Column(Integer, ForeignKey('vendors.id'))
    collector_id = Column(Integer, ForeignKey('collectors.id'))
    zone = Column(String(10))
    ward = Column(String(100))
    entity_name = Column(String(200))
    vendor_phone = Column(String(50))
    vendor_email = Column(String(200))
    vendor_address = Column(Text)
    vendor_gstin = Column(String(50), nullable=False)
    vendor_trade_license = Column(String(50), nullable=False)
    collector_name = Column(String(200))
    collector_mobile = Column(String(50))
    type_of_waste = Column(String(20), nullable=False)
    quantity_kg = Column(Float)
    location = Column(String(500))
    image_path = Column(String(300))
    geo_lat = Column(String(50))
    geo_lon = Column(String(50))

    vendor = relationship("Vendor")
    collector = relationship("Collector")