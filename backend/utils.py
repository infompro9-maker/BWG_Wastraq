import os
import pandas as pd
import qrcode
from datetime import datetime

UPLOAD_FOLDER = os.path.join(os.path.dirname(__file__), "uploads")
QRCODE_FOLDER = os.path.join(UPLOAD_FOLDER, "qrcodes")
EXCEL_FILE = os.path.join(os.path.dirname(__file__), "submissions.xlsx")

# Ensure folders exist
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(QRCODE_FOLDER, exist_ok=True)

ALLOWED_EXT = {'png', 'jpg', 'jpeg', 'webp', 'gif'}


def allowed_file(filename):
    """Check if uploaded file is allowed (image only)."""
    return '.' in filename and filename.rsplit('.', 1)[-1].lower() in ALLOWED_EXT


def generate_vendor_qr(vendor_id, entity_name, host_url="http://localhost:5000"):
    """
    Generate QR code that links directly to the collector_form with vendor_id.
    """
    url = f"{host_url}/collector_form?vendor_id={vendor_id}"
    img = qrcode.make(url)

    # Sanitize entity_name for filename
    safe_name = ''.join(c if c.isalnum() else '_' for c in entity_name)
    path = os.path.join(QRCODE_FOLDER, f"vendor_{vendor_id}_{safe_name}.png")
    img.save(path)
    return path


def append_to_excel(row: dict):
    if "timestamp" in row and isinstance(row["timestamp"], datetime):
        row["timestamp"] = row["timestamp"].strftime("%Y-%m-%d %H:%M:%S")

    columns = [
        "timestamp", "collector_id", "collector_name", "collector_mobile",
        "vendor_id", "entity_name", "vendor_phone", "vendor_email",
        "zone", "ward", "vendor_address",
        "quantity_kg", "location", "image_path", "geo_lat", "geo_lon"
    ]

    df_row = pd.DataFrame([row])

    if not os.path.exists(EXCEL_FILE):
        df_row.to_excel(EXCEL_FILE, index=False, columns=columns)
    else:
        existing = pd.read_excel(EXCEL_FILE)
        combined = pd.concat([existing, df_row], ignore_index=True)
        combined.to_excel(EXCEL_FILE, index=False, columns=columns)