# models.py
from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey, Text
from sqlalchemy.orm import relationship
from datetime import datetime
from database import Base

class Admin(Base):
    __tablename__ = "admins"
    id = Column(Integer, primary_key=True)
    username = Column(String(100), unique=True, nullable=False)
    password = Column(String(255), nullable=False)
    name = Column(String(200), nullable=True)
    email = Column(String(200), unique=True, nullable=True)
    role = Column(String(50), nullable=True, default="admin")

class Vendor(Base):
    __tablename__ = "vendors"
    id = Column(Integer, primary_key=True)
    zone = Column(String(10), nullable=False)
    ward = Column(String(100), nullable=False)
    entity_name = Column(String(200), nullable=False)
    phone_number = Column(String(50), nullable=False)
    email_id = Column(String(200), nullable=False)  # New email field
    address = Column(Text, nullable=False)
    qr_code_path = Column(String(300))

class Collector(Base):
    __tablename__ = "collectors"
    id = Column(Integer, primary_key=True)
    collector_name = Column(String(200), nullable=False)
    mobile_number = Column(String(50), unique=True, nullable=False)
    password = Column(String(255), nullable=False)

class Submission(Base):
    __tablename__ = "submissions"
    id = Column(Integer, primary_key=True)
    timestamp = Column(DateTime, default=datetime.utcnow)
    vendor_id = Column(Integer, ForeignKey('vendors.id'))
    collector_id = Column(Integer, ForeignKey('collectors.id'))
    zone = Column(String(10))
    ward = Column(String(100))
    entity_name = Column(String(200))
    vendor_phone = Column(String(50))
    vendor_email = Column(String(200))
    vendor_address = Column(Text)
    collector_name = Column(String(200))
    collector_mobile = Column(String(50))
    quantity_kg = Column(Float)
    location = Column(String(500))  # New location field
    image_path = Column(String(300))
    geo_lat = Column(String(50))
    geo_lon = Column(String(50))

    vendor = relationship("Vendor")
    collector = relationship("Collector")