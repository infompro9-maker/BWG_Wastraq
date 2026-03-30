import os
import pandas as pd
import qrcode
from datetime import datetime
import pytz  # Added for IST timezone handling

UPLOAD_FOLDER = os.path.join(os.path.dirname(__file__), "uploads")
QRCODE_FOLDER = os.path.join(UPLOAD_FOLDER, "qrcodes")
EXCEL_FILE = os.path.join(os.path.dirname(__file__), "submissions.xlsx")

# Ensure folders exist
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(QRCODE_FOLDER, exist_ok=True)

ALLOWED_EXT = {'png', 'jpg', 'jpeg', 'webp', 'gif'}


def allowed_file(filename):
    """Check if uploaded file is allowed (image only)."""
    if not filename or filename is None:
        return False
    return '.' in filename and filename.rsplit('.', 1)[-1].lower() in ALLOWED_EXT


def generate_vendor_qr(vendor_custom_id, entity_name, host_url="http://localhost:5000"):
    """
    Generate QR code that links directly to the collector_form with vendor custom_id.
    """
    url = f"{host_url}/collector_form?vendor_id={vendor_custom_id}"
    img = qrcode.make(url)

    # Sanitize entity_name for filename
    safe_name = ''.join(c if c.isalnum() else '_' for c in entity_name)
    path = os.path.join(QRCODE_FOLDER, f"vendor_{vendor_custom_id}_{safe_name}.png")
    img.save(path)
    return path


def append_to_excel(row: dict):
    """
    Append a submission row to the Excel file with proper type conversion.
    """
    # Convert timestamp to IST and format
    if "timestamp" in row and isinstance(row["timestamp"], datetime):
        ist = pytz.timezone('Asia/Kolkata')
        row["timestamp"] = row["timestamp"].astimezone(ist).strftime("%Y-%m-%d %H:%M:%S")

    # Ensure quantity fields are integers for whole numbers
    integer_fields = ["collector_id", "vendor_id", "quantity_kg"]
    for field in integer_fields:
        if field in row and row[field] is not None and row[field] != '':
            try:
                row[field] = int(float(row[field]))
            except (ValueError, TypeError):
                pass  # Keep original value if conversion fails

    # Keep GPS coordinates as floats for precision
    gps_fields = ["geo_lat", "geo_lon"]
    for field in gps_fields:
        if field in row and row[field] is not None and row[field] != '':
            try:
                row[field] = float(row[field])
            except (ValueError, TypeError):
                pass  # Keep original value if conversion fails

    # Define all columns based on models and app.py usage
    columns = [
        "timestamp", "collector_id", "collector_name", "collector_mobile",
        "vendor_id", "entity_name", "vendor_permanent_phone_number", "vendor_email",
        "vendor_permanent_whatsapp_number", "vendor_gstin", "vendor_trade_license_number",
        "vendor_trade_licence_validity_date", "zone", "ward", "vendor_address",
        "type_of_waste", "quantity_kg", "location", "image_path", "geo_lat", "geo_lon"
    ]

    df_row = pd.DataFrame([row])

    try:
        if not os.path.exists(EXCEL_FILE):
            df_row.to_excel(EXCEL_FILE, index=False, columns=columns)
        else:
            existing = pd.read_excel(EXCEL_FILE)
            combined = pd.concat([existing, df_row], ignore_index=True)
            combined.to_excel(EXCEL_FILE, index=False, columns=columns)
    except Exception as e:
        print(f"Error writing to Excel: {e}")
        raise  # Re-raise the exception for app.py to handle