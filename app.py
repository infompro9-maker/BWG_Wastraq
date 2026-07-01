#nmf backend file
from flask import Flask, render_template, request, redirect, url_for, session, flash, send_file, jsonify, make_response, send_from_directory
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from sqlalchemy.exc import IntegrityError
import os
import zipfile
import io
import time
import uuid
import shutil
from datetime import datetime, timedelta
import pytz
import math
from dotenv import load_dotenv
from sqlalchemy import func
from PIL import Image, ImageDraw, ImageFont
import textwrap
import io
from functools import wraps
from sqlalchemy.exc import OperationalError, DisconnectionError
import atexit
from sqlalchemy import desc 
# from flask import send_from_directory
load_dotenv()

from database import engine, Base, SessionLocal  # CHANGED: Added SessionLocal
from models import (
    Admin, Vendor, Collector, Submission, VehicleDetails,
    GPSTracking, VehicleDistanceSummary, WeighingMachine,
    CollectorDraftSession, CollectorDraftEntry,
    generate_vendor_custom_id, generate_collector_custom_id, generate_vehicle_custom_id
)
from utils import generate_vendor_qr, append_to_excel, allowed_file
from google_sheets_service import google_sheets_service

from sqlalchemy import or_

app = Flask(__name__)
app.secret_key = os.getenv('SECRET_KEY', os.urandom(24).hex())
app.config['SESSION_TYPE'] = 'filesystem'
app.config['SESSION_PERMANENT'] = False
app.config['SESSION_USE_SIGNER'] = True
app.config['SESSION_COOKIE_SECURE'] = False  # Set to True if using HTTPS
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(hours=2)
app.config['SESSION_REFRESH_EACH_REQUEST'] = True

# Load API key from .env file
# GPS_API_KEY = os.getenv('GPS_API_KEY', os.urandom(24).hex())

app.config['WTF_CSRF_ENABLED'] = False

# Absolute project paths. This prevents server/local path mismatch.
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
app.config['UPLOAD_FOLDER'] = os.path.join(BASE_DIR, 'uploads')
app.config['REVENUE_TAX_FOLDER'] = os.path.join(app.config['UPLOAD_FOLDER'], 'revenue_tax')

os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
os.makedirs(app.config['REVENUE_TAX_FOLDER'], exist_ok=True)

app.config['DRAFT_UPLOAD_FOLDER'] = os.path.join(app.config['UPLOAD_FOLDER'], 'drafts')
os.makedirs(app.config['DRAFT_UPLOAD_FOLDER'], exist_ok=True)

ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg'}
REVENUE_TAX_ALLOWED_EXTENSIONS = {'pdf', 'png', 'jpg', 'jpeg'}

# Function to validate file types
def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS
# ✅ ADD THIS NEW FUNCTION - For revenue tax files
def allowed_revenue_tax_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in REVENUE_TAX_ALLOWED_EXTENSIONS
# ✅ ADD THIS WHOLE FUNCTION - Database error handler decorator
def handle_db_errors(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        try:
            return f(*args, **kwargs)
        except (OperationalError, DisconnectionError) as e:
            print(f"⚠️ Database error: {e}")
            flash("Database connection error. Please try again.", "error")
            if "admin_id" in session:
                return redirect(url_for("admin_dashboard"))
            elif "collector_id" in session:
                return redirect(url_for("collector_form"))
            return redirect(url_for("home"))
        except Exception as e:
            print(f"⚠️ Unexpected error: {e}")
            flash("An unexpected error occurred. Please try again.", "error")
            return redirect(url_for("home"))
    return decorated_function
@app.route("/upload_photos", methods=["POST"])
def upload_photos():
    image_paths = []

    if 'photos' in request.files:
        files = request.files.getlist('photos')
        
        for file in files:
            if file and allowed_file(file.filename):
                filename = secure_filename(file.filename)
                # Ensure unique filenames by appending timestamp
                filename = f"{int(time.time())}_{filename}"
                filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
                
                img = Image.open(file)
                img = img.convert("RGB")
                img.thumbnail((800, 800))  # Resize to max dimensions
                img.save(filepath, format="JPEG", optimize=True, quality=75)
                
                image_paths.append(f"uploads/{filename}")

    image_paths_string = ", ".join(image_paths)
    
    # Optionally, save image_paths_string to the database or Google Sheets
    submission_data = {"image_paths": image_paths_string, "timestamp": datetime.now()}
    google_sheets_service.append_submission_data(submission_data)
    return jsonify({"message": "Images uploaded and compressed successfully", "image_paths": image_paths_string})

@app.route('/uploads/<path:filename>')
def uploaded_file(filename):
    """Serve uploaded photos/documents from the absolute uploads folder."""
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)


@app.route('/debug/check-file/<path:filename>')
def debug_check_file(filename):
    """Debug route to check if a file exists in the real uploads folder."""
    if "admin_id" not in session:
        return jsonify({"error": "Unauthorized"}), 401

    clean_filename = os.path.basename(filename.replace('\\', '/').replace('uploads/', ''))
    file_path = os.path.join(app.config['UPLOAD_FOLDER'], clean_filename)

    return jsonify({
        'filename': clean_filename,
        'exists': os.path.exists(file_path),
        'full_path': file_path,
        'uploads_folder': app.config['UPLOAD_FOLDER'],
        'cwd': os.getcwd()
    })

@app.route('/admin/fix_image_paths')
def fix_image_paths():
    """One-time function to fix all existing image paths in the database"""
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))
    
    with SessionLocal() as db:  # CHANGED
        submissions = db.query(Submission).all()
        fixed_count = 0
        
        for sub in submissions:
            if sub.image_path:
                old_path = sub.image_path
                # Remove any 'uploads/' or 'uploads\' prefix
                new_path = old_path.replace('uploads/', '').replace('uploads\\', '')
                # Also remove any leading/trailing slashes
                new_path = new_path.strip('/\\')
                
                if new_path != old_path:
                    sub.image_path = new_path
                    fixed_count += 1
                    print(f"Fixed: {old_path} -> {new_path}")
        
        db.commit()
        
    return f"Fixed {fixed_count} image paths. <a href='/admin/reports'>Go back to reports</a>"

@app.route("/admin/delete_photo/<int:submission_id>/<path:filename>", methods=["DELETE"])
def delete_photo(submission_id, filename):
    """Delete a specific photo from disk and remove it from DB image path fields."""
    if "admin_id" not in session:
        return jsonify({"success": False, "error": "Unauthorized"}), 401

    try:
        clean_filename = os.path.basename(filename.replace('\\', '/').replace('uploads/', ''))

        with SessionLocal() as db:
            submission = db.query(Submission).get(submission_id)

            if not submission:
                return jsonify({"success": False, "error": "Submission not found"}), 404

            image_path = os.path.join(app.config['UPLOAD_FOLDER'], clean_filename)

            if os.path.exists(image_path):
                os.remove(image_path)
                print(f"✅ Deleted image file: {image_path}")
            else:
                print(f"⚠️ Image file not found: {image_path}")

            # Remove from multiple_image_paths
            if submission.multiple_image_paths:
                images = [
                    img.strip()
                    for img in submission.multiple_image_paths.split(',')
                    if img.strip()
                ]

                images = [
                    img for img in images
                    if os.path.basename(img.replace('\\', '/')) != clean_filename
                ]

                submission.multiple_image_paths = ', '.join(images) if images else None

            # If main image_path was this file, move to next image or clear it
            if submission.image_path:
                current_image = os.path.basename(submission.image_path.replace('\\', '/'))

                if current_image == clean_filename:
                    if submission.multiple_image_paths:
                        submission.image_path = submission.multiple_image_paths.split(',')[0].strip()
                    else:
                        submission.image_path = None

            db.commit()

            return jsonify({
                "success": True,
                "message": "Photo deleted successfully"
            })

    except Exception as e:
        print(f"❌ Error deleting photo: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({"success": False, "error": str(e)}), 500

@app.route('/admin/fix_all_image_paths')
def fix_all_image_paths():
    """ONE-TIME FIX: Remove 'uploads/' from all image paths in database"""
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))
    
    from sqlalchemy import update
    fixed_count = 0
    
    with SessionLocal() as db:  # CHANGED
        # Get all submissions with image_path
        submissions = db.query(Submission).filter(Submission.image_path.isnot(None)).all()
        
        for sub in submissions:
            old_path = sub.image_path
            if old_path:
                # Remove 'uploads/' or 'uploads\' from the beginning
                new_path = old_path.replace('uploads/', '').replace('uploads\\', '')
                # Also remove any leading/trailing slashes
                new_path = new_path.strip('/\\')
                
                if new_path != old_path:
                    sub.image_path = new_path
                    fixed_count += 1
                    print(f"Fixed: {old_path} -> {new_path}")
        
        db.commit()
    
    return f"Fixed {fixed_count} image paths. <a href='/admin/reports'>Go back to reports</a>"

@app.route("/admin/download_filtered_report", methods=["GET"])
def download_filtered_report():
    """Download filtered submissions as Excel report"""
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))
    
    import pandas as pd
    from io import BytesIO
    from openpyxl import Workbook
    from openpyxl.styles import Font, Alignment, PatternFill
    import traceback
    
    try:
        # Get filter parameters
        duration = request.args.get('duration', 'all')
        date = request.args.get('date', '')
        start_date = request.args.get('start_date', '')
        end_date = request.args.get('end_date', '')
        vendor_id = request.args.get('vendor_id', 'all')
        collector_id = request.args.get('collector_id', 'all')
        zone = request.args.get('zone', 'all')
        ward = request.args.get('ward', 'all')
        waste_type = request.args.get('waste_type', 'all')
        registered_entity = request.args.get('registered_entity', 'all')
        business_name = request.args.get('business_name', 'all')
        validation_status = request.args.get('validation_status', 'all')
        
        print(f"📊 Downloading report with filters: duration={duration}, date={date}, vendor={vendor_id}")
        
        with SessionLocal() as db:
            # Build query
            query = db.query(Submission)
            
            # Apply time filters
            if date:
                try:
                    d = datetime.strptime(date, '%Y-%m-%d').date()
                    start = datetime.combine(d, datetime.min.time())
                    end = datetime.combine(d, datetime.max.time())
                    query = query.filter(Submission.timestamp >= start, Submission.timestamp <= end)
                    print(f"✅ Applied date filter: {date}")
                except Exception as e:
                    print(f"⚠️ Date filter error: {e}")
                    
            elif start_date and end_date:
                try:
                    start = datetime.strptime(start_date, '%Y-%m-%d')
                    end = datetime.strptime(end_date, '%Y-%m-%d') + timedelta(days=1) - timedelta(seconds=1)
                    query = query.filter(Submission.timestamp >= start, Submission.timestamp <= end)
                    print(f"✅ Applied date range: {start_date} to {end_date}")
                except Exception as e:
                    print(f"⚠️ Date range error: {e}")
                    
            elif duration == 'today':
                today = datetime.now().date()
                start = datetime.combine(today, datetime.min.time())
                end = datetime.combine(today, datetime.max.time())
                query = query.filter(Submission.timestamp >= start, Submission.timestamp <= end)
                print(f"✅ Applied today filter")
                
            elif duration == 'week':
                week_ago = datetime.now() - timedelta(days=7)
                query = query.filter(Submission.timestamp >= week_ago)
                print(f"✅ Applied week filter")
                
            elif duration == 'month':
                month_ago = datetime.now() - timedelta(days=30)
                query = query.filter(Submission.timestamp >= month_ago)
                print(f"✅ Applied month filter")
                
            elif duration == 'year':
                year_ago = datetime.now() - timedelta(days=365)
                query = query.filter(Submission.timestamp >= year_ago)
                print(f"✅ Applied year filter")
            
            # Apply other filters
            if vendor_id != 'all':
                try:
                    query = query.filter(Submission.vendor_id == int(vendor_id))
                    print(f"✅ Applied vendor filter: {vendor_id}")
                except:
                    pass
                    
            if collector_id != 'all':
                try:
                    query = query.filter(Submission.collector_id == int(collector_id))
                    print(f"✅ Applied collector filter: {collector_id}")
                except:
                    pass
                    
            if zone != 'all':
                query = query.filter(Submission.zone == zone)
                print(f"✅ Applied zone filter: {zone}")
                
            if ward != 'all' and ward:
                query = query.filter(Submission.ward == ward)
                print(f"✅ Applied ward filter: {ward}")
                
            if waste_type != 'all':
                if waste_type == 'Both':
                    query = query.filter(Submission.type_of_waste.in_(['Dry Waste', 'Wet Waste']))
                else:
                    query = query.filter(Submission.type_of_waste == waste_type)
                print(f"✅ Applied waste type filter: {waste_type}")
                
            if registered_entity != 'all' and registered_entity:
                query = query.filter(Submission.registered_entity_name.ilike(f"%{registered_entity}%"))
                print(f"✅ Applied registered entity filter: {registered_entity}")
                
            if business_name != 'all' and business_name:
                query = query.filter(Submission.vendor_business_name.ilike(f"%{business_name}%"))
                print(f"✅ Applied business name filter: {business_name}")

            # Apply validation status filter
            if validation_status != 'all':
                query = query.filter(Submission.validation_status == validation_status)
                print(f"✅ Applied validation status filter: {validation_status}")
            
            submissions = query.order_by(Submission.timestamp.desc()).all()
            print(f"📊 Found {len(submissions)} submissions")
            
            # Prepare data for Excel
            data = []
            for sub in submissions:
                # Get vendor and collector details
                vendor = db.query(Vendor).get(sub.vendor_id) if sub.vendor_id else None
                collector = db.query(Collector).get(sub.collector_id) if sub.collector_id else None
                
                data.append({
                    "Submission ID": sub.id,
                    "Timestamp": sub.timestamp.strftime('%Y-%m-%d %H:%M:%S') if sub.timestamp else '',
                    "Collector Name": sub.collector_name or '',
                    "Collector Custom ID": getattr(collector, 'custom_id', '') if collector else '',
                    "Collector Mobile": sub.collector_mobile or '',
                    "Vendor Name": sub.registered_entity_name or '',
                    "Vendor Business Name": sub.vendor_business_name or '',
                    "Vendor Custom ID": getattr(vendor, 'custom_id', '') if vendor else '',
                    "Vendor Phone": sub.vendor_phone or '',
                    "Vendor WhatsApp": getattr(vendor, 'permanent_whatsapp_number', '') if vendor else '',
                    "Vendor Email": sub.vendor_email or '',
                    "Zone": sub.zone or '',
                    "Ward": sub.ward or '',
                    "Vendor Address": sub.vendor_address or '',
                    "Pin Code": getattr(vendor, 'pin_code_number', '') if vendor else '',
                    "Waste Type": sub.type_of_waste or '',
                    "Dry Waste Total (KG)": float(sub.dry_waste_total or 0),
                    "Wet Waste Total (KG)": float(sub.wet_waste_total or 0),
                    "Manual Total (KG)": float(sub.dry_waste_total or 0) + float(sub.wet_waste_total or 0),
                    # ============================================
                    # AUTO TOTALS (NEW - Bluetooth fetched)
                    # ============================================
                    "Auto Dry Waste Total (KG)": float(sub.auto_dry_waste_total or 0),
                    "Auto Wet Waste Total (KG)": float(sub.auto_wet_waste_total or 0),
                    "Auto Total (KG)": float(sub.auto_total or 0),
                    "Total Waste (Manual + Auto) (KG)": get_effective_waste_weights(sub)["total"],

                    # ============================================
                    # VALIDATION (NEW)
                    # ============================================
                    "Weight Difference (KG)": float(sub.weight_difference or 0),
                    "Accuracy Status": sub.validation_status or 'Pending',

                    "Total Entries": sub.entries_count or 0,
                    "Dry Entries": sub.dry_entries_count or 0,
                    "Wet Entries": sub.wet_entries_count or 0,
                     
                     
                    "Collection Location": sub.location or '',
                    "Latitude": sub.geo_lat or '',
                    "Longitude": sub.geo_lon or '',
                    "Image Path": (sub.multiple_image_paths or sub.image_path or '')[:200],  # Limit length
                    "Revenue Tax Document": getattr(vendor, 'revenue_tax_document_name', '') if vendor else '',
                    "GSTIN": getattr(vendor, 'gstin', '') if vendor else '',
                    "Trade License": getattr(vendor, 'trade_license_number', '') if vendor else '',
                    "Trade License Validity": getattr(vendor, 'trade_licence_validity_date', '') if vendor else '',
                    
                })
            
            if not data:
                flash("No data found matching the selected filters", "warning")
                return redirect(url_for("admin_dashboard"))
            
            # Create DataFrame
            df = pd.DataFrame(data)
            print(f"✅ Created DataFrame with {len(df)} rows and {len(df.columns)} columns")
            
            # Create Excel file in memory
            output = BytesIO()
            
            # Use pandas to write to Excel
            with pd.ExcelWriter(output, engine='openpyxl') as writer:
                df.to_excel(writer, sheet_name='Waste Collection Report', index=False)
                
                # Get the workbook and worksheet
                workbook = writer.book
                worksheet = writer.sheets['Waste Collection Report']
                
                # Format headers
                header_font = Font(bold=True, color="FFFFFF")
                header_fill = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")
                
                for cell in worksheet[1]:
                    cell.font = header_font
                    cell.fill = header_fill
                    cell.alignment = Alignment(horizontal="center")
                
                # Auto-adjust column widths
                for column in worksheet.columns:
                    max_length = 0
                    column_letter = column[0].column_letter
                    for cell in column:
                        try:
                            if cell.value:
                                max_length = max(max_length, len(str(cell.value)))
                        except:
                            pass
                    adjusted_width = min(max_length + 2, 50)
                    worksheet.column_dimensions[column_letter].width = adjusted_width
                accuracy_col_idx = None
                for idx, col in enumerate(df.columns, 1):
                    if col == "Accuracy Status":
                        accuracy_col_idx = idx
                        break
                
                if accuracy_col_idx:
                    for row in range(2, len(df) + 2):
                        cell = worksheet.cell(row=row, column=accuracy_col_idx)
                        if cell.value == "Accurate":
                            cell.fill = PatternFill(start_color="D1FAE5", end_color="D1FAE5", fill_type="solid")
                            cell.font = Font(color="065F46", bold=True)
                        elif cell.value == "Problem":
                            cell.fill = PatternFill(start_color="FEE2E2", end_color="FEE2E2", fill_type="solid")
                            cell.font = Font(color="991B1B", bold=True)
            output.seek(0)
            
            # Generate filename with filters
            filter_parts = []
            if date:
                filter_parts.append(date)
            elif start_date and end_date:
                filter_parts.append(f"{start_date}_to_{end_date}")
            elif duration != 'all':
                filter_parts.append(duration)
            if vendor_id != 'all':
                filter_parts.append(f"Vendor{vendor_id}")
            if collector_id != 'all':
                filter_parts.append(f"Collector{collector_id}")
            
            filter_str = '_'.join(filter_parts) if filter_parts else 'All'
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            download_name = f"Waste_Collection_Report_{filter_str}_{timestamp}.xlsx"
            
            print(f"✅ Sending file: {download_name} with {len(data)} records")
            
            return send_file(
                output,
                mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                as_attachment=True,
                download_name=download_name
            )
            
    except Exception as e:
        print(f"❌ Error generating report: {str(e)}")
        import traceback
        traceback.print_exc()
        flash(f"Error generating report: {str(e)}", "error")
        return redirect(url_for("admin_dashboard"))
    

@app.route('/download_photo_with_details/<int:submission_id>')
def download_photo_with_details(submission_id):
    """Download photo with all details overlaid on the image"""
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))
    
    # Get the specific filename from query parameter
    filename = request.args.get('filename')
    print(f"📸 Download request for submission {submission_id}, filename: {filename}")
    
    with SessionLocal() as db:
        submission = db.query(Submission).get(submission_id)
        if not submission:
            flash("Submission not found", "error")
            return redirect(url_for("admin_reports"))
        
        # If filename not provided, try to get from submission
        if not filename:
            if submission.multiple_image_paths:
                # Get first image as fallback
                filename = submission.multiple_image_paths.split(',')[0].strip()
                print(f"⚠️ No filename provided, using first image: {filename}")
            else:
                filename = submission.image_path
                print(f"⚠️ No filename provided, using submission.image_path: {filename}")
        
        if not filename:
            flash("No filename found", "error")
            return redirect(url_for("admin_reports"))
        
        print(f"📸 Downloading specific photo: {filename}")
        
        # Get vendor and collector details
        vendor = db.query(Vendor).get(submission.vendor_id) if submission.vendor_id else None
        collector = db.query(Collector).get(submission.collector_id) if submission.collector_id else None
        
        # Get names
        collector_name = submission.collector_name or 'Collector'
        vendor_name = submission.registered_entity_name or 'Vendor'
        collector_id_display = collector.custom_id if collector and collector.custom_id else f"C{submission.collector_id}"
        vendor_id_display = vendor.custom_id if vendor and vendor.custom_id else f"V{submission.vendor_id}"
        
        # Full path to the image
        image_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        print(f"📸 Full path: {image_path}")
        
        if not os.path.exists(image_path):
            print(f"❌ Image not found: {image_path}")
            flash("Image file not found", "error")
            return redirect(url_for("admin_reports"))
        
        try:
            # Open the image
            img = Image.open(image_path)
            
            # Convert to RGB if necessary
            if img.mode != 'RGB':
                img = img.convert('RGB')
            
            draw = ImageDraw.Draw(img)
            width, height = img.size
            
            # Calculate font sizes
            base_font_size = max(20, int(width / 40))
            large_font_size = base_font_size + 8
            medium_font_size = base_font_size + 4
            small_font_size = base_font_size
            
            # Try to use fonts
            try:
                font_large = ImageFont.truetype("arial.ttf", large_font_size)
                font_medium = ImageFont.truetype("arial.ttf", medium_font_size)
                font_small = ImageFont.truetype("arial.ttf", small_font_size)
            except:
                font_large = ImageFont.load_default()
                font_medium = ImageFont.load_default()
                font_small = ImageFont.load_default()
            
            # Create overlay
            overlay_height = int(height * 0.32)
            overlay = Image.new('RGBA', (width, overlay_height), (0, 0, 0, 210))
            img.paste(overlay, (0, 0), overlay)
            
            y_position = 12
            padding = 15
            
            # Submission ID and Date
            submission_timestamp = submission.timestamp.strftime('%Y-%m-%d %H:%M') if submission.timestamp else 'N/A'
            submission_text = f"#{submission.id} | {submission_timestamp}"
            draw.text((padding, y_position), submission_text, fill='white', font=font_medium)
            y_position += medium_font_size + 8
            
            # Collector info (with name and ID)
            collector_text = f"Collector: {collector_name} ({collector_id_display}) | Mob: {submission.collector_mobile or 'N/A'}"
            draw.text((padding, y_position), collector_text, fill='white', font=font_medium)
            y_position += medium_font_size + 8
            
            # Vendor info (with name and ID)
            vendor_text = f"Vendor: {vendor_name} ({vendor_id_display}) | Ph: {submission.vendor_phone or 'N/A'}"
            draw.text((padding, y_position), vendor_text, fill='white', font=font_medium)
            y_position += medium_font_size + 12
            
            # ============================================
            # EXTRACT INDIVIDUAL PHOTO DATA FROM FILENAME
            # ============================================
            waste_type_display = "Collection"
            waste_color = '#4ade80'
            individual_weight = 0

            # Extract from filename
            import re
            
            # Extract weight - look for pattern like "30kg" or "12kg"
            weight_match = re.search(r'(\d+(?:\.\d+)?)kg', filename, re.IGNORECASE)
            if weight_match:
                individual_weight = float(weight_match.group(1))
                print(f"✅ Found weight: {individual_weight} KG for photo: {filename}")
            
            # Extract waste type - check if filename contains drywaste or wetwaste
            if 'drywaste' in filename.lower():
                waste_type_display = "Dry Waste"
                waste_color = '#4ade80'
                print(f"✅ Found type: Dry Waste for photo: {filename}")
            elif 'wetwaste' in filename.lower():
                waste_type_display = "Wet Waste"
                waste_color = '#60a5fa'
                print(f"✅ Found type: Wet Waste for photo: {filename}")

            # Draw with individual data from THIS photo
            if individual_weight > 0:
                waste_text = f"{waste_type_display} | {individual_weight:.1f} KG"
            else:
                # Fallback (should never happen with new photos)
                waste_text = f"{waste_type_display} | {submission.quantity_kg or 0} KG"
                print(f"⚠️ Using fallback weight: {submission.quantity_kg} KG")

            draw.text((padding, y_position), waste_text, fill=waste_color, font=font_large)
            y_position += large_font_size + 8
            
            # Address
            if submission.location:
                chars_per_line = int(width / (small_font_size * 0.65))
                wrapped_address = textwrap.fill(submission.location, width=chars_per_line)
                draw.text((padding, y_position), wrapped_address, fill='white', font=font_small)
                y_position += (len(wrapped_address.split('\n')) * small_font_size) + 5
            
            # Coordinates
            if submission.geo_lat and submission.geo_lon:
                coord_text = f"📍 Lat: {submission.geo_lat}° | Lon: {submission.geo_lon}°"
                draw.text((padding, y_position), coord_text, fill='#cccccc', font=font_small)
            
            # Save to bytes
            img_io = io.BytesIO()
            img.save(img_io, 'JPEG', quality=95)
            img_io.seek(0)
            
            # ============================================
            # CREATE FILENAME WITH COLLECTOR NAME & VENDOR NAME
            # Format: Sub{id}_{collector_name}_{collector_id}_{vendor_name}_{vendor_id}_{waste_type}_{weight}kg_{date}_{time}.jpg
            # ============================================
            # Clean names for filename
            collector_name_clean = collector_name.replace(' ', '_')
            vendor_name_clean = vendor_name.replace(' ', '_')
            
            # Waste type short code
            if 'dry' in waste_type_display.lower():
                waste_short = "Dry"
            elif 'wet' in waste_type_display.lower():
                waste_short = "Wet"
            else:
                waste_short = "Col"
            
            # Weight value
            if individual_weight > 0:
                weight_val = f"{individual_weight:.1f}".replace('.', '_')
            else:
                weight_val = str(int(submission.quantity_kg or 0))
            
            # Get date and time from submission timestamp (not current time)
            if submission.timestamp:
                dt = submission.timestamp
                day = dt.strftime('%d')
                month = dt.strftime('%b')
                year = dt.strftime('%Y')
                date_str = f"{day}-{month}-{year}"
                time_str = dt.strftime('%H-%M-%S')
            else:
                date_str = "NoDate"
                time_str = "NoTime"
            
            # Create the new filename with collector name and vendor name
            download_filename = f"Sub{submission.id}_{collector_name_clean}_{collector_id_display}_{vendor_name_clean}_{vendor_id_display}_{waste_short}_{weight_val}kg_{date_str}_{time_str}.jpg"
            
            # Replace spaces and special characters
            download_filename = download_filename.replace(' ', '_').replace('(', '').replace(')', '').replace('/', '_').replace(':', '').replace('__', '_')
            
            print(f"📸 Download filename: {download_filename}")

            return send_file(
                img_io,
                mimetype='image/jpeg',
                as_attachment=True,
                download_name=download_filename
            )
            
        except Exception as e:
            print(f"❌ Error processing image: {e}")
            import traceback
            traceback.print_exc()
            flash(f"Error processing image: {str(e)}", "error")
            return redirect(url_for("admin_reports"))

# Google Sheets Configuration
GOOGLE_SHEETS_SPREADSHEET_ID = "1Pj5DsCT0S9XyvUMJX4cl4qKxDqmmqHBHmF7mGdgZ_4k"
google_sheets_service.set_spreadsheet_id(GOOGLE_SHEETS_SPREADSHEET_ID)

# IST timezone for consistent timestamp handling
IST = pytz.timezone('Asia/Kolkata')
@app.route('/oauth2callback')
def oauth2callback():
    """Handle OAuth callback from Google"""
    return "OAuth authentication complete! You can close this window and return to the terminal."
# Initialize database
def init_db():
    with SessionLocal() as db:  # CHANGED
        if not db.query(Admin).filter(Admin.username == "admin").first():
            admin = Admin(username="admin", password=generate_password_hash("admin123"))
            db.add(admin)
            db.commit()
            print("Default admin created")
    print("Using existing MySQL database tables")

init_db()
# # API Key Validation Function
# def _validate_api_key(req):
#     auth = req.headers.get("Authorization", "")
#     if auth.startswith("Bearer "):
#         key = auth.split(" ", 1)[1].strip()
#         return key == GPS_API_KEY
#     key = req.headers.get("X-API-Key") or req.args.get("api_key")
#     return key == GPS_API_KEY


@app.route('/debug-drive-upload')
def debug_drive_upload():
    """Test drive upload with a sample image"""
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))
    
    import os
    from google_sheets_service import google_sheets_service
    
    # Get the most recent submission
    with SessionLocal() as db:  # CHANGED
        latest = db.query(Submission).order_by(Submission.timestamp.desc()).first()
        if not latest or not latest.image_path:
            return "No recent submission with image found"
        
        image_filename = latest.image_path
        print(f"Testing with image: {image_filename}")
        
        # Clean filename
        clean_filename = os.path.basename(image_filename.replace('\\', '/'))
        
        # Check all possible paths
        current_dir = os.path.dirname(__file__)
        paths_to_check = [
            os.path.join(current_dir, 'uploads', clean_filename),
            os.path.join(os.path.dirname(current_dir), 'uploads', clean_filename),
            os.path.join(os.getcwd(), 'uploads', clean_filename),
            os.path.join(current_dir, 'uploads', image_filename),
        ]
        
        results = []
        for path in paths_to_check:
            exists = os.path.exists(path)
            results.append({
                'path': path,
                'exists': exists,
                'size': os.path.getsize(path) if exists else None
            })
            if exists:
                # Try to upload to drive
                drive_url = google_sheets_service.upload_to_drive(path)
                results[-1]['drive_url'] = drive_url
        
        return jsonify({
            'image_filename': image_filename,
            'clean_filename': clean_filename,
            'current_dir': current_dir,
            'cwd': os.getcwd(),
            'path_checks': results
        })

# Haversine formula for distance calculation
def haversine(lat1, lon1, lat2, lon2):
    if None in (lat1, lon1, lat2, lon2):
        return 0
    R = 6371  # Earth's radius in km
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat / 2)**2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2)**2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return R * c

# Calculate and update distance summary for a vehicle
def calculate_and_update_distance(vehicle_number):
    with SessionLocal() as db:  # CHANGED
        gps_points = db.query(GPSTracking).filter(GPSTracking.vehicle_number == vehicle_number).order_by(GPSTracking.timestamp).all()
        if len(gps_points) < 2:
            return
        periods = ['daily', 'weekly', 'monthly']
        today = datetime.now(IST).date()
        for period in periods:
            if period == 'daily':
                start = today - timedelta(days=1)
            elif period == 'weekly':
                start = today - timedelta(weeks=1)
            elif period == 'monthly':
                start = today - timedelta(days=30)
            filtered_points = [p for p in gps_points if p.timestamp.date() >= start]
            total_km = 0
            for i in range(1, len(filtered_points)):
                prev = filtered_points[i-1]
                curr = filtered_points[i]
                total_km += haversine(prev.latitude, prev.longitude, curr.latitude, curr.longitude)
            summary = db.query(VehicleDistanceSummary).filter(
                VehicleDistanceSummary.vehicle_number == vehicle_number,
                VehicleDistanceSummary.period == period
            ).first()
            if summary:
                summary.total_distance_km = total_km
                summary.start_date = start
                summary.end_date = today
            else:
                summary = VehicleDistanceSummary(
                    vehicle_number=vehicle_number,
                    period=period,
                    start_date=start,
                    end_date=today,
                    total_distance_km=total_km
                )
                db.add(summary)
            db.commit()

# Routes
@app.route("/")
def home():
    return render_template("home.html")

@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        login_input = request.form["username"]
        password = request.form["password"]
        
        print(f"🔍 Login attempt - Username: {login_input}")
        
        try:
            with SessionLocal() as db:  # CHANGED
                print("🔍 Database session created")
                
                # Check if admin table has data
                admin_count = db.query(Admin).count()
                print(f"🔍 Total admins in database: {admin_count}")
                
                # Try to find admin
                admin = db.query(Admin).filter(
                    (Admin.username == login_input) | (Admin.email == login_input)
                ).first()
                
                if admin:
                    print(f"🔍 Admin found: {admin.username}, ID: {admin.id}")
                    print(f"🔍 Stored password hash: {admin.password}")
                    
                    # Test password
                    if check_password_hash(admin.password, password):
                        print("🔍 Password check PASSED")
                        session["admin_id"] = admin.id
                        session.permanent = True
                        print(f"🔍 Session set: {session.get('admin_id')}")
                        return redirect(url_for("admin_dashboard"))
                    else:
                        print("🔍 Password check FAILED")
                        flash("Invalid login details", "error")
                else:
                    print(f"🔍 No admin found with username/email: {login_input}")
                    flash("Invalid login details", "error")
                    
        except Exception as e:
            print(f"🔍 EXCEPTION: {e}")
            import traceback
            traceback.print_exc()
            flash("Database error during login", "error")
    
    return render_template("admin_login.html")

@app.route("/admin/logout")
def admin_logout():
    session.pop("admin_id", None)
    return redirect(url_for("home"))

@app.route("/admin/dashboard")
def admin_dashboard():
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))
    with SessionLocal() as db:
        vendors = db.query(Vendor).all()
        collectors = db.query(Collector).all()
        admins = db.query(Admin).all()
        
        # Get ward options from vendors table
        ward_options = [w[0] for w in db.query(Vendor.wardnumber).distinct().filter(Vendor.wardnumber.isnot(None)).all() if w[0]]
        
        # Get registered entity options from vendors table
        registered_entity_options = [r[0] for r in db.query(Vendor.registered_entity_name).distinct().filter(Vendor.registered_entity_name.isnot(None)).all() if r[0]]
        
        # Get business name options from vendors table
        business_name_options = [b[0] for b in db.query(Vendor.business_name).distinct().filter(Vendor.business_name.isnot(None)).all() if b[0]]
        
    show_admin_section = request.args.get('section') == 'admins'
    response = make_response(render_template("admin_dashboard.html", 
        vendors=vendors, 
        collectors=collectors, 
        admins=admins, 
        show_admin_section=show_admin_section,
        ward_options=ward_options,
        registered_entity_options=registered_entity_options,
        business_name_options=business_name_options
    ))
    response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
    response.headers['Pragma'] = 'no-cache'
    response.headers['Expires'] = '0'
    return response
@app.route("/admin/add_admin", methods=["POST"])
def add_admin():
    if "admin_id" not in session:
        if request.is_json or request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return jsonify({"success": False, "message": "Unauthorized"})
        return redirect(url_for("admin_login"))
    name = request.form.get("name")
    email = request.form.get("email")
    password = request.form.get("password")
    role = request.form.get("role")
    with SessionLocal() as db:  # CHANGED
        try:
            new_admin = Admin(
                username=name,
                password=generate_password_hash(password),
                name=name,
                email=email,
                role=role
            )
            db.add(new_admin)
            db.commit()
            flash("Administrator added successfully", "success")
            # If request expects JSON (AJAX), return JSON; otherwise redirect so browser shows flash normally
            if request.is_json or request.headers.get('X-Requested-With') == 'XMLHttpRequest' or \
               request.accept_mimetypes['application/json'] >= request.accept_mimetypes['text/html']:
                return jsonify({"success": True, "message": "Administrator added successfully"})
            return redirect(url_for("admin_dashboard"))
        except IntegrityError:
            db.rollback()
            msg = "Email already exists"
            if request.is_json or request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return jsonify({"success": False, "message": msg})
            flash(msg, "error")
            return redirect(url_for("admin_dashboard"))
        except Exception as e:
            db.rollback()
            msg = str(e)
            if request.is_json or request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return jsonify({"success": False, "message": msg})
            flash(f"Error adding administrator: {msg}", "error")
            return redirect(url_for("admin_dashboard"))

@app.route("/admin/reset_password/<int:admin_id>", methods=["POST"])
def reset_password(admin_id):
    if "admin_id" not in session:
        return jsonify({"success": False, "message": "Unauthorized"})
    new_password = request.form.get("new_password")
    with SessionLocal() as db:  # CHANGED
        admin = db.query(Admin).get(admin_id)
        if admin:
            admin.password = generate_password_hash(new_password)
            db.commit()
            flash("Password reset successfully", "success")
            return jsonify({"success": True})
        return jsonify({"success": False, "message": "Admin not found"})

@app.route("/admin/delete_admin/<int:admin_id>")
def delete_admin(admin_id):
    if "admin_id" not in session:
        return redirect(url_for("admin_dashboard"))
    with SessionLocal() as db:  # CHANGED
        admin = db.query(Admin).get(admin_id)
        if admin and admin.id != session["admin_id"]:  # Prevent self-delete
            db.delete(admin)
            db.commit()
            flash("Administrator deleted successfully", "success")
        else:
            flash("Cannot delete this administrator", "error")
    return redirect(url_for("admin_dashboard"))

@app.route("/admin/manage_vendors")
def manage_vendors():
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))
    with SessionLocal() as db:  # CHANGED
        vendors = db.query(Vendor).all()
    timestamp = time.time()
    return render_template("manage_vendors.html", vendors=vendors, timestamp=timestamp)

@app.route("/admin/add_vendor", methods=["GET", "POST"])
def add_vendor():
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))
    
    if request.method == "POST":
        # Get form data with .strip() to remove spaces
        zonenumber = request.form["zonenumber"].strip()
        wardnumber = request.form["wardnumber"].strip()
        registered_entity_name = request.form["registered_entity_name"].strip()
        business_name = request.form.get("business_name", "").strip()
        permanent_phone_number = request.form["permanent_phone_number"].strip()
        permanent_whatsapp_number = request.form.get("permanent_whatsapp_number", "").strip()
        email_id = request.form["email_id"].strip().lower() if request.form.get("email_id") else None
        
        # Check for empty email
        # Email is optional - only validate if provided
        if email_id:
            # Only check for duplicates if email is provided
            with SessionLocal() as check_db:
                from sqlalchemy import func
                existing = check_db.query(Vendor).filter(
                    func.lower(Vendor.email_id) == email_id
                ).first()
                
                if existing:
                    flash(f"Email '{email_id}' is already registered. Please use a different email.", "error")
                    return redirect(url_for("add_vendor"))
        else:
            # If email is empty, set to None
            email_id = None

        # email_exists = False
        # with SessionLocal() as check_db:
        #     # Case-insensitive check (always use lowercase for comparison)
        #     from sqlalchemy import func
        #     existing = check_db.query(Vendor).filter(
        #         func.lower(Vendor.email_id) == email_id  # email_id is already lowercase
        #     ).first()
            
        #     if existing:
        #         email_exists = True
        #         print(f"❌ Email already exists: {existing.email_id}")

        # if email_exists:
        #     flash(f"Email '{email_id}' is already registered. Please use a different email.", "error")
        #     return redirect(url_for("add_vendor"))    
        
        # Handle GSTIN with NULL option
        gstin_null = request.form.get("gstin_null_option") == "NULL"
        gstin = None if gstin_null else request.form.get("gstin", "").strip()
        if gstin == "":
            gstin = None
            
        # Handle Trade License with NULL option
        license_null = request.form.get("license_null_option") == "NULL"
        trade_license_number = None if license_null else request.form.get("trade_license_number", "").strip()
        if trade_license_number == "":
            trade_license_number = None
        
        # Handle Trade License Validity Date with NULL option
        date_null = request.form.get("date_null_option") == "NULL"
        trade_licence_validity_date = request.form.get("trade_licence_validity_date")
        if trade_licence_validity_date and not date_null:
            try:
                trade_licence_validity_date = datetime.strptime(trade_licence_validity_date, '%Y-%m-%d').date()
            except ValueError:
                flash("Invalid trade license validity date format", "error")
                return redirect(url_for("add_vendor"))
        else:
            trade_licence_validity_date = None
        
        ENTITY_address = request.form["ENTITY_address"].strip()
        pin_code_number = request.form.get("pin_code_number", "").strip()
        
        # Handle Revenue Tax Document
        revenue_tax_option = request.form.get("revenue_tax_option", "NULL")
        revenue_tax_document_path = None
        revenue_tax_document_name = None
        
        if revenue_tax_option == "UPLOAD" and 'revenue_tax_document' in request.files:
            file = request.files['revenue_tax_document']
            if file and file.filename and allowed_revenue_tax_file(file.filename):
                import uuid
                file_ext = file.filename.rsplit('.', 1)[1].lower()
                unique_filename = f"{uuid.uuid4()}.{file_ext}"
                file_path = os.path.join(app.config['REVENUE_TAX_FOLDER'], unique_filename)
                file.save(file_path)
                revenue_tax_document_path = file_path
                revenue_tax_document_name = file.filename
        
        
        
        # ==================== CHECK PHONE ====================
        phone_exists = False
        with SessionLocal() as check_db:
            existing_phone = check_db.query(Vendor).filter(Vendor.permanent_phone_number == permanent_phone_number).first()
            if existing_phone:
                phone_exists = True
        
        if phone_exists:
            flash(f"Phone number '{permanent_phone_number}' is already registered. Please use a different phone number.", "error")
            return redirect(url_for("add_vendor"))
        
        # ==================== INSERT VENDOR ====================
        with SessionLocal() as db:
            try:
                # Generate custom_id
                custom_id = generate_vendor_custom_id()
                
                # Create new vendor
                new_vendor = Vendor(
                    custom_id=custom_id,
                    zonenumber=zonenumber,
                    wardnumber=wardnumber,
                    registered_entity_name=registered_entity_name,
                    business_name=business_name if business_name else None,
                    permanent_phone_number=permanent_phone_number,
                    permanent_whatsapp_number=permanent_whatsapp_number if permanent_whatsapp_number else None,
                    email_id=email_id,  # Store in lowercase
                    gstin=gstin,
                    trade_license_number=trade_license_number,
                    trade_licence_validity_date=trade_licence_validity_date,
                    ENTITY_address=ENTITY_address,
                    pin_code_number=pin_code_number if pin_code_number else None,
                    revenue_tax_document_path=revenue_tax_document_path,
                    revenue_tax_document_name=revenue_tax_document_name
                )
                db.add(new_vendor)
                db.commit()
                
                # Generate QR code
                host_url = request.host_url.rstrip('/')
                qr_path = generate_vendor_qr(new_vendor.custom_id, registered_entity_name, host_url)
                
                # Update QR path
                new_vendor.qr_code_path = qr_path
                db.commit()
                
                flash("Vendor added successfully", "success")
                return redirect(url_for("manage_vendors"))
                
            except IntegrityError as e:
                db.rollback()
                error_msg = str(e)
                
                if 'email' in error_msg.lower():
                    flash(f"Email '{email_id}' is already registered. Please use a different email.", "error")
                elif 'phone' in error_msg.lower():
                    flash(f"Phone number '{permanent_phone_number}' is already registered. Please use a different phone number.", "error")
                else:
                    flash(f"Error adding vendor. Please try again.", "error")
                
                return redirect(url_for("add_vendor"))
                
            except Exception as e:
                db.rollback()
                flash(f"Error adding vendor: {str(e)}", "error")
                return redirect(url_for("add_vendor"))
    
    return render_template("add_vendor.html")
@app.route("/admin/edit_vendor/<int:vendor_id>", methods=["GET", "POST"])
def edit_vendor(vendor_id):
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))
    with SessionLocal() as db:  # CHANGED
        vendor = db.query(Vendor).get(vendor_id)
        if not vendor:
            flash("Vendor not found", "error")
            return redirect(url_for("manage_vendors"))
        if request.method == "POST":
            vendor.zonenumber = request.form["zonenumber"]
            vendor.wardnumber = request.form["wardnumber"]
            vendor.registered_entity_name = request.form["registered_entity_name"]
            vendor.business_name = request.form.get("business_name")
            vendor.permanent_phone_number = request.form["permanent_phone_number"]
            vendor.permanent_whatsapp_number = request.form.get("permanent_whatsapp_number")
            vendor.email_id = request.form["email_id"]
            
            # ✅ FIX: Handle GSTIN with NULL checkbox
            gstin_null = request.form.get("gstin_null") == "1"
            vendor.gstin = None if gstin_null else request.form.get("gstin", "")
            
            # ✅ FIX: Handle Trade License with NULL checkbox
            license_null = request.form.get("license_null") == "1"
            vendor.trade_license_number = None if license_null else request.form.get("trade_license_number", "")
            
            # ✅ FIX: Handle Trade License Validity Date with NULL checkbox
            date_null = request.form.get("date_null") == "1"
            trade_licence_validity_date = request.form.get("trade_licence_validity_date")
            if trade_licence_validity_date and not date_null:
                try:
                    vendor.trade_licence_validity_date = datetime.strptime(trade_licence_validity_date, '%Y-%m-%d').date()
                except ValueError:
                    flash("Invalid trade license validity date format", "error")
                    return render_template("edit_vendor.html", vendor=vendor)
            else:
                vendor.trade_licence_validity_date = None
            
            vendor.ENTITY_address = request.form["ENTITY_address"]
            vendor.pin_code_number = request.form.get("pin_code_number")
            
            # ✅ FIX: Handle Revenue Tax Document
            clear_revenue_tax = request.form.get("clear_revenue_tax") == "1"
            
            # Handle file upload if any
            if 'revenue_tax_document' in request.files:
                file = request.files['revenue_tax_document']
                if file and file.filename and allowed_revenue_tax_file(file.filename):
                    # Delete old file if exists
                    if vendor.revenue_tax_document_path and os.path.exists(vendor.revenue_tax_document_path):
                        try:
                            os.remove(vendor.revenue_tax_document_path)
                            print(f"✅ Deleted old revenue tax file: {vendor.revenue_tax_document_path}")
                        except Exception as e:
                            print(f"⚠️ Error deleting old revenue tax file: {e}")
                    
                    # Save new file
                    import uuid
                    file_ext = file.filename.rsplit('.', 1)[1].lower()
                    unique_filename = f"{uuid.uuid4()}.{file_ext}"
                    file_path = os.path.join(app.config['REVENUE_TAX_FOLDER'], unique_filename)
                    file.save(file_path)
                    
                    vendor.revenue_tax_document_path = file_path
                    vendor.revenue_tax_document_name = file.filename
                    flash("Revenue tax document updated", "success")
                    print(f"✅ New revenue tax document saved: {file_path}")
            
            # Clear revenue tax if checkbox checked
            if clear_revenue_tax:
                if vendor.revenue_tax_document_path and os.path.exists(vendor.revenue_tax_document_path):
                    try:
                        os.remove(vendor.revenue_tax_document_path)
                        print(f"✅ Deleted revenue tax file: {vendor.revenue_tax_document_path}")
                    except Exception as e:
                        print(f"⚠️ Error deleting revenue tax file: {e}")
                vendor.revenue_tax_document_path = None
                vendor.revenue_tax_document_name = None
                flash("Revenue tax document cleared", "success")
            
            
            
            # Handle Revenue Tax Document with NULL option (from the new template)
            revenue_tax_null = request.form.get("revenue_tax_null") == "1"
            
            
            
            # If NULL is checked, clear the document (whether there was an upload or not)
            if revenue_tax_null:
                # Only clear if there's actually a document
                if vendor.revenue_tax_document_path:
                    if os.path.exists(vendor.revenue_tax_document_path):
                        try:
                            os.remove(vendor.revenue_tax_document_path)
                            print(f"✅ Deleted revenue tax file due to NULL selection: {vendor.revenue_tax_document_path}")
                        except Exception as e:
                            print(f"⚠️ Error deleting revenue tax file: {e}")
                    vendor.revenue_tax_document_path = None
                    vendor.revenue_tax_document_name = None
                    flash("Revenue tax document set to NULL", "success")
            # If NULL is not checked, but we have a file upload (handled above), keep it
            
            #  END OF NEW CODE 
            
            try:
                db.commit()
                flash("Vendor updated successfully", "success")
                return redirect(url_for("manage_vendors"))
            except IntegrityError:
                db.rollback()
                flash("Vendor with this details already exists", "error")
            except Exception as e:
                db.rollback()
                flash(f"Error updating vendor: {str(e)}", "error")
        return render_template("edit_vendor.html", vendor=vendor)

@app.route("/admin/delete_vendor/<int:vendor_id>")
def delete_vendor(vendor_id):
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))
    with SessionLocal() as db:  # CHANGED
        vendor = db.query(Vendor).get(vendor_id)
        if not vendor:
            flash("Vendor not found", "error")
            return redirect(url_for("manage_vendors"))
        submission_count = db.query(Submission).filter(Submission.vendor_id == vendor_id).count()
        if submission_count > 0:
            flash(f"Cannot delete vendor '{vendor.registered_entity_name}' because it has {submission_count} submission(s).", "error")
            return redirect(url_for("manage_vendors"))
        
        # Delete QR code if exists
        if vendor.qr_code_path and os.path.exists(vendor.qr_code_path):
            try:
                os.remove(vendor.qr_code_path)
                print(f"✅ Deleted QR code: {vendor.qr_code_path}")
            except OSError as e:
                print(f"⚠️ Could not delete QR code: {e}")
        
        # ✅ NEW: Delete revenue tax document if exists
        if vendor.revenue_tax_document_path and os.path.exists(vendor.revenue_tax_document_path):
            try:
                os.remove(vendor.revenue_tax_document_path)
                print(f"✅ Deleted revenue tax document: {vendor.revenue_tax_document_path}")
            except OSError as e:
                print(f"⚠️ Could not delete revenue tax document: {e}")
        
        db.delete(vendor)
        db.commit()
        flash(f"Vendor '{vendor.registered_entity_name}' deleted successfully", "success")
    return redirect(url_for("manage_vendors"))

@app.route("/admin/download_qr/<int:vendor_id>")
def download_qr(vendor_id):
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))
    with SessionLocal() as db:  # CHANGED
        vendor = db.query(Vendor).get(vendor_id)
        if vendor and vendor.qr_code_path and os.path.exists(vendor.qr_code_path):
            return send_file(vendor.qr_code_path, as_attachment=True)
        flash("QR code not found", "error")
        return redirect(url_for("manage_vendors"))

@app.route("/admin/download_all_qr")
def download_all_qr():
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))
    with SessionLocal() as db:  # CHANGED
        vendors = db.query(Vendor).all()
    if not vendors:
        flash("No vendors found", "warning")
        return redirect(url_for("manage_vendors"))
    zip_buffer = io.BytesIO()
    with zipfile.ZipFile(zip_buffer, "w") as zip_file:
        for vendor in vendors:
            if vendor.qr_code_path and os.path.exists(vendor.qr_code_path):
                zip_file.write(vendor.qr_code_path, os.path.basename(vendor.qr_code_path))
    zip_buffer.seek(0)
    return send_file(zip_buffer, as_attachment=True, download_name="all_qr_codes.zip", mimetype="application/zip")

@app.route("/admin/manage_collectors")
def manage_collectors():
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))
    with SessionLocal() as db:  # CHANGED
        collectors = db.query(Collector).all()
    timestamp = time.time()
    return render_template("manage_collectors.html", collectors=collectors, timestamp=timestamp)

@app.route("/admin/add_collector", methods=["GET", "POST"])
def add_collector():
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))
    if request.method == "POST":
        collector_name = request.form["collector_name"]
        mobile_number = request.form["mobile_number"]
        password = request.form["password"]
        with SessionLocal() as db:  # CHANGED
            try:
                new_collector = Collector(
                    custom_id=generate_collector_custom_id(),
                    collector_name=collector_name,
                    mobile_number=mobile_number,
                    password=generate_password_hash(password)
                )
                db.add(new_collector)
                db.commit()
                flash("Collector added successfully", "success")
                return redirect(url_for("manage_collectors"))
            except IntegrityError:
                db.rollback()
                flash("Mobile number already exists", "error")
            except Exception as e:
                db.rollback()
                flash(f"Error adding collector: {str(e)}", "error")
    return render_template("add_collector.html")

@app.route("/admin/edit_collector/<int:collector_id>", methods=["GET", "POST"])
def edit_collector(collector_id):
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))
    with SessionLocal() as db:  # CHANGED
        collector = db.query(Collector).get(collector_id)
        if not collector:
            flash("Collector not found", "error")
            return redirect(url_for("manage_collectors"))
        if request.method == "POST":
            collector.collector_name = request.form["collector_name"]
            collector.mobile_number = request.form["mobile_number"]
            password = request.form.get("password")
            if password:
                collector.password = generate_password_hash(password)
            try:
                db.commit()
                flash("Collector updated successfully", "success")
                return redirect(url_for("manage_collectors"))
            except IntegrityError:
                db.rollback()
                flash("Mobile number already exists", "error")
            except Exception as e:
                db.rollback()
                flash(f"Error updating collector: {str(e)}", "error")
        return render_template("edit_collector.html", collector=collector)

@app.route("/admin/delete_collector/<int:collector_id>")
def delete_collector(collector_id):
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))
    with SessionLocal() as db:  # CHANGED
        collector = db.query(Collector).get(collector_id)
        if not collector:
            flash("Collector not found", "error")
            return redirect(url_for("manage_collectors"))
        submission_count = db.query(Submission).filter(Submission.collector_id == collector_id).count()
        if submission_count > 0:
            flash(f"Cannot delete collector '{collector.collector_name}' because it has {submission_count} submission(s). Please delete the submissions first or contact administrator.", "error")
            return redirect(url_for("manage_collectors"))
        db.delete(collector)
        db.commit()
        flash(f"Collector '{collector.collector_name}' deleted successfully", "success")
    return redirect(url_for("manage_collectors"))

@app.route("/admin/delete_submission/<int:submission_id>")
def delete_submission(submission_id):
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))

    print(f"Attempting to delete submission ID: {submission_id}")

    with SessionLocal() as db:
        submission = db.query(Submission).get(submission_id)

        if not submission:
            print(f"Submission ID {submission_id} not found")
            flash("Submission not found", "error")
            return redirect(url_for("admin_reports"))

        image_paths = []

        if submission.multiple_image_paths:
            image_paths.extend([
                img.strip()
                for img in submission.multiple_image_paths.split(',')
                if img.strip()
            ])

        if submission.image_path:
            image_paths.append(submission.image_path.strip())

        deleted_files = 0

        for img_path in set(image_paths):
            clean_filename = os.path.basename(img_path.replace('\\', '/').replace('uploads/', ''))
            full_path = os.path.join(app.config['UPLOAD_FOLDER'], clean_filename)

            if os.path.exists(full_path):
                try:
                    os.remove(full_path)
                    deleted_files += 1
                    print(f"✅ Removed image file: {full_path}")
                except OSError as e:
                    print(f"⚠️ Could not remove image file {full_path}: {e}")
            else:
                print(f"⚠️ Image file not found while deleting submission: {full_path}")

        db.delete(submission)
        db.commit()

        print(f"✅ Deleted submission ID: {submission_id}, photos deleted: {deleted_files}")
        flash("Submission deleted successfully", "success")

    return redirect(url_for("admin_reports"))

@app.route("/collector/login", methods=["GET", "POST"])
def collector_login():
    if request.method == "POST":
        mobile_number = request.form["mobile_number"]
        password = request.form["password"]
        with SessionLocal() as db:  # CHANGED
            collector = db.query(Collector).filter_by(mobile_number=mobile_number).first()
            if collector and check_password_hash(collector.password, password):
                session["collector_id"] = collector.id
                return redirect(url_for("collector_form"))
            flash("Invalid login details", "error")
    return render_template("collector_login.html")

@app.route("/collector/logout")
def collector_logout():
    session.pop("collector_id", None)
    # return redirect(url_for("home"))
    return redirect(url_for("collector_login"))

@app.route("/collector_form", methods=["GET", "POST"])
def collector_form():
    if "collector_id" not in session:
        return redirect(url_for("collector_login"))
    
    with SessionLocal() as db:  # CHANGED
        collector = db.query(Collector).get(session["collector_id"])
        if not collector:
            flash("Collector not found", "error")
            return redirect(url_for("collector_login"))

        # NEW: Load all vendors for collector dropdown
        vendors = db.query(Vendor).order_by(Vendor.registered_entity_name.asc()).all()
    
    vendor = None
    vendor_id = request.args.get("vendor_id")
    
    if vendor_id:
        with SessionLocal() as db:  # CHANGED
            vendor = db.query(Vendor).filter(Vendor.custom_id == vendor_id).first()
            if not vendor:
                try:
                    vendor = db.query(Vendor).get(int(vendor_id))
                    print(f"Found vendor by ID {vendor_id}: {vendor}")
                except (ValueError, TypeError):
                    print(f"No valid vendor found for ID {vendor_id}")
    
    if request.method == "POST":
        print("=" * 50)
        print("POST request received")
        print("Form data keys:", list(request.form.keys()))
        print("File keys:", list(request.files.keys()))
        
        vendor_id = request.form.get("vendor_id")
        location = request.form.get("location")
        geo_lat = request.form.get("geo_lat")
        geo_lon = request.form.get("geo_lon")
        
        print(f"vendor_id={vendor_id}, location={location}")
        
      
        # Get the values from the form
        try:
            dry_total = float(request.form.get('dry_total', 0))
            wet_total = float(request.form.get('wet_total', 0))
            dry_count = int(request.form.get('dry_count', 0))
            wet_count = int(request.form.get('wet_count', 0))
            auto_dry_total = float(request.form.get('auto_dry_total', 0))
            auto_wet_total = float(request.form.get('auto_wet_total', 0))
            auto_total = auto_dry_total + auto_wet_total
            manual_total = dry_total + wet_total
            
            # ========== NEW VALIDATION LOGIC ==========
            hasManualDry = dry_total > 0
            hasManualWet = wet_total > 0
            hasAutoDry = auto_dry_total > 0
            hasAutoWet = auto_wet_total > 0
            
            # Condition 4: All four fields have values
            if hasManualDry and hasManualWet and hasAutoDry and hasAutoWet:
                dryDifference = abs(dry_total - auto_dry_total)
                wetDifference = abs(wet_total - auto_wet_total)
                totalDifference = abs(manual_total - auto_total)
                weight_difference = totalDifference
                
                if dryDifference > 5 or wetDifference > 5 or totalDifference > 5:
                    validation_status = 'Problem'
                else:
                    validation_status = 'Accurate'
            else:
                # Conditions 1, 2, 3: Mark as Accurate without comparison
                validation_status = 'Accurate'
                weight_difference = 0  # or abs(manual_total - auto_total)
    
            
            print(f"dry_total={dry_total}, wet_total={wet_total}")
            print(f"dry_count={dry_count}, wet_count={wet_count}")
        except ValueError as e:
            print(f"Error parsing numbers: {e}")
            flash("Invalid data submitted", "error")
            return redirect(url_for("collector_form", vendor_id=vendor_id))
        
        # Validate that we have at least some data
        if dry_count == 0 and wet_count == 0:
            flash("Please add at least one waste entry", "error")
            return redirect(url_for("collector_form", vendor_id=vendor_id))
        
        if not location or location == "Current location will appear here":
            flash("Please get current location", "error")
            return redirect(url_for("collector_form", vendor_id=vendor_id))
        
        # Handle multiple image uploads
        image_paths = []
        multiple_image_paths = ""

        # Process dry waste photos
        for i in range(dry_count):
            photo_key = f'dry_photo_{i}'
            if photo_key in request.files:
                file = request.files[photo_key]
                if file and file.filename:
                    filename = file.filename  # ✅ Keep the original filename with weight!
                    full_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
                    file.save(full_path)
                    image_paths.append(filename)
                    print(f"Saved dry photo {i}: {filename}")

       # Process wet waste photos - KEEP THE ORIGINAL FILENAME!
        for i in range(wet_count):
            photo_key = f'wet_photo_{i}'
            if photo_key in request.files:
                file = request.files[photo_key]
                if file and file.filename:
                    filename = file.filename  # ✅ KEEP the original filename with weight!
                    full_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
                    file.save(full_path)
                    image_paths.append(filename)
                    print(f"Saved wet photo {i}: {filename}")

        # Store as comma-separated string
        if image_paths:
            multiple_image_paths = ', '.join(image_paths)
            print(f"Multiple image paths: {multiple_image_paths}")

        # Vendor lookup for POST
        with SessionLocal() as db:  # CHANGED
            if vendor_id:
                # Try to find by custom_id first
                vendor = db.query(Vendor).filter(Vendor.custom_id == vendor_id).first()
                if not vendor:
                    try:
                        vendor = db.query(Vendor).get(int(vendor_id))
                    except (ValueError, TypeError):
                        vendor = None
            
            # Validate vendor exists
            if not vendor:
                flash("Please scan a valid vendor QR code.", "error")
                print("❌ Validation failed: No valid vendor")
                return redirect(url_for("collector_form"))
            
            # Determine type_of_waste for backward compatibility
            if dry_count > 0 and wet_count > 0:
                type_of_waste = 'Both'
            elif dry_count > 0:
                type_of_waste = 'Dry Waste'
            elif wet_count > 0:
                type_of_waste = 'Wet Waste'
            else:
                type_of_waste = 'Unknown'
            
            print(f"type_of_waste={type_of_waste}")
            
            # Create submission with ALL fields
            submission = Submission(
                timestamp=datetime.now(IST),
                vendor_id=vendor.id,
                collector_id=collector.id,
                zone=vendor.zonenumber if vendor else None,
                ward=vendor.wardnumber if vendor else None,
                registered_entity_name=vendor.registered_entity_name if vendor else None,
                vendor_business_name=vendor.business_name if vendor else None,
                vendor_phone=vendor.permanent_phone_number if vendor else None,
                vendor_email=vendor.email_id if vendor else None,
                vendor_address=vendor.ENTITY_address if vendor else None,
                vendor_gstin=vendor.gstin,
                vendor_trade_license=vendor.trade_license_number if vendor else None,
                collector_name=collector.collector_name,
                collector_mobile=collector.mobile_number,
                type_of_waste=type_of_waste,
                quantity_kg=(dry_total + wet_total + auto_total),
                location=location,
                image_path=image_paths[0] if image_paths else None,
                geo_lat=geo_lat,
                geo_lon=geo_lon,
                
                # NEW FIELDS
                dry_waste_total=dry_total,
                wet_waste_total=wet_total,
                entries_count=dry_count + wet_count,
                dry_entries_count=dry_count,
                wet_entries_count=wet_count,
                multiple_image_paths=multiple_image_paths,

                # NEW: Auto totals
                auto_dry_waste_total=auto_dry_total,
                auto_wet_waste_total=auto_wet_total,
                auto_total=auto_total,
                weight_difference=weight_difference,
                validation_status=validation_status
            )
            
            print(f"📝 Submission created")
            print(f"📝 Total weight: {dry_total + wet_total} KG")
            print(f"📝 Entries: {dry_count + wet_count}")
            
            db.add(submission)
            db.commit()
            
            print(f"✅ Submission committed successfully with ID: {submission.id}")

            # ========== RENAME PHOTO FILES WITH SUBMISSION ID ==========
            renamed_paths = []
            if image_paths:
                collector_name_clean = collector.collector_name.replace(' ', '_')
                vendor_name_clean = vendor.registered_entity_name.replace(' ', '_')

                renamed_paths = rename_photo_files(
                    submission.id,
                    image_paths,
                    collector_name_clean,
                    collector.custom_id,
                    vendor_name_clean,
                    vendor.custom_id
                )

                if renamed_paths:
                    new_multiple_image_paths = ', '.join(renamed_paths)
                    submission.multiple_image_paths = new_multiple_image_paths
                    submission.image_path = renamed_paths[0] if renamed_paths else None
                    db.commit()
                    print(f"✅ Updated offline synced filenames with submission ID: {new_multiple_image_paths}")

            # ============================================
            # PREPARE SUBMISSION DATA FOR GOOGLE SHEETS
            # ============================================
            # Use renamed_paths for Google Sheets (they have Sub ID prefix)
            google_sheets_image_paths = renamed_paths if renamed_paths else image_paths

            submission_data = {
                "timestamp": submission.timestamp,
                "collector_custom_id": getattr(collector, 'custom_id', ''),
                "vendor_custom_id": getattr(vendor, 'custom_id', ''),
                "collector_name": submission.collector_name,
                "collector_mobile": submission.collector_mobile,
                "registered_entity_name": submission.registered_entity_name,
                "business_name": getattr(vendor, 'business_name', ''),
                "vendor_permanent_phone_number": submission.vendor_phone,
                "vendor_permanent_whatsapp_number": getattr(vendor, 'permanent_whatsapp_number', ''),
                "vendor_email": submission.vendor_email,
                "vendor_gstin": submission.vendor_gstin or '',
                "vendor_trade_license": submission.vendor_trade_license or '',
                "vendor_trade_licence_validity_date": getattr(vendor, 'trade_licence_validity_date', None).isoformat() if getattr(vendor, 'trade_licence_validity_date', None) else '',
                "zone": submission.zone,
                "ward": submission.ward,
                "vendor_address": submission.vendor_address,
                "type_of_waste": submission.type_of_waste,
                "quantity_kg": submission.quantity_kg,
                "location": submission.location,
                "pin_code_number": getattr(vendor, 'pin_code_number', ''),
                "image_path": google_sheets_image_paths[0] if google_sheets_image_paths else '',
                "multiple_image_paths": ', '.join(google_sheets_image_paths) if google_sheets_image_paths else '',
                "geo_lat": submission.geo_lat or '',
                "geo_lon": submission.geo_lon or '',
                
                # ========== MANUAL TOTALS ==========
                "dry_waste_total": submission.dry_waste_total or 0.0,
                "wet_waste_total": submission.wet_waste_total or 0.0,
                
                # ========== AUTO TOTALS ==========
                "auto_dry_waste_total": submission.auto_dry_waste_total or 0.0,
                "auto_wet_waste_total": submission.auto_wet_waste_total or 0.0,
                "auto_total": submission.auto_total or 0.0,
                
                # ========== ENTRY COUNTS ==========
                "entries_count": submission.entries_count or 0,
                "dry_entries_count": submission.dry_entries_count or 0,
                "wet_entries_count": submission.wet_entries_count or 0,
                
                "revenue_tax_document_name": vendor.revenue_tax_document_name or ''
            }




            # 🔴 DEBUG PRINTS
            print("\n🔍 DEBUG - CHECKING SUBMISSION DATA:")
            for key, value in submission_data.items():
                print(f"  {key}: {value}")
            
            # Append to Excel
            try:
                append_to_excel(submission_data)
                print("✅ Data appended to Excel")
            except Exception as e:
                print(f"❌ Error appending to Excel: {e}")
            
            # Send to Google Sheets
            try:
                print(f"Attempting to send data to Google Sheets...")
                success = google_sheets_service.append_submission_data(submission_data)
                if success:
                    print("✅ Successfully sent data to Google Sheets!")
                else:
                    print("❌ Failed to send data to Google Sheets")
            except Exception as e:
                print(f"❌ Error sending to Google Sheets: {e}")
            
            # ✅ SUCCESS - redirect to success page
            print(f"✅ Redirecting to success page")
            flash("Submission successful!", "success")
            return redirect(url_for("success"))
    
    return render_template(
    "collector_form.html",
    collector=collector,
    vendor=vendor,
    vendors=vendors
)


@app.route("/api/sync_submission", methods=["POST"])
def api_sync_submission():
    if "collector_id" not in session:
        return jsonify({"success": False, "message": "Collector not authenticated"}), 401

    data = request.get_json()
    if not data:
        return jsonify({"success": False, "message": "No JSON payload received"}), 400

    import base64

    with SessionLocal() as db:
        collector = db.query(Collector).get(session["collector_id"])
        if not collector:
            return jsonify({"success": False, "message": "Collector not found"}), 404

        vendor_id = data.get("vendor_id")
        vendor = None

        if vendor_id:
            vendor = db.query(Vendor).filter(Vendor.custom_id == str(vendor_id)).first()
            if not vendor:
                try:
                    vendor = db.query(Vendor).get(int(vendor_id))
                except (ValueError, TypeError):
                    vendor = None

        if not vendor:
            return jsonify({"success": False, "message": "Vendor not found"}), 404

        # =========================
        # Read payload values
        # =========================
        dry_entries = data.get("dry_entries", [])
        wet_entries = data.get("wet_entries", [])

        dry_count = int(data.get("dry_count", 0))
        wet_count = int(data.get("wet_count", 0))

        dry_total = float(data.get("dry_total", 0))
        wet_total = float(data.get("wet_total", 0))
        auto_dry_total = float(data.get("auto_dry_total", 0))
        auto_wet_total = float(data.get("auto_wet_total", 0))
        auto_total = float(data.get("auto_total", 0))
        if auto_total <= 0:
            auto_total = auto_dry_total + auto_wet_total
        manual_total = float(data.get("manual_total", 0))
        weight_difference = float(data.get("weight_difference", 0))
        validation_status = data.get("validation_status", "Pending")

        image_paths = []

        # =========================
        # Save offline photos
        # =========================
        def save_offline_photo(photo_obj):
            if not photo_obj:
                return None

            filename = photo_obj.get("name")
            data_url = photo_obj.get("dataUrl")

            if not filename or not data_url:
                return None

            try:
                header, encoded = data_url.split(",", 1)
                binary_data = base64.b64decode(encoded)
            except Exception:
                return None

            safe_filename = os.path.basename(filename)
            full_path = os.path.join(app.config["UPLOAD_FOLDER"], safe_filename)

            with open(full_path, "wb") as f:
                f.write(binary_data)

            return safe_filename

        for entry in dry_entries:
            saved = save_offline_photo(entry.get("photo"))
            if saved:
                image_paths.append(saved)

        for entry in wet_entries:
            saved = save_offline_photo(entry.get("photo"))
            if saved:
                image_paths.append(saved)

        multiple_image_paths = ", ".join(image_paths) if image_paths else ""

        # =========================
        # Create submission
        # =========================
        submission = Submission(
            timestamp=datetime.now(IST),
            vendor_id=vendor.id,
            collector_id=collector.id,
            zone=vendor.zonenumber if vendor else None,
            ward=vendor.wardnumber if vendor else None,
            registered_entity_name=vendor.registered_entity_name if vendor else None,
            vendor_business_name=vendor.business_name if vendor else None,
            vendor_phone=vendor.permanent_phone_number if vendor else None,
            vendor_email=vendor.email_id if vendor else None,
            vendor_address=vendor.ENTITY_address if vendor else None,
            vendor_gstin=vendor.gstin,
            vendor_trade_license=vendor.trade_license_number if vendor else None,
            collector_name=collector.collector_name,
            collector_mobile=collector.mobile_number,
            type_of_waste=data.get("type_of_waste", "Unknown"),
            quantity_kg=(dry_total + wet_total + auto_total),
            location=data.get("location"),
            image_path=image_paths[0] if image_paths else None,
            geo_lat=data.get("geo_lat"),
            geo_lon=data.get("geo_lon"),
            dry_waste_total=dry_total,
            wet_waste_total=wet_total,
            entries_count=dry_count + wet_count,
            dry_entries_count=dry_count,
            wet_entries_count=wet_count,
            multiple_image_paths=multiple_image_paths,
            auto_dry_waste_total=auto_dry_total,
            auto_wet_waste_total=auto_wet_total,
            auto_total=auto_total,
            weight_difference=weight_difference,
            validation_status=validation_status
        )

        db.add(submission)
        db.commit()

        print(f"✅ Offline submission committed successfully with ID: {submission.id}")

        # =========================
        # Rename photos exactly like online flow
        # =========================
        renamed_paths = []
        if image_paths:
            collector_name_clean = collector.collector_name.replace(' ', '_')
            vendor_name_clean = vendor.registered_entity_name.replace(' ', '_')

            renamed_paths = rename_photo_files(
                submission.id,
                image_paths,
                collector_name_clean,
                collector.custom_id,
                vendor_name_clean,
                vendor.custom_id
            )

            if renamed_paths:
                new_multiple_image_paths = ', '.join(renamed_paths)
                submission.multiple_image_paths = new_multiple_image_paths
                submission.image_path = renamed_paths[0] if renamed_paths else None
                db.commit()
                print(f"✅ Updated offline synced filenames with submission ID: {new_multiple_image_paths}")

        # =========================
        # Use renamed paths for Excel / Google Sheets
        # =========================
        google_sheets_image_paths = renamed_paths if renamed_paths else image_paths

        submission_data = {
            "timestamp": submission.timestamp,
            "collector_custom_id": getattr(collector, 'custom_id', ''),
            "vendor_custom_id": getattr(vendor, 'custom_id', ''),
            "collector_name": submission.collector_name,
            "collector_mobile": submission.collector_mobile,
            "registered_entity_name": submission.registered_entity_name,
            "business_name": getattr(vendor, 'business_name', ''),
            "vendor_permanent_phone_number": submission.vendor_phone,
            "vendor_permanent_whatsapp_number": getattr(vendor, 'permanent_whatsapp_number', ''),
            "vendor_email": submission.vendor_email,
            "vendor_gstin": submission.vendor_gstin or '',
            "vendor_trade_license": submission.vendor_trade_license or '',
            "vendor_trade_licence_validity_date": getattr(vendor, 'trade_licence_validity_date', None).isoformat() if getattr(vendor, 'trade_licence_validity_date', None) else '',
            "zone": submission.zone,
            "ward": submission.ward,
            "vendor_address": submission.vendor_address,
            "type_of_waste": submission.type_of_waste,
            "quantity_kg": submission.quantity_kg,
            "location": submission.location,
            "pin_code_number": getattr(vendor, 'pin_code_number', ''),
            "image_path": google_sheets_image_paths[0] if google_sheets_image_paths else '',
            "multiple_image_paths": ', '.join(google_sheets_image_paths) if google_sheets_image_paths else '',
            "geo_lat": submission.geo_lat or '',
            "geo_lon": submission.geo_lon or '',
            "dry_waste_total": submission.dry_waste_total or 0.0,
            "wet_waste_total": submission.wet_waste_total or 0.0,
            "auto_dry_waste_total": submission.auto_dry_waste_total or 0.0,
            "auto_wet_waste_total": submission.auto_wet_waste_total or 0.0,
            "auto_total": submission.auto_total or 0.0,
            "entries_count": submission.entries_count or 0,
            "dry_entries_count": submission.dry_entries_count or 0,
            "wet_entries_count": submission.wet_entries_count or 0,
            "weight_difference": submission.weight_difference or 0.0,
            "validation_status": submission.validation_status or 'Pending',
            "revenue_tax_document_name": vendor.revenue_tax_document_name or ''
        }

        # =========================
        # Append to Excel
        # =========================
        try:
            append_to_excel(submission_data)
            print("✅ Offline synced data appended to Excel")
        except Exception as e:
            print(f"❌ Excel sync error: {e}")

        # =========================
        # Append to Google Sheets
        # =========================
        try:
            success = google_sheets_service.append_submission_data(submission_data)
            if success:
                print("✅ Offline synced data sent to Google Sheets")
            else:
                print("❌ Failed to send offline synced data to Google Sheets")
        except Exception as e:
            print(f"❌ Google Sheets sync error: {e}")

        return jsonify({
            "success": True,
            "message": "Offline submission synced successfully",
            "submission_id": submission.id
        })


@app.route("/get_collector_details")
def get_collector_details():
    if "collector_id" not in session:
        return jsonify({"error": "Not authenticated"}), 401
    with SessionLocal() as db:  # CHANGED
        collector = db.query(Collector).get(session["collector_id"])
        if collector:
            return jsonify({
                "id": collector.id,
                "collector_name": collector.collector_name,
                "mobile_number": collector.mobile_number
            })
        return jsonify({"error": "Collector not found"}), 404

@app.route("/manage_vendor/<vendor_id>")
def get_vendor_details(vendor_id):
    # ✅ Only logged-in admin or collector can access vendor details
    if "collector_id" not in session and "admin_id" not in session:
        return jsonify({"error": "Unauthorized"}), 401

    with SessionLocal() as db:  # CHANGED
        vendor = db.query(Vendor).filter(Vendor.custom_id == vendor_id).first()
        if not vendor:
            try:
                numeric_id = int(vendor_id)
                vendor = db.query(Vendor).get(numeric_id)
            except ValueError:
                pass
        if vendor:
            return jsonify({
                "id": vendor.id,
                "custom_id": vendor.custom_id,
                "registered_entity_name": vendor.registered_entity_name,
                "business_name": vendor.business_name,
                "permanent_phone_number": vendor.permanent_phone_number,
                "permanent_whatsapp_number": vendor.permanent_whatsapp_number,
                "email_id": vendor.email_id,
                "gstin": vendor.gstin,
                "trade_license_number": vendor.trade_license_number,
                "trade_licence_validity_date": vendor.trade_licence_validity_date.strftime('%Y-%m-%d') if vendor.trade_licence_validity_date else None,
                "ENTITY_address": vendor.ENTITY_address,
                "pin_code": vendor.pin_code_number,
                "zonenumber": vendor.zonenumber,
                "wardnumber": vendor.wardnumber,
                "revenue_tax_document_path": vendor.revenue_tax_document_path,
                "revenue_tax_document_name": vendor.revenue_tax_document_name
            })
        return jsonify({"error": "Vendor not found"}), 404

@app.route('/vendor/<int:vendor_id>/revenue-tax')
def view_revenue_tax(vendor_id):
    """View/download revenue tax document for a vendor"""
    if "admin_id" not in session and "collector_id" not in session:
        return redirect(url_for("home"))
    
    with SessionLocal() as db:  # CHANGED
        vendor = db.query(Vendor).get(vendor_id)
        if not vendor or not vendor.revenue_tax_document_path:
            flash("Revenue tax document not found", "error")
            return redirect(request.referrer or url_for("home"))
        
        # Check if file exists
        if not os.path.exists(vendor.revenue_tax_document_path):
            flash("Revenue tax document file not found on server", "error")
            return redirect(request.referrer or url_for("home"))
        
        # Get filename for download
        filename = vendor.revenue_tax_document_name or os.path.basename(vendor.revenue_tax_document_path)
        
        # Determine mimetype
        if filename.lower().endswith('.pdf'):
            mimetype = 'application/pdf'
        elif filename.lower().endswith(('.jpg', '.jpeg')):
            mimetype = 'image/jpeg'
        elif filename.lower().endswith('.png'):
            mimetype = 'image/png'
        else:
            mimetype = 'application/octet-stream'
        
        return send_file(
            vendor.revenue_tax_document_path,
            as_attachment=False,
            download_name=filename,
            mimetype=mimetype
        )



@app.route("/success")
def success():
    return render_template("success.html")

def get_or_create_active_draft_session(db, collector_id, vendor_id=None, location=None, geo_lat=None, geo_lon=None):
    query = db.query(CollectorDraftSession).filter(
        CollectorDraftSession.collector_id == collector_id,
        CollectorDraftSession.status == "draft"
    )

    if vendor_id:
        query = query.filter(CollectorDraftSession.vendor_id == vendor_id)
    else:
        query = query.filter(CollectorDraftSession.vendor_id.is_(None))

    active_session = query.order_by(CollectorDraftSession.created_at.desc()).first()

    if active_session:
        if location:
            active_session.location = location
        if geo_lat:
            active_session.geo_lat = geo_lat
        if geo_lon:
            active_session.geo_lon = geo_lon

        db.commit()
        return active_session

    draft_session_id = f"DRAFT_{collector_id}_{datetime.now(IST).strftime('%Y%m%d%H%M%S')}_{uuid.uuid4().hex[:8]}"

    new_session = CollectorDraftSession(
        draft_session_id=draft_session_id,
        collector_id=collector_id,
        vendor_id=vendor_id,
        location=location,
        geo_lat=geo_lat,
        geo_lon=geo_lon,
        status="draft"
    )

    db.add(new_session)
    db.commit()
    db.refresh(new_session)

    return new_session


@app.route("/api/draft/check", methods=["GET"])
def api_draft_check():
    if "collector_id" not in session:
        return jsonify({"success": False, "message": "Collector not authenticated"}), 401

    collector_id = session["collector_id"]

    with SessionLocal() as db:
        draft_session = db.query(CollectorDraftSession).filter(
            CollectorDraftSession.collector_id == collector_id,
            CollectorDraftSession.status == "draft"
        ).order_by(CollectorDraftSession.created_at.desc()).first()

        if not draft_session:
            return jsonify({
                "success": True,
                "has_draft": False,
                "entry_count": 0
            })

        entry_count = db.query(CollectorDraftEntry).filter(
            CollectorDraftEntry.draft_session_id == draft_session.draft_session_id,
            CollectorDraftEntry.status == "draft"
        ).count()

        return jsonify({
            "success": True,
            "has_draft": entry_count > 0,
            "entry_count": entry_count,
            "draft_session_id": draft_session.draft_session_id
        })


@app.route("/api/draft/save_entry", methods=["POST"])
def api_draft_save_entry():
    if "collector_id" not in session:
        return jsonify({"success": False, "message": "Collector not authenticated"}), 401

    collector_id = session["collector_id"]

    try:
        vendor_id_raw = request.form.get("vendor_id")
        vendor_id = None

        waste_type = request.form.get("waste_type")
        manual_weight = float(request.form.get("manual_weight") or 0)
        auto_weight = float(request.form.get("auto_weight") or 0)

        location = request.form.get("location")
        geo_lat = request.form.get("geo_lat")
        geo_lon = request.form.get("geo_lon")

        entry_index = request.form.get("entry_index")
        entry_index = int(entry_index) if entry_index else None

        if waste_type not in ["Dry Waste", "Wet Waste"]:
            return jsonify({"success": False, "message": "Invalid waste type"}), 400

        with SessionLocal() as db:
            vendor = None

            if not vendor_id_raw:
                return jsonify({"success": False, "message": "Vendor is required"}), 400

            vendor = db.query(Vendor).filter(Vendor.custom_id == str(vendor_id_raw)).first()

            if not vendor:
                try:
                    vendor = db.query(Vendor).get(int(vendor_id_raw))
                except Exception:
                    vendor = None

            if not vendor:
                return jsonify({"success": False, "message": "Invalid vendor selected"}), 404

            vendor_id = vendor.id

            draft_session = get_or_create_active_draft_session(
                db=db,
                collector_id=collector_id,
                vendor_id=vendor_id,
                location=location,
                geo_lat=geo_lat,
                geo_lon=geo_lon
            )

            photo_path = None

            if "photo" in request.files:
                photo = request.files["photo"]

                if photo and photo.filename:
                    original_filename = secure_filename(photo.filename)
                    file_ext = original_filename.rsplit(".", 1)[1].lower() if "." in original_filename else "jpg"

                    safe_filename = (
                        f"{draft_session.draft_session_id}_"
                        f"{waste_type.replace(' ', '_')}_"
                        f"{int(time.time())}_"
                        f"{uuid.uuid4().hex[:8]}.{file_ext}"
                    )

                    full_path = os.path.join(app.config["DRAFT_UPLOAD_FOLDER"], safe_filename)
                    photo.save(full_path)

                    photo_path = f"drafts/{safe_filename}"

            draft_entry = CollectorDraftEntry(
                draft_session_id=draft_session.draft_session_id,
                collector_id=collector_id,
                vendor_id=vendor_id,
                waste_type=waste_type,
                manual_weight=manual_weight,
                auto_weight=auto_weight,
                photo_path=photo_path,
                entry_index=entry_index,
                status="draft"
            )

            db.add(draft_entry)
            db.commit()
            db.refresh(draft_entry)

            return jsonify({
                "success": True,
                "message": "Draft entry saved",
                "draft_session_id": draft_session.draft_session_id,
                "draft_entry_id": draft_entry.id,
                "photo_path": photo_path
            })

    except Exception as e:
        print(f"❌ Draft save error: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({"success": False, "message": str(e)}), 500


@app.route("/api/draft/list", methods=["GET"])
def api_draft_list():
    if "collector_id" not in session:
        return jsonify({"success": False, "message": "Collector not authenticated"}), 401

    collector_id = session["collector_id"]

    with SessionLocal() as db:
        draft_session = db.query(CollectorDraftSession).filter(
            CollectorDraftSession.collector_id == collector_id,
            CollectorDraftSession.status == "draft"
        ).order_by(CollectorDraftSession.created_at.desc()).first()

        if not draft_session:
            return jsonify({
                "success": True,
                "has_draft": False,
                "entries": []
            })

        entries = db.query(CollectorDraftEntry).filter(
            CollectorDraftEntry.draft_session_id == draft_session.draft_session_id,
            CollectorDraftEntry.status == "draft"
        ).order_by(CollectorDraftEntry.id.asc()).all()

        entry_data = []

        for entry in entries:
            entry_data.append({
                "id": entry.id,
                "draft_session_id": entry.draft_session_id,
                "collector_id": entry.collector_id,
                "vendor_id": entry.vendor_id,
                "waste_type": entry.waste_type,
                "manual_weight": float(entry.manual_weight or 0),
                "auto_weight": float(entry.auto_weight or 0),
                "photo_path": entry.photo_path,
                "photo_url": f"/uploads/{entry.photo_path}" if entry.photo_path else None,
                "entry_index": entry.entry_index,
                "created_at": entry.created_at.strftime("%Y-%m-%d %H:%M:%S") if entry.created_at else ""
            })

        return jsonify({
            "success": True,
            "has_draft": len(entry_data) > 0,
            "draft_session_id": draft_session.draft_session_id,
            "location": draft_session.location,
            "geo_lat": draft_session.geo_lat,
            "geo_lon": draft_session.geo_lon,
            "entries": entry_data
        })


@app.route("/api/draft/delete_entry/<int:entry_id>", methods=["DELETE"])
def api_draft_delete_entry(entry_id):
    if "collector_id" not in session:
        return jsonify({"success": False, "message": "Collector not authenticated"}), 401

    collector_id = session["collector_id"]

    with SessionLocal() as db:
        entry = db.query(CollectorDraftEntry).filter(
            CollectorDraftEntry.id == entry_id,
            CollectorDraftEntry.collector_id == collector_id,
            CollectorDraftEntry.status == "draft"
        ).first()

        if not entry:
            return jsonify({"success": False, "message": "Draft entry not found"}), 404

        entry.status = "deleted"
        db.commit()

        return jsonify({
            "success": True,
            "message": "Draft entry deleted"
        })


@app.route("/api/draft/clear", methods=["POST"])
def api_draft_clear():
    if "collector_id" not in session:
        return jsonify({"success": False, "message": "Collector not authenticated"}), 401

    collector_id = session["collector_id"]

    with SessionLocal() as db:
        draft_session = db.query(CollectorDraftSession).filter(
            CollectorDraftSession.collector_id == collector_id,
            CollectorDraftSession.status == "draft"
        ).order_by(CollectorDraftSession.created_at.desc()).first()

        if not draft_session:
            return jsonify({"success": True, "message": "No draft found"})

        entries = db.query(CollectorDraftEntry).filter(
            CollectorDraftEntry.draft_session_id == draft_session.draft_session_id,
            CollectorDraftEntry.status == "draft"
        ).all()

        for entry in entries:
            entry.status = "deleted"

        draft_session.status = "cancelled"

        db.commit()

        return jsonify({
            "success": True,
            "message": "Draft cleared"
        })

@app.route("/api/draft/submit_all", methods=["POST"])
def api_draft_submit_all():
    if "collector_id" not in session:
        return jsonify({"success": False, "message": "Collector not authenticated"}), 401

    collector_id = session["collector_id"]

    try:
        with SessionLocal() as db:
            collector = db.query(Collector).get(collector_id)

            if not collector:
                return jsonify({"success": False, "message": "Collector not found"}), 404

            draft_session = db.query(CollectorDraftSession).filter(
                CollectorDraftSession.collector_id == collector_id,
                CollectorDraftSession.status == "draft"
            ).order_by(CollectorDraftSession.created_at.desc()).first()

            if not draft_session:
                return jsonify({"success": False, "message": "No active draft found"}), 404

            draft_entries = db.query(CollectorDraftEntry).filter(
                CollectorDraftEntry.draft_session_id == draft_session.draft_session_id,
                CollectorDraftEntry.collector_id == collector_id,
                CollectorDraftEntry.status == "draft"
            ).order_by(CollectorDraftEntry.id.asc()).all()

            if not draft_entries:
                return jsonify({"success": False, "message": "No draft entries found"}), 400

            vendor = None
            if draft_session.vendor_id:
                vendor = db.query(Vendor).get(draft_session.vendor_id)

            if not vendor:
                return jsonify({"success": False, "message": "Vendor not found for draft"}), 404

            dry_entries = [e for e in draft_entries if e.waste_type == "Dry Waste"]
            wet_entries = [e for e in draft_entries if e.waste_type == "Wet Waste"]

            manual_dry_total = sum(float(e.manual_weight or 0) for e in dry_entries)
            manual_wet_total = sum(float(e.manual_weight or 0) for e in wet_entries)

            auto_dry_total = sum(float(e.auto_weight or 0) for e in dry_entries)
            auto_wet_total = sum(float(e.auto_weight or 0) for e in wet_entries)

            manual_total = manual_dry_total + manual_wet_total
            auto_total = auto_dry_total + auto_wet_total
            final_total = manual_total + auto_total

            dry_count = len(dry_entries)
            wet_count = len(wet_entries)

            if dry_count > 0 and wet_count > 0:
                type_of_waste = "Both"
            elif dry_count > 0:
                type_of_waste = "Dry Waste"
            elif wet_count > 0:
                type_of_waste = "Wet Waste"
            else:
                type_of_waste = "Unknown"

            has_manual_dry = manual_dry_total > 0
            has_manual_wet = manual_wet_total > 0
            has_auto_dry = auto_dry_total > 0
            has_auto_wet = auto_wet_total > 0

            if has_manual_dry and has_manual_wet and has_auto_dry and has_auto_wet:
                dry_difference = abs(manual_dry_total - auto_dry_total)
                wet_difference = abs(manual_wet_total - auto_wet_total)
                total_difference = abs(manual_total - auto_total)
                weight_difference = total_difference

                if dry_difference > 5 or wet_difference > 5 or total_difference > 5:
                    validation_status = "Problem"
                else:
                    validation_status = "Accurate"
            else:
                weight_difference = 0
                validation_status = "Accurate"

            submission = Submission(
                timestamp=datetime.now(IST),

                vendor_id=vendor.id,
                collector_id=collector.id,

                zone=vendor.zonenumber if vendor else None,
                ward=vendor.wardnumber if vendor else None,

                registered_entity_name=vendor.registered_entity_name if vendor else None,
                vendor_business_name=vendor.business_name if vendor else None,
                vendor_phone=vendor.permanent_phone_number if vendor else None,
                vendor_email=vendor.email_id if vendor else None,
                vendor_address=vendor.ENTITY_address if vendor else None,
                vendor_gstin=vendor.gstin if vendor else None,
                vendor_trade_license=vendor.trade_license_number if vendor else None,

                collector_name=collector.collector_name,
                collector_mobile=collector.mobile_number,

                type_of_waste=type_of_waste,
                quantity_kg=final_total,

                location=draft_session.location,
                geo_lat=draft_session.geo_lat,
                geo_lon=draft_session.geo_lon,

                dry_waste_total=manual_dry_total,
                wet_waste_total=manual_wet_total,

                auto_dry_waste_total=auto_dry_total,
                auto_wet_waste_total=auto_wet_total,
                auto_total=auto_total,

                entries_count=dry_count + wet_count,
                dry_entries_count=dry_count,
                wet_entries_count=wet_count,

                weight_difference=weight_difference,
                validation_status=validation_status
            )

            db.add(submission)
            db.commit()
            db.refresh(submission)

            final_image_paths = []

            for entry in draft_entries:
                if not entry.photo_path:
                    continue

                old_relative_path = entry.photo_path.replace("\\", "/").replace("uploads/", "")
                old_filename = os.path.basename(old_relative_path)
                old_full_path = os.path.join(app.config["UPLOAD_FOLDER"], "drafts", old_filename)

                if not os.path.exists(old_full_path):
                    print(f"⚠️ Draft photo missing: {old_full_path}")
                    continue

                waste_short = "Dry" if entry.waste_type == "Dry Waste" else "Wet"
                manual_weight = float(entry.manual_weight or 0)
                auto_weight = float(entry.auto_weight or 0)

                final_filename = (
                    f"Sub{submission.id}_"
                    f"{collector.collector_name.replace(' ', '_')}_"
                    f"{collector.custom_id}_"
                    f"{vendor.registered_entity_name.replace(' ', '_')}_"
                    f"{vendor.custom_id}_"
                    f"{waste_short}_"
                    f"manual_{manual_weight:.1f}kg_"
                    f"fetch_{auto_weight:.1f}kg_"
                    f"{datetime.now(IST).strftime('%d-%b-%Y_%H-%M-%S')}_"
                    f"{entry.id}.jpg"
                )

                final_filename = secure_filename(final_filename)
                final_full_path = os.path.join(app.config["UPLOAD_FOLDER"], final_filename)

                shutil.move(old_full_path, final_full_path)

                final_image_paths.append(final_filename)

            if final_image_paths:
                submission.multiple_image_paths = ", ".join(final_image_paths)
                submission.image_path = final_image_paths[0]
            else:
                submission.multiple_image_paths = None
                submission.image_path = None

            for entry in draft_entries:
                entry.status = "submitted"

            draft_session.status = "submitted"
            draft_session.submitted_at = datetime.now(IST)

            db.commit()

            submission_data = {
                "timestamp": submission.timestamp,
                "collector_custom_id": getattr(collector, "custom_id", ""),
                "vendor_custom_id": getattr(vendor, "custom_id", ""),
                "collector_name": submission.collector_name,
                "collector_mobile": submission.collector_mobile,
                "registered_entity_name": submission.registered_entity_name,
                "business_name": getattr(vendor, "business_name", ""),
                "vendor_permanent_phone_number": submission.vendor_phone,
                "vendor_permanent_whatsapp_number": getattr(vendor, "permanent_whatsapp_number", ""),
                "vendor_email": submission.vendor_email,
                "vendor_gstin": submission.vendor_gstin or "",
                "vendor_trade_license": submission.vendor_trade_license or "",
                "vendor_trade_licence_validity_date": getattr(vendor, "trade_licence_validity_date", None).isoformat() if getattr(vendor, "trade_licence_validity_date", None) else "",
                "zone": submission.zone,
                "ward": submission.ward,
                "vendor_address": submission.vendor_address,
                "type_of_waste": submission.type_of_waste,
                "quantity_kg": submission.quantity_kg,
                "location": submission.location,
                "pin_code_number": getattr(vendor, "pin_code_number", ""),
                "image_path": final_image_paths[0] if final_image_paths else "",
                "multiple_image_paths": ", ".join(final_image_paths) if final_image_paths else "",
                "geo_lat": submission.geo_lat or "",
                "geo_lon": submission.geo_lon or "",

                "dry_waste_total": submission.dry_waste_total or 0.0,
                "wet_waste_total": submission.wet_waste_total or 0.0,

                "auto_dry_waste_total": submission.auto_dry_waste_total or 0.0,
                "auto_wet_waste_total": submission.auto_wet_waste_total or 0.0,
                "auto_total": submission.auto_total or 0.0,

                "entries_count": submission.entries_count or 0,
                "dry_entries_count": submission.dry_entries_count or 0,
                "wet_entries_count": submission.wet_entries_count or 0,

                "weight_difference": submission.weight_difference or 0.0,
                "validation_status": submission.validation_status or "Pending",

                "revenue_tax_document_name": vendor.revenue_tax_document_name or ""
            }

            try:
                append_to_excel(submission_data)
                print("✅ Draft final data appended to Excel")
            except Exception as e:
                print(f"❌ Draft Excel append error: {e}")

            try:
                success = google_sheets_service.append_submission_data(submission_data)
                if success:
                    print("✅ Draft final data sent to Google Sheets")
                else:
                    print("❌ Draft final Google Sheets failed")
            except Exception as e:
                print(f"❌ Draft Google Sheets error: {e}")

            return jsonify({
                "success": True,
                "message": "Draft submitted successfully",
                "submission_id": submission.id,
                "redirect_url": url_for("success")
            })

    except Exception as e:
        print(f"❌ Draft submit error: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({"success": False, "message": str(e)}), 500        

@app.route("/admin/google_sheets_config", methods=["GET", "POST"])
def google_sheets_config():
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))
    if request.method == "POST":
        spreadsheet_id = request.form.get("spreadsheet_id")
        if spreadsheet_id:
            google_sheets_service.set_spreadsheet_id(spreadsheet_id)
            success, message = google_sheets_service.test_connection()
            if success:
                flash(f"Google Sheets connected successfully! {message}", "success")
            else:
                flash(f"Google Sheets connection failed: {message}", "error")
        else:
            flash("Please enter a valid spreadsheet ID", "error")
    return render_template("google_sheet_config.html")

@app.route("/admin/test_google_sheets")
def test_google_sheets():
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))
    success, message = google_sheets_service.test_connection()
    if success:
        flash(f"Google Sheets test successful! {message}", "success")
    else:
        flash(f"Google Sheets test failed: {message}", "error")
    return redirect(url_for("google_sheets_config"))




from sqlalchemy import func
from datetime import datetime, timedelta
from sqlalchemy.orm import joinedload, contains_eager
from sqlalchemy import func, distinct

def get_effective_waste_weights(sub):
    """
    Used only for report/dashboard/visualization calculations.

    IMPORTANT:
    Total waste = manual total + auto fetched total.

    This does not modify DB records. It only decides how reports calculate totals.
    """
    manual_dry = float(sub.dry_waste_total or 0)
    manual_wet = float(sub.wet_waste_total or 0)
    manual_total = manual_dry + manual_wet

    auto_dry = float(sub.auto_dry_waste_total or 0)
    auto_wet = float(sub.auto_wet_waste_total or 0)
    auto_total = float(sub.auto_total or 0)

    if auto_total <= 0:
        auto_total = auto_dry + auto_wet

    # If auto_total exists but dry/wet split is missing, assign it to waste type.
    if auto_total > 0 and auto_dry <= 0 and auto_wet <= 0:
        waste_type = sub.type_of_waste or ""
        if waste_type == "Dry Waste":
            auto_dry = auto_total
        elif waste_type == "Wet Waste":
            auto_wet = auto_total

    total = manual_total + auto_total

    # Fallback for very old submissions where only quantity_kg was stored.
    if total <= 0:
        quantity = float(sub.quantity_kg or 0)
        waste_type = sub.type_of_waste or ""
        return {
            "manual_dry": manual_dry,
            "manual_wet": manual_wet,
            "manual_total": manual_total,
            "auto_dry": auto_dry,
            "auto_wet": auto_wet,
            "auto_total": auto_total,
            "dry": quantity if waste_type == "Dry Waste" else 0.0,
            "wet": quantity if waste_type == "Wet Waste" else 0.0,
            "total": quantity,
            "source": "quantity_fallback"
        }

    return {
        "manual_dry": manual_dry,
        "manual_wet": manual_wet,
        "manual_total": manual_total,
        "auto_dry": auto_dry,
        "auto_wet": auto_wet,
        "auto_total": auto_total,
        "dry": manual_dry + auto_dry,
        "wet": manual_wet + auto_wet,
        "total": total,
        "source": "manual_plus_auto"
    }


def apply_submission_report_filters(query):
    """Apply all report filters consistently for cards, list, ZIP/report pages, and visualization."""
    duration = request.args.get("duration", "all")
    date_filter = request.args.get("date", "")
    start_date_filter = request.args.get("start_date", "")
    end_date_filter = request.args.get("end_date", "")
    year_filter = request.args.get("year", "")
    month_filter = request.args.get("month", "")

    vendor_filter = request.args.get("vendor", "all")
    collector_filter = request.args.get("collector", "all")
    vendor_id_filter = request.args.get("vendor_id", "all")
    collector_id_filter = request.args.get("collector_id", "all")
    zone_filter = request.args.get("zone", "all")
    ward_filter = request.args.get("ward", "all")
    registered_entity_filter = request.args.get("registered_entity", "all")
    business_name_filter = request.args.get("business_name", "all")
    validation_status_filter = request.args.get("validation_status", "all")
    waste_type_filter = request.args.get("waste_type", "all")

    try:
        if date_filter:
            d = datetime.strptime(date_filter, "%Y-%m-%d").date()
            start = datetime.combine(d, datetime.min.time())
            end = datetime.combine(d, datetime.max.time())
            query = query.filter(Submission.timestamp >= start, Submission.timestamp <= end)

        elif start_date_filter and end_date_filter:
            start = datetime.strptime(start_date_filter, "%Y-%m-%d")
            end = datetime.strptime(end_date_filter, "%Y-%m-%d") + timedelta(days=1) - timedelta(seconds=1)
            query = query.filter(Submission.timestamp >= start, Submission.timestamp <= end)

        elif year_filter and month_filter:
            y = int(year_filter)
            m = int(month_filter)
            start = datetime(y, m, 1)
            if m == 12:
                end = datetime(y + 1, 1, 1) - timedelta(seconds=1)
            else:
                end = datetime(y, m + 1, 1) - timedelta(seconds=1)
            query = query.filter(Submission.timestamp >= start, Submission.timestamp <= end)

        elif year_filter:
            y = int(year_filter)
            start = datetime(y, 1, 1)
            end = datetime(y + 1, 1, 1) - timedelta(seconds=1)
            query = query.filter(Submission.timestamp >= start, Submission.timestamp <= end)

        elif duration == "today":
            today = datetime.now(IST).date()
            start = datetime.combine(today, datetime.min.time())
            end = datetime.combine(today, datetime.max.time())
            query = query.filter(Submission.timestamp >= start, Submission.timestamp <= end)

        elif duration == "week":
            query = query.filter(Submission.timestamp >= datetime.now(IST).replace(tzinfo=None) - timedelta(days=7))

        elif duration == "month":
            query = query.filter(Submission.timestamp >= datetime.now(IST).replace(tzinfo=None) - timedelta(days=30))

        elif duration == "year":
            query = query.filter(Submission.timestamp >= datetime.now(IST).replace(tzinfo=None) - timedelta(days=365))

    except Exception as e:
        print(f"Report date filter error: {e}")

    if vendor_filter != "all" and vendor_filter:
        query = query.filter(Submission.registered_entity_name.ilike(f"%{vendor_filter}%"))

    if collector_filter != "all" and collector_filter:
        query = query.filter(Submission.collector_name.ilike(f"%{collector_filter}%"))

    if vendor_id_filter != "all" and vendor_id_filter:
        try:
            query = query.filter(Submission.vendor_id == int(vendor_id_filter))
        except Exception as e:
            print(f"Vendor ID filter error: {e}")

    if collector_id_filter != "all" and collector_id_filter:
        try:
            query = query.filter(Submission.collector_id == int(collector_id_filter))
        except Exception as e:
            print(f"Collector ID filter error: {e}")

    if zone_filter != "all" and zone_filter:
        query = query.filter(Submission.zone == zone_filter)

    if ward_filter != "all" and ward_filter:
        query = query.filter(Submission.ward == ward_filter)

    if registered_entity_filter != "all" and registered_entity_filter:
        query = query.filter(Submission.registered_entity_name.ilike(f"%{registered_entity_filter}%"))

    if business_name_filter != "all" and business_name_filter:
        query = query.filter(Submission.vendor_business_name.ilike(f"%{business_name_filter}%"))

    if validation_status_filter != "all" and validation_status_filter:
        query = query.filter(Submission.validation_status == validation_status_filter)

    if waste_type_filter != "all" and waste_type_filter:
        if waste_type_filter == "Both":
            query = query.filter(Submission.type_of_waste.in_(["Dry Waste", "Wet Waste", "Both"]))
        else:
            query = query.filter(Submission.type_of_waste.in_([waste_type_filter, "Both"]))

    return query


@app.route("/admin/reports")
def admin_reports():
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))

    duration = request.args.get("duration", "all")
    date_filter = request.args.get("date", "")
    vendor_filter = request.args.get("vendor", "all")
    collector_filter = request.args.get("collector", "all")
    vendor_id_filter = request.args.get("vendor_id", "all")
    collector_id_filter = request.args.get("collector_id", "all")
    zone_filter = request.args.get("zone", "all")
    ward_filter = request.args.get("ward", "all")
    registered_entity_filter = request.args.get("registered_entity", "all")
    business_name_filter = request.args.get("business_name", "all")
    validation_status_filter = request.args.get("validation_status", "all")

    page = request.args.get("page", 1, type=int)
    per_page = request.args.get("per_page", 25, type=int)
    per_page = min(per_page, 100)

    with SessionLocal() as db:
        query = apply_submission_report_filters(db.query(Submission))

        total_submissions = query.count()
        all_filtered_submissions = query.order_by(Submission.timestamp.desc()).all()

        total_quantity = sum(
            get_effective_waste_weights(s)["total"]
            for s in all_filtered_submissions
        )

        unique_collectors = len({
            s.collector_id for s in all_filtered_submissions if s.collector_id
        })

        unique_vendors = len({
            s.vendor_id for s in all_filtered_submissions if s.vendor_id
        })

        zone_stats = {}
        for s in all_filtered_submissions:
            z = s.zone or "Unknown"
            weights = get_effective_waste_weights(s)

            if z not in zone_stats:
                zone_stats[z] = {"count": 0, "quantity": 0.0}

            zone_stats[z]["count"] += 1
            zone_stats[z]["quantity"] += weights["total"]

        submissions = query.order_by(Submission.timestamp.desc())             .offset((page - 1) * per_page)             .limit(per_page)             .all()

        vendor_options = [
            v[0] for v in db.query(Submission.registered_entity_name)
            .distinct()
            .filter(Submission.registered_entity_name.isnot(None))
            .order_by(Submission.registered_entity_name.asc())
            .all()
            if v[0]
        ]

        collector_options = [
            c[0] for c in db.query(Submission.collector_name)
            .distinct()
            .filter(Submission.collector_name.isnot(None))
            .order_by(Submission.collector_name.asc())
            .all()
            if c[0]
        ]

        zone_options = [
            z[0] for z in db.query(Submission.zone)
            .distinct()
            .filter(Submission.zone.isnot(None))
            .order_by(Submission.zone.asc())
            .all()
            if z[0]
        ]

        ward_options = [
            w[0] for w in db.query(Submission.ward)
            .distinct()
            .filter(Submission.ward.isnot(None))
            .order_by(Submission.ward.asc())
            .all()
            if w[0]
        ]

        registered_entity_options = vendor_options

        business_name_options = [
            b[0] for b in db.query(Submission.vendor_business_name)
            .distinct()
            .filter(Submission.vendor_business_name.isnot(None))
            .order_by(Submission.vendor_business_name.asc())
            .all()
            if b[0]
        ]

        years = [
            int(y[0]) for y in db.query(
                func.extract("year", Submission.timestamp).label("year")
            )
            .distinct()
            .order_by(desc("year"))
            .all()
            if y[0]
        ]

        vendor_id_options = [
            (
                v.id,
                f"{v.registered_entity_name or v.business_name or 'Vendor'} ({v.custom_id})"
            )
            for v in db.query(Vendor).order_by(Vendor.id.desc()).all()
        ]

        collector_id_options = [
            (
                c.id,
                f"{c.collector_name} ({c.custom_id})"
            )
            for c in db.query(Collector).order_by(Collector.id.desc()).all()
        ]

        class Pagination:
            def __init__(self, page, per_page, total):
                self.page = page
                self.per_page = per_page
                self.total = total
                self.pages = max(1, (total + per_page - 1) // per_page)
                self.has_prev = page > 1
                self.has_next = page < self.pages
                self.prev_num = page - 1 if page > 1 else None
                self.next_num = page + 1 if page < self.pages else None

            def iter_pages(self, left_edge=2, left_current=2, right_current=5, right_edge=2):
                last = 0
                for num in range(1, self.pages + 1):
                    if (
                        num <= left_edge
                        or (num > self.page - left_current - 1 and num < self.page + right_current)
                        or num > self.pages - right_edge
                    ):
                        if last + 1 != num:
                            yield None
                        yield num
                        last = num

        pagination = Pagination(page, per_page, total_submissions)

    return render_template(
        "admin_reports.html",
        submissions=submissions,
        total_submissions=total_submissions,
        total_quantity=total_quantity,
        unique_collectors=unique_collectors,
        unique_vendors=unique_vendors,
        zone_stats=zone_stats,
        pagination=pagination,
        per_page=per_page,
        duration=duration,
        date_filter=date_filter,
        vendor_filter=vendor_filter,
        collector_filter=collector_filter,
        vendor_id_filter=vendor_id_filter,
        collector_id_filter=collector_id_filter,
        zone_filter=zone_filter,
        ward_filter=ward_filter,
        registered_entity_filter=registered_entity_filter,
        business_name_filter=business_name_filter,
        validation_status_filter=validation_status_filter,
        vendor_options=vendor_options,
        collector_options=collector_options,
        zone_options=zone_options,
        ward_options=ward_options,
        vendor_id_options=vendor_id_options,
        collector_id_options=collector_id_options,
        registered_entity_options=registered_entity_options,
        business_name_options=business_name_options,
        years=years,
        months=[],
        dates=[]
    )


@app.route("/admin/visualization_data")
def visualization_data():
    if "admin_id" not in session:
        return jsonify({"error": "Unauthorized"}), 401

    duration = request.args.get('duration', 'all')
    year_filter = request.args.get('year', '')
    month_filter = request.args.get('month', '')
    date_filter = request.args.get('date', '')
    vendor_filter = request.args.get('vendor', 'all')
    collector_filter = request.args.get('collector', 'all')
    vendor_id_filter = request.args.get('vendor_id', 'all')
    collector_id_filter = request.args.get('collector_id', 'all')
    zone_filter = request.args.get('zone', 'all')
    ward_filter = request.args.get('ward', 'all')
    waste_type_filter = request.args.get('waste_type', 'all')

    with SessionLocal() as db:
        query = apply_submission_report_filters(db.query(Submission))
        submissions = query.all()

        collector_data = {}

        for submission in submissions:
            collector_name = submission.collector_name or 'Unknown'

            if collector_name not in collector_data:
                collector_data[collector_name] = {
                    'collector_name': collector_name,
                    'dry_waste': 0.0,
                    'wet_waste': 0.0,
                    'total_waste': 0.0
                }

            weights = get_effective_waste_weights(submission)

            collector_data[collector_name]['dry_waste'] += weights["dry"]
            collector_data[collector_name]['wet_waste'] += weights["wet"]
            collector_data[collector_name]['total_waste'] += weights["total"]

        collectors = list(collector_data.values())
        collectors.sort(key=lambda x: x['total_waste'], reverse=True)

        return jsonify({
            'collectors': collectors,
            'total_submissions': len(submissions),
            'filters_applied': {
                'duration': duration,
                'year': year_filter,
                'month': month_filter,
                'date': date_filter,
                'vendor': vendor_filter,
                'collector': collector_filter,
                'vendor_id': vendor_id_filter,
                'collector_id': collector_id_filter,
                'zone': zone_filter,
                'ward': ward_filter,
                'waste_type': waste_type_filter
            }
        })

@app.route("/admin/download_excel")
def download_excel_reports():
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))
    excel_file = os.path.join(os.path.dirname(__file__), "submissions.xlsx")
    if not os.path.exists(excel_file):
        flash("No Excel file available. Submissions will be created when collectors submit data.", "warning")
        return redirect(url_for("admin_reports"))
    return send_file(excel_file, as_attachment=True, download_name=f"waste_collection_reports_{datetime.now(IST).strftime('%Y%m%d_%H%M%S')}.xlsx")

@app.route('/static/<path:filename>')
def static_files(filename):
    return send_from_directory('static', filename)

@app.errorhandler(404)
def not_found_error(error):
    return '''
    <!DOCTYPE html>
    <html>
    <head>
        <title>404 - Page Not Found</title>
        <style>
            body { font-family: Arial, sans-serif; text-align: center; padding: 50px; }
            h1 { color: #e74c3c; }
            a { color: #3498db; text-decoration: none; }
        </style>
    </head>
    <body>
        <h1>404 - Page Not Found</h1>
        <p>The page you are looking for does not exist.</p>
        <a href="/">Go to Home</a>
    </body>
    </html>
    ''', 404

@app.errorhandler(500)
def internal_error(error):
    """Handle 500 errors gracefully"""
    print(f"❌ 500 Error: {error}")
    import traceback
    traceback.print_exc()
    return render_template("500.html"), 500

@app.route("/admin/vehicle_management")
def vehicle_management():
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))
    try:
        with SessionLocal() as db:  # CHANGED
            vehicles = db.query(VehicleDetails).all() or []
            gps_data = db.query(GPSTracking).all() or []
            summaries = db.query(VehicleDistanceSummary).all() or []
            # Format vehicles for JavaScript compatibility
            vehicles_data = [{"id": v.id, "vehicle_number": v.vehicle_number, "custom_vehicle_id": getattr(v, 'custom_vehicle_id', 'N/A')} for v in vehicles]
            return render_template("vehicle_management.html", vehicles=vehicles_data, gps_data=gps_data, summaries=summaries)
    except Exception as e:
        flash(f"Error loading vehicle management: {str(e)}", "error")
        return render_template("vehicle_management.html", vehicles=[], gps_data=[], summaries=[])

# API Route for GPS Updates
@app.route("/update_gps_data", methods=["POST"])
def update_gps_data():
    # if "admin_id" not in session:
    #     return jsonify({"success": False, "message": "Unauthorized"}), 401
    vehicle_number = request.form.get("vehicle_number")
    latitude = request.form.get("latitude")
    longitude = request.form.get("longitude")
    speed = request.form.get("speed")
    direction = request.form.get("direction")
    satellite_count = request.form.get("satellite_count")
    fix_status = request.form.get("fix_status")
    with SessionLocal() as db:  # CHANGED
        try:
            new_gps = GPSTracking(
                vehicle_number=vehicle_number,
                latitude=float(latitude) if latitude else None,
                longitude=float(longitude) if longitude else None,
                speed=float(speed) if speed else None,
                direction=direction,
                satellite_count=int(satellite_count) if satellite_count else None,
                fix_status=fix_status
            )
            db.add(new_gps)
            db.commit()
            calculate_and_update_distance(vehicle_number)
            flash("GPS data updated successfully", "success")
            return jsonify({"success": True})
        except Exception as e:
            db.rollback()
            return jsonify({"success": False, "message": str(e)})

@app.route("/add_vehicle", methods=["POST"])
def add_vehicle():
    if "admin_id" not in session:
        return jsonify({"success": False, "message": "Unauthorized"}), 401
    vehicle_number = request.form.get("vehicle_number")
    with SessionLocal() as db:  # CHANGED
        try:
            # Attempt to get a custom id from models; if it's numeric or missing prefix, format to NMFVECH0001 style
            raw_custom = generate_vehicle_custom_id()
            try:
                num = int(raw_custom)
                custom_id = f"NMFVECH{num:04d}"
            except Exception:
                custom_id = str(raw_custom) if raw_custom else None
                # If returned id is numeric string, still format
                if custom_id and custom_id.isdigit():
                    custom_id = f"NMFVECH{int(custom_id):04d}"
                # If custom_id doesn't start with prefix and is short numeric, try to coerce
                if custom_id and not custom_id.upper().startswith("NMFVECH") and custom_id.isdigit():
                    custom_id = f"NMFVECH{int(custom_id):04d}"

            new_vehicle = VehicleDetails(
                vehicle_number=vehicle_number,
                custom_vehicle_id=custom_id
            )
            db.add(new_vehicle)
            db.commit()
            flash("Vehicle added successfully", "success")
            return jsonify({"success": True})
        except IntegrityError:
            db.rollback()
            return jsonify({"success": False, "message": "Vehicle with this number already exists"})
        except Exception as e:
            db.rollback()
            return jsonify({"success": False, "message": str(e)})
@app.route("/update_vehicle", methods=["POST"])
def update_vehicle():
    if "admin_id" not in session:
        return jsonify({"success": False, "message": "Unauthorized"}), 401
    vehicle_id = request.form.get("id")
    vehicle_number = request.form.get("vehicle_number")
    with SessionLocal() as db:  # CHANGED
        vehicle = db.query(VehicleDetails).get(vehicle_id)
        if vehicle:
            vehicle.vehicle_number = vehicle_number
            db.commit()
            flash("Vehicle updated successfully", "success")
            return jsonify({"success": True})
        return jsonify({"success": False, "message": "Vehicle not found"})

@app.route("/delete_vehicle", methods=["POST"])
def delete_vehicle():
    if "admin_id" not in session:
        return jsonify({"success": False, "message": "Unauthorized"}), 401
    vehicle_id = request.form.get("id")
    with SessionLocal() as db:  # CHANGED
        vehicle = db.query(VehicleDetails).get(vehicle_id)
        if vehicle:
            db.delete(vehicle)
            db.commit()
            flash("Vehicle deleted successfully", "success")
            return jsonify({"success": True})
        return jsonify({"success": False, "message": "Vehicle not found"})



@app.route("/distance_summary")
def distance_summary():
    if "admin_id" not in session:
        return jsonify({"error": "Unauthorized"}), 401
    with SessionLocal() as db:  # CHANGED
        summaries = db.query(VehicleDistanceSummary).all()
        data = [
            {
                "vehicle_number": summary.vehicle_number,
                "period": summary.period,
                "total_distance_km": summary.total_distance_km,
                "start_date": summary.start_date.isoformat() if summary.start_date else None,
                "end_date": summary.end_date.isoformat() if summary.end_date else None
            }
            for summary in summaries
        ]
    return jsonify(data)

@app.route("/update_distance_summary", methods=["POST"])
def update_distance_summary():
    if "admin_id" not in session:
        return jsonify({"success": False, "message": "Unauthorized"}), 401
    vehicle_number = request.form.get("vehicle_number")
    period = request.form.get("period")
    start_date = request.form.get("start_date")
    end_date = request.form.get("end_date")
    total_distance_km = request.form.get("total_distance_km")
    with SessionLocal() as db:  # CHANGED
        try:
            new_summary = VehicleDistanceSummary(
                vehicle_number=vehicle_number,
                period=period,
                start_date=datetime.strptime(start_date, '%Y-%m-%d').date() if start_date else None,
                end_date=datetime.strptime(end_date, '%Y-%m-%d').date() if end_date else None,
                total_distance_km=float(total_distance_km) if total_distance_km else None
            )
            db.add(new_summary)
            db.commit()
            flash("Distance summary updated successfully", "success")
            return jsonify({"success": True})
        except Exception as e:
            db.rollback()
            return jsonify({"success": False, "message": str(e)})

@app.route("/api/search_vehicles")
def api_search_vehicles():
    if "admin_id" not in session:
        return jsonify({"error": "Unauthorized"}), 401
    q = (request.args.get("q") or "").strip()
    with SessionLocal() as db:  # CHANGED
        if not q:
            vehicles = db.query(VehicleDetails).all()
        else:
            vehicles = []
            try:
                vid = int(q)
                v = db.query(VehicleDetails).get(vid)
                if v:
                    vehicles.append(v)
            except Exception:
                pass
            text_matches = db.query(VehicleDetails).filter(
                (VehicleDetails.vehicle_number.ilike(f"%{q}%")) |
                (VehicleDetails.custom_vehicle_id.ilike(f"%{q}%"))
            ).all()
            for v in text_matches:
                if v not in vehicles:
                    vehicles.append(v)

        data = [{"id": v.id, "vehicle_number": v.vehicle_number, "custom_vehicle_id": getattr(v, "custom_vehicle_id", None)} for v in vehicles]
    return jsonify(data)

@app.route("/api/vehicles")
def api_vehicles():
    if "admin_id" not in session:
        return jsonify({"error": "Unauthorized"}), 401
    with SessionLocal() as db:  # CHANGED
        vehicles = db.query(VehicleDetails).all()
        data = []
        for v in vehicles:
            custom = getattr(v, "custom_vehicle_id", None)
            try:
                if custom and str(custom).isdigit():
                    custom = f"NMFVECH{int(custom):04d}"
            except Exception:
                pass
            data.append({
                "id": v.id,
                "vehicle_number": v.vehicle_number,
                "custom_vehicle_id": custom
            })
    return jsonify(data)

@app.route("/admin/import_gps", methods=["POST"])
def import_gps():
    """
    Accepts a JSON array of GPS records and inserts them into the gps_tracking table.
    Expected payload: [{ "vehicle_number": "...", "latitude": 12.34, "longitude": 56.78,
                         "speed": 10.5, "direction": "N", "satellite_count": 8,
                         "fix_status": "3D", "timestamp": "2025-10-21T12:34:56" }, ...]
    Requires admin session.
    """
    if "admin_id" not in session:
        return jsonify({"success": False, "message": "Unauthorized"}), 401

    data = request.get_json()
    if not data or not isinstance(data, list):
        return jsonify({"success": False, "message": "JSON array expected"}), 400

    inserted = 0
    with SessionLocal() as db:  # CHANGED
        try:
            for item in data:
                vehicle_number = item.get("vehicle_number")
                try:
                    lat = float(item.get("latitude")) if item.get("latitude") is not None else None
                except Exception:
                    lat = None
                try:
                    lon = float(item.get("longitude")) if item.get("longitude") is not None else None
                except Exception:
                    lon = None
                try:
                    speed = float(item.get("speed")) if item.get("speed") is not None else None
                except Exception:
                    speed = None
                direction = item.get("direction")
                try:
                    sat = int(item.get("satellite_count")) if item.get("satellite_count") is not None else None
                except Exception:
                    sat = None
                fix_status = item.get("fix_status")
                ts = item.get("timestamp")
                if ts:
                    try:
                        ts_parsed = datetime.fromisoformat(ts)
                    except Exception:
                        try:
                            ts_parsed = datetime.fromtimestamp(float(ts))
                        except Exception:
                            ts_parsed = datetime.now(IST)
                else:
                    ts_parsed = datetime.now(IST)

                gps_row = GPSTracking(
                    vehicle_number=vehicle_number,
                    latitude=lat,
                    longitude=lon,
                    speed=speed,
                    direction=direction,
                    satellite_count=sat,
                    fix_status=fix_status,
                    timestamp=ts_parsed
                )
                db.add(gps_row)
                inserted += 1
            db.commit()
            calculate_and_update_distance(vehicle_number)  # Update distance for the last vehicle
            return jsonify({"success": True, "inserted": inserted})
        except Exception as e:
            db.rollback()
            return jsonify({"success": False, "message": str(e)}), 500


GPS_API_KEY = os.getenv("GPS_API_KEY")

def _validate_api_key(req):
    if not GPS_API_KEY:
        print("❌ GPS_API_KEY is missing in .env")
        return False

    auth = req.headers.get("Authorization", "")

    if auth.startswith("Bearer "):
        key = auth.split(" ", 1)[1].strip()
    else:
        key = (
            req.headers.get("X-API-KEY")
            or req.headers.get("X-API-Key")
            or req.args.get("api_key")
        )

    if not key:
        return False

    return key == GPS_API_KEY

@app.route("/api/update_gps", methods=["POST"])
def api_update_gps():
    """
    Accepts GPS updates from devices using an API key (no admin session required).
    Headers: Authorization: Bearer <API_KEY> or X-API-KEY: <API_KEY> or ?api_key=<API_KEY>
    Payload (form or JSON): vehicle_number, latitude, longitude, speed, direction, satellite_count, fix_status, timestamp (ISO)
    """
    if not _validate_api_key(request):
        return jsonify({"success": False, "message": "Unauthorized: invalid API key"}), 401

    payload = request.get_json() if request.is_json else request.form.to_dict()
    vehicle_number = payload.get("vehicle_number")
    try:
        lat = float(payload.get("latitude")) if payload.get("latitude") else None
        lon = float(payload.get("longitude")) if payload.get("longitude") else None
        speed = float(payload.get("speed")) if payload.get("speed") else None
    except ValueError:
        return jsonify({"success": False, "message": "Invalid coordinates or speed"}), 400
    direction = payload.get("direction")
    sat = int(payload.get("satellite_count")) if payload.get("satellite_count") else None
    fix_status = payload.get("fix_status")
    ts = payload.get("timestamp")
    ts_parsed = datetime.fromisoformat(ts) if ts else datetime.now(IST)

    with SessionLocal() as db:  # CHANGED
        try:
            gps = GPSTracking(
                vehicle_number=vehicle_number,
                latitude=lat,
                longitude=lon,
                speed=speed,
                direction=direction,
                satellite_count=sat,
                fix_status=fix_status,
                timestamp=ts_parsed
            )
            db.add(gps)
            db.commit()
            calculate_and_update_distance(vehicle_number)
            return jsonify({"success": True, "message": "GPS saved"}), 201
        except Exception as e:
            db.rollback()
            return jsonify({"success": False, "message": str(e)}), 500
@app.route("/gps-data")
def gps_data():
    if "admin_id" not in session:
        return jsonify({"error": "Unauthorized"}), 401
    with SessionLocal() as db:  # CHANGED
        gps_records = db.query(GPSTracking).all()
        data = [
            {
                "vehicle_number": record.vehicle_number,
                "latitude": record.latitude,
                "longitude": record.longitude,
                "timestamp": record.timestamp.isoformat() if record.timestamp else None,
                "speed": record.speed,
                "direction": record.direction,
                "satellite_count": record.satellite_count,
                "fix_status": record.fix_status
            }
            for record in gps_records
            if record.latitude is not None and record.longitude is not None
        ]
    return jsonify(data)
# ✅ ADD THIS WHOLE BLOCK - Before request handler
@app.before_request
def before_request():
    if "admin_id" in session or "collector_id" in session:
        try:
            from database import SessionLocal  # CHANGED
            from sqlalchemy import text
            with SessionLocal() as db:  # CHANGED
                db.execute(text("SELECT 1")).scalar()
        except Exception as e:
            print(f"⚠️ Database connection lost: {e}")
            session.clear()



@app.teardown_appcontext
def shutdown_session(exception=None):
    """Close database session after each request"""
    from database import SessionLocal
    if hasattr(SessionLocal, 'remove'):
        SessionLocal.remove()

@app.route("/admin/reset_db_connections")
def reset_db_connections():
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))

    from database import engine
    engine.dispose()
    return "Connection pool cleared. New connections will use updated schema."

@app.route("/admin/download_photos_zip")
def download_photos_zip():
    """Download filtered collection photos as compressed ZIP"""
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))

    import os
    import re
    import uuid
    import zipfile
    import traceback
    from io import BytesIO
    from PIL import Image

    # =========================
    # READ FILTER VALUES
    # =========================
    year = request.args.get("year", "").strip()
    month = request.args.get("month", "").strip()
    date = request.args.get("date", "").strip()
    start_date = request.args.get("start_date", "").strip()
    end_date = request.args.get("end_date", "").strip()

    vendor_id = request.args.get("vendor_id", "all").strip()
    collector_id = request.args.get("collector_id", "all").strip()
    registered_entity = request.args.get("registered_entity", "all").strip()
    business_name = request.args.get("business_name", "all").strip()
    zone = request.args.get("zone", "all").strip()
    ward = request.args.get("ward", "all").strip()
    waste_type = request.args.get("waste_type", "all").strip()

    naming = request.args.get("naming", "original").strip()

    try:
        quality = int(request.args.get("quality", 75))
    except Exception:
        quality = 75

    quality = max(30, min(95, quality))

    def is_selected(value):
        return value not in ("", "all", None)

    def safe_name(value):
        value = str(value or "").strip()
        value = value.replace("\\", "/")
        value = value.split("/")[-1]
        value = re.sub(r"[^\w.\-]+", "_", value)
        value = value.strip("_")
        return value or "file"

    def clean_image_name(value):
        value = str(value or "").strip()
        value = value.replace("\\", "/")
        value = value.replace("/uploads/", "")
        value = value.replace("uploads/", "")
        return os.path.basename(value)

    def find_image_file(filename):
        clean_filename = clean_image_name(filename)

        upload_folder = app.config.get("UPLOAD_FOLDER", "uploads")
        upload_folder_abs = os.path.abspath(upload_folder)

        possible_paths = [
            os.path.join(upload_folder_abs, clean_filename),
            os.path.join(os.getcwd(), "uploads", clean_filename),
            os.path.abspath(os.path.join("uploads", clean_filename)),
        ]

        for path in possible_paths:
            if os.path.exists(path) and os.path.isfile(path):
                return path, clean_filename

        return None, clean_filename

    def photo_matches_waste_filter(submission, filename):
        if waste_type in ("", "all", "Both"):
            return True

        filename_lower = filename.lower()
        submission_type = (submission.type_of_waste or "").lower()

        if waste_type == "Dry Waste":
            if "wet" in filename_lower:
                return False
            if submission_type == "wet waste":
                return False
            return True

        if waste_type == "Wet Waste":
            if "dry" in filename_lower:
                return False
            if submission_type == "dry waste":
                return False
            return True

        return True

    try:
        with SessionLocal() as db:
            query = db.query(Submission)

            # =========================
            # DATE FILTERS
            # =========================
            if date:
                try:
                    d = datetime.strptime(date, "%Y-%m-%d").date()
                    start = datetime.combine(d, datetime.min.time())
                    end = datetime.combine(d, datetime.max.time())
                    query = query.filter(Submission.timestamp >= start, Submission.timestamp <= end)
                    print(f"✅ ZIP date filter applied: {date}")
                except Exception as e:
                    print(f"⚠️ ZIP date filter error: {e}")

            elif start_date and end_date:
                try:
                    start = datetime.strptime(start_date, "%Y-%m-%d")
                    end = datetime.strptime(end_date, "%Y-%m-%d") + timedelta(days=1) - timedelta(seconds=1)
                    query = query.filter(Submission.timestamp >= start, Submission.timestamp <= end)
                    print(f"✅ ZIP date range filter applied: {start_date} to {end_date}")
                except Exception as e:
                    print(f"⚠️ ZIP date range error: {e}")

            elif year and month:
                try:
                    y = int(year)
                    m = int(month)
                    start = datetime(y, m, 1)

                    if m == 12:
                        end = datetime(y + 1, 1, 1) - timedelta(seconds=1)
                    else:
                        end = datetime(y, m + 1, 1) - timedelta(seconds=1)

                    query = query.filter(Submission.timestamp >= start, Submission.timestamp <= end)
                    print(f"✅ ZIP year-month filter applied: {year}-{month}")
                except Exception as e:
                    print(f"⚠️ ZIP month filter error: {e}")

            elif year:
                try:
                    y = int(year)
                    start = datetime(y, 1, 1)
                    end = datetime(y + 1, 1, 1) - timedelta(seconds=1)
                    query = query.filter(Submission.timestamp >= start, Submission.timestamp <= end)
                    print(f"✅ ZIP year filter applied: {year}")
                except Exception as e:
                    print(f"⚠️ ZIP year filter error: {e}")

            # =========================
            # OTHER FILTERS
            # =========================
            if is_selected(vendor_id):
                try:
                    query = query.filter(Submission.vendor_id == int(vendor_id))
                    print(f"✅ ZIP vendor filter applied: {vendor_id}")
                except Exception as e:
                    print(f"⚠️ ZIP vendor filter error: {e}")

            if is_selected(collector_id):
                try:
                    query = query.filter(Submission.collector_id == int(collector_id))
                    print(f"✅ ZIP collector filter applied: {collector_id}")
                except Exception as e:
                    print(f"⚠️ ZIP collector filter error: {e}")

            if is_selected(zone):
                query = query.filter(Submission.zone == zone)
                print(f"✅ ZIP zone filter applied: {zone}")

            if is_selected(ward):
                query = query.filter(Submission.ward == ward)
                print(f"✅ ZIP ward filter applied: {ward}")

            if is_selected(registered_entity):
                query = query.filter(Submission.registered_entity_name.ilike(f"%{registered_entity}%"))
                print(f"✅ ZIP registered entity filter applied: {registered_entity}")

            if is_selected(business_name):
                query = query.filter(Submission.vendor_business_name.ilike(f"%{business_name}%"))
                print(f"✅ ZIP business name filter applied: {business_name}")

            # Do not tightly filter Both here. We filter actual photo files below.
            if waste_type == "Dry Waste":
                query = query.filter(Submission.type_of_waste.in_(["Dry Waste", "Both"]))
                print("✅ ZIP waste filter applied: Dry Waste")

            elif waste_type == "Wet Waste":
                query = query.filter(Submission.type_of_waste.in_(["Wet Waste", "Both"]))
                print("✅ ZIP waste filter applied: Wet Waste")

            elif waste_type == "Both":
                query = query.filter(Submission.type_of_waste.in_(["Dry Waste", "Wet Waste", "Both"]))
                print("✅ ZIP waste filter applied: Both")

            submissions = query.order_by(Submission.timestamp.desc()).all()
            print(f"📸 ZIP matching submissions: {len(submissions)}")

            photos_to_zip = []

            for submission in submissions:
                raw_paths = []

                if submission.multiple_image_paths and submission.multiple_image_paths.strip():
                    raw_paths.extend([
                        img.strip()
                        for img in submission.multiple_image_paths.split(",")
                        if img.strip()
                    ])

                elif submission.image_path and submission.image_path.strip():
                    raw_paths.append(submission.image_path.strip())

                used_for_submission = set()

                for raw_path in raw_paths:
                    full_path, clean_filename = find_image_file(raw_path)

                    if clean_filename in used_for_submission:
                        continue

                    used_for_submission.add(clean_filename)

                    if not full_path:
                        print(f"⚠️ ZIP image missing: {raw_path}")
                        continue

                    if not photo_matches_waste_filter(submission, clean_filename):
                        print(f"⏭️ ZIP skipped by waste filter: {clean_filename}")
                        continue

                    photos_to_zip.append({
                        "submission": submission,
                        "full_path": full_path,
                        "clean_filename": clean_filename,
                    })

            if not photos_to_zip:
                flash("No photos found for the selected filters. Please try different filter criteria.", "warning")
                return redirect(url_for("admin_reports"))

            # =========================
            # CREATE ZIP ON SERVER DISK
            # More stable than BytesIO for browser download
            # =========================
            temp_dir = os.path.join(os.getcwd(), "tmp_downloads")
            os.makedirs(temp_dir, exist_ok=True)

            temp_zip_path = os.path.join(temp_dir, f"photos_{uuid.uuid4().hex}.zip")

            used_zip_names = set()
            photo_count = 0
            total_size = 0

            with zipfile.ZipFile(temp_zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
                for index, item in enumerate(photos_to_zip, start=1):
                    submission = item["submission"]
                    full_path = item["full_path"]
                    clean_filename = item["clean_filename"]

                    try:
                        ext = os.path.splitext(clean_filename)[1].lower()
                        if ext not in [".jpg", ".jpeg", ".png"]:
                            ext = ".jpg"

                        if naming == "sequential":
                            zip_filename = f"Photo_{index:03d}.jpg"

                        elif naming == "with_details":
                            collector_name = safe_name(submission.collector_name or "Collector")
                            vendor_name = safe_name(submission.registered_entity_name or "Vendor")

                            filename_lower = clean_filename.lower()
                            if "dry" in filename_lower:
                                waste_short = "Dry"
                            elif "wet" in filename_lower:
                                waste_short = "Wet"
                            else:
                                waste_short = safe_name(submission.type_of_waste or "Waste")

                            if submission.timestamp:
                                date_part = submission.timestamp.strftime("%d-%b-%Y_%H-%M-%S")
                            else:
                                date_part = "NoDate"

                            zip_filename = f"Sub{submission.id}_{collector_name}_{vendor_name}_{waste_short}_{date_part}_{index:03d}.jpg"

                        else:
                            zip_filename = f"Sub{submission.id}_{safe_name(clean_filename)}"

                        zip_filename = safe_name(zip_filename)

                        # avoid duplicate names inside ZIP
                        base, extension = os.path.splitext(zip_filename)
                        if not extension:
                            extension = ".jpg"

                        final_zip_filename = zip_filename
                        duplicate_counter = 1

                        while final_zip_filename in used_zip_names:
                            final_zip_filename = f"{base}_{duplicate_counter}{extension}"
                            duplicate_counter += 1

                        used_zip_names.add(final_zip_filename)

                        # Compress image
                        try:
                            img = Image.open(full_path)

                            if img.mode != "RGB":
                                img = img.convert("RGB")

                            img.thumbnail((1600, 1600))

                            img_bytes = BytesIO()
                            img.save(img_bytes, format="JPEG", quality=quality, optimize=True)
                            img_data = img_bytes.getvalue()

                            if not final_zip_filename.lower().endswith(".jpg"):
                                final_zip_filename = os.path.splitext(final_zip_filename)[0] + ".jpg"

                            zf.writestr(final_zip_filename, img_data)
                            total_size += len(img_data)

                        except Exception as img_error:
                            print(f"⚠️ Image compression failed, adding original: {clean_filename} | {img_error}")
                            zf.write(full_path, final_zip_filename)
                            total_size += os.path.getsize(full_path)

                        photo_count += 1
                        print(f"✅ ZIP added: {final_zip_filename}")

                    except Exception as photo_error:
                        print(f"❌ ZIP photo error for {clean_filename}: {photo_error}")
                        traceback.print_exc()
                        continue

            if photo_count == 0 or not os.path.exists(temp_zip_path) or os.path.getsize(temp_zip_path) == 0:
                flash("ZIP could not be created. Please try again.", "error")
                return redirect(url_for("admin_reports"))

            # =========================
            # DOWNLOAD NAME
            # =========================
            filter_parts = []

            if date:
                filter_parts.append(date)
            elif start_date and end_date:
                filter_parts.append(f"{start_date}_to_{end_date}")
            elif year and month:
                filter_parts.append(f"{year}-{month}")
            elif year:
                filter_parts.append(year)

            if is_selected(vendor_id):
                filter_parts.append(f"Vendor{vendor_id}")

            if is_selected(collector_id):
                filter_parts.append(f"Collector{collector_id}")

            if is_selected(zone):
                filter_parts.append(f"Zone_{zone}")

            if is_selected(ward):
                filter_parts.append(f"Ward_{ward}")

            if is_selected(waste_type):
                filter_parts.append(waste_type.replace(" ", "_"))

            filter_text = "_".join(filter_parts) if filter_parts else "All"
            filter_text = safe_name(filter_text)

            download_name = f"Photos_{filter_text}_{photo_count}images_{max(1, total_size // 1024)}KB.zip"

            print(f"✅ ZIP ready: {download_name}")
            print(f"✅ ZIP path: {temp_zip_path}")
            print(f"✅ ZIP size: {os.path.getsize(temp_zip_path)} bytes")

            response = send_file(
                temp_zip_path,
                mimetype="application/zip",
                as_attachment=True,
                download_name=download_name,
                conditional=False,
                max_age=0
            )

            response.headers["Cache-Control"] = "no-store"
            response.headers["X-Content-Type-Options"] = "nosniff"

            # Delete temp ZIP after response is closed
            @response.call_on_close
            def cleanup_zip():
                try:
                    if os.path.exists(temp_zip_path):
                        os.remove(temp_zip_path)
                        print(f"🧹 Deleted temp ZIP: {temp_zip_path}")
                except Exception as cleanup_error:
                    print(f"⚠️ Could not delete temp ZIP: {cleanup_error}")

            return response

    except Exception as e:
        print(f"❌ ZIP download route error: {e}")
        traceback.print_exc()
        flash(f"Error creating ZIP: {str(e)}", "error")
        return redirect(url_for("admin_reports"))
    
    from PIL import Image, ImageDraw, ImageFont
    import zipfile
    from io import BytesIO
    import urllib.parse
    import textwrap
    import re
    
    # Get all filter parameters
    year = request.args.get('year', '')
    month = request.args.get('month', '')
    date = request.args.get('date', '')
    start_date = request.args.get('start_date', '')
    end_date = request.args.get('end_date', '')
    vendor_id = request.args.get('vendor_id', 'all')
    collector_id = request.args.get('collector_id', 'all')
    zone = request.args.get('zone', 'all')
    ward = request.args.get('ward', 'all')
    waste_type = request.args.get('waste_type', 'all')
    quality = int(request.args.get('quality', 75))
    naming = request.args.get('naming', 'original')
    registered_entity = request.args.get('registered_entity', 'all')
    business_name = request.args.get('business_name', 'all')
    
    with SessionLocal() as db:
        # Build query
        query = db.query(Submission)
        
        # Apply time filters
        if date:
            try:
                d = datetime.strptime(date, '%Y-%m-%d').date()
                start = datetime.combine(d, datetime.min.time())
                end = datetime.combine(d, datetime.max.time())
                query = query.filter(Submission.timestamp >= start, Submission.timestamp <= end)
            except:
                pass
        elif year and month:
            try:
                start_dt = datetime(int(year), int(month), 1)
                if month == '12':
                    end_dt = datetime(int(year) + 1, 1, 1) - timedelta(seconds=1)
                else:
                    end_dt = datetime(int(year), int(month) + 1, 1) - timedelta(seconds=1)
                query = query.filter(Submission.timestamp >= start_dt, Submission.timestamp <= end_dt)
            except:
                pass
        elif year:
            try:
                start_dt = datetime(int(year), 1, 1)
                end_dt = datetime(int(year) + 1, 1, 1) - timedelta(seconds=1)
                query = query.filter(Submission.timestamp >= start_dt, Submission.timestamp <= end_dt)
            except:
                pass
        elif start_date and end_date:
            try:
                start = datetime.strptime(start_date, '%Y-%m-%d')
                end = datetime.strptime(end_date, '%Y-%m-%d') + timedelta(days=1) - timedelta(seconds=1)
                query = query.filter(Submission.timestamp >= start, Submission.timestamp <= end)
            except:
                pass
        
        # Apply other filters
        if vendor_id != 'all':
            try:
                query = query.filter(Submission.vendor_id == int(vendor_id))
            except:
                pass
        if collector_id != 'all':
            try:
                query = query.filter(Submission.collector_id == int(collector_id))
            except:
                pass
        if zone != 'all':
            query = query.filter(Submission.zone == zone)
        if ward != 'all':
            query = query.filter(Submission.ward == ward)
        if waste_type != 'all':
            if waste_type == 'Both':
                query = query.filter(Submission.type_of_waste.in_(['Dry Waste', 'Wet Waste']))
            else:
                query = query.filter(Submission.type_of_waste == waste_type)
        if registered_entity != 'all':
            query = query.filter(Submission.registered_entity_name == registered_entity)
        if business_name != 'all':
            query = query.filter(Submission.vendor_business_name == business_name)
        
        submissions = query.all()
        
        # ========== ADD THIS CHECK - PREVENT EMPTY ZIP ==========
        # First, check if there are any actual photos matching the filters
        has_any_photo = False
        photo_paths_to_process = []
        
        for submission in submissions:
            image_paths = []
            if submission.multiple_image_paths:
                image_paths = [img.strip() for img in submission.multiple_image_paths.split(',') if img.strip()]
            elif submission.image_path:
                image_paths = [submission.image_path]
            
            for img_path in image_paths:
                clean_filename = os.path.basename(img_path.replace('\\', '/'))
                full_path = os.path.join(app.config['UPLOAD_FOLDER'], clean_filename)
                if os.path.exists(full_path):
                    has_any_photo = True
                    photo_paths_to_process.append({
                        'submission': submission,
                        'img_path': img_path,
                        'full_path': full_path,
                        'clean_filename': clean_filename
                    })
        
        # If no photos found, show message and redirect
        if not has_any_photo:
            # Build filter description for the message
            filter_desc = []
            if vendor_id != 'all':
                filter_desc.append(f"Vendor ID: {vendor_id}")
            if collector_id != 'all':
                filter_desc.append(f"Collector ID: {collector_id}")
            if zone != 'all':
                filter_desc.append(f"Zone: {zone}")
            if ward != 'all':
                filter_desc.append(f"Ward: {ward}")
            if waste_type != 'all':
                filter_desc.append(f"Waste Type: {waste_type}")
            if registered_entity != 'all':
                filter_desc.append(f"Registered Entity: {registered_entity}")
            if business_name != 'all':
                filter_desc.append(f"Business Name: {business_name}")
            if date:
                filter_desc.append(f"Date: {date}")
            elif year and month:
                filter_desc.append(f"Month: {year}-{month}")
            elif year:
                filter_desc.append(f"Year: {year}")
            
            filter_text = ", ".join(filter_desc) if filter_desc else "selected filters"
            flash(f"No photos found for {filter_text}. Please try different filter criteria.", "warning")
            return redirect(url_for("admin_reports"))
        # ========== END OF CHECK ==========
        
        # Create ZIP file in memory
        memory_file = BytesIO()
        photo_count = 0
        total_size = 0
        
        with zipfile.ZipFile(memory_file, 'w', zipfile.ZIP_DEFLATED) as zf:
            # Use the pre-filtered photo paths to avoid re-checking
            for photo_data in photo_paths_to_process:
                submission = photo_data['submission']
                img_path = photo_data['img_path']
                full_path = photo_data['full_path']
                clean_filename = photo_data['clean_filename']
                
                try:
                    # Get vendor and collector details
                    vendor = db.query(Vendor).get(submission.vendor_id) if submission.vendor_id else None
                    collector = db.query(Collector).get(submission.collector_id) if submission.collector_id else None
                    
                    # ============================================
                    # STEP 1: ADD DETAILS OVERLAY TO IMAGE
                    # ============================================
                    # Open the image
                    img = Image.open(full_path)
                    
                    # Convert to RGB if necessary
                    if img.mode != 'RGB':
                        img = img.convert('RGB')
                    
                    draw = ImageDraw.Draw(img)
                    width, height = img.size
                    
                    # Calculate font sizes
                    base_font_size = max(20, int(width / 40))
                    large_font_size = base_font_size + 8
                    medium_font_size = base_font_size + 4
                    small_font_size = base_font_size
                    
                    # Try to use fonts
                    try:
                        font_large = ImageFont.truetype("arial.ttf", large_font_size)
                        font_medium = ImageFont.truetype("arial.ttf", medium_font_size)
                        font_small = ImageFont.truetype("arial.ttf", small_font_size)
                    except:
                        font_large = ImageFont.load_default()
                        font_medium = ImageFont.load_default()
                        font_small = ImageFont.load_default()
                    
                    # Create overlay (black background with transparency)
                    overlay_height = int(height * 0.32)
                    overlay = Image.new('RGBA', (width, overlay_height), (0, 0, 0, 210))
                    img.paste(overlay, (0, 0), overlay)
                    
                    y_position = 12
                    padding = 15
                    
                    # ===== LINE 1: Submission ID and Timestamp =====
                    submission_timestamp = submission.timestamp.strftime('%Y-%m-%d %H:%M') if submission.timestamp else 'N/A'
                    submission_text = f"#{submission.id} | {submission_timestamp}"
                    draw.text((padding, y_position), submission_text, fill='white', font=font_medium)
                    y_position += medium_font_size + 8
                    
                    # ===== LINE 2: Collector Info =====
                    collector_id_display = collector.custom_id if collector and collector.custom_id else f"C{submission.collector_id}"
                    collector_name = submission.collector_name or 'Collector'
                    collector_text = f"Collector: {collector_name} ({collector_id_display}) | Mob: {submission.collector_mobile or 'N/A'}"
                    draw.text((padding, y_position), collector_text, fill='white', font=font_medium)
                    y_position += medium_font_size + 8
                    
                    # ===== LINE 3: Vendor Info =====
                    vendor_id_display = vendor.custom_id if vendor and vendor.custom_id else f"V{submission.vendor_id}"
                    vendor_name = submission.registered_entity_name or 'Vendor'
                    vendor_text = f"Vendor: {vendor_name} ({vendor_id_display}) | Ph: {submission.vendor_phone or 'N/A'}"
                    draw.text((padding, y_position), vendor_text, fill='white', font=font_medium)
                    y_position += medium_font_size + 12
                    
                    # ===== LINE 4: Waste Type and Weight =====
                    waste_type_display = "Collection"
                    waste_color = '#4ade80'
                    individual_weight = 0
                    
                    # Extract from filename
                    weight_match = re.search(r'(\d+(?:\.\d+)?)kg', clean_filename, re.IGNORECASE)
                    if weight_match:
                        individual_weight = float(weight_match.group(1))
                    
                    if 'dry' in clean_filename.lower():
                        waste_type_display = "Dry Waste"
                        waste_color = '#4ade80'
                    elif 'wet' in clean_filename.lower():
                        waste_type_display = "Wet Waste"
                        waste_color = '#60a5fa'
                    
                    if individual_weight > 0:
                        waste_text = f"{waste_type_display} | {individual_weight:.1f} KG"
                    else:
                        waste_text = f"{waste_type_display} | {submission.quantity_kg or 0} KG"
                    
                    draw.text((padding, y_position), waste_text, fill=waste_color, font=font_large)
                    y_position += large_font_size + 8
                    
                    # ===== LINE 5: Location Address =====
                    if submission.location:
                        chars_per_line = int(width / (small_font_size * 0.65))
                        wrapped_address = textwrap.fill(submission.location, width=chars_per_line)
                        draw.text((padding, y_position), wrapped_address, fill='#dddddd', font=font_small)
                        y_position += (len(wrapped_address.split('\n')) * small_font_size) + 5
                    
                    # ===== LINE 6: Coordinates =====
                    if submission.geo_lat and submission.geo_lon:
                        coord_text = f"📍 Lat: {submission.geo_lat}° | Lon: {submission.geo_lon}°"
                        draw.text((padding, y_position), coord_text, fill='#aaaaaa', font=font_small)
                    
                    print(f"✅ Added overlay to {clean_filename}")
                    
                    # ============================================
                    # STEP 2: CREATE FILENAME WITH COLLECTOR NAME & VENDOR NAME
                    # ============================================
                    collector_name_clean = collector_name.replace(' ', '_')
                    vendor_name_clean = vendor_name.replace(' ', '_')
                    collector_id_val = collector_id_display
                    vendor_id_val = vendor_id_display
                    
                    # Waste type short code
                    if waste_type_display == "Dry Waste":
                        waste_short = "Dry"
                    elif waste_type_display == "Wet Waste":
                        waste_short = "Wet"
                    else:
                        waste_short = "Col"
                    
                    # Weight value
                    if individual_weight > 0:
                        weight_val = f"{individual_weight:.1f}".replace('.', '_')
                    else:
                        weight_val = str(int(submission.quantity_kg or 0))
                    
                    # Get date and time from timestamp
                    if submission.timestamp:
                        dt = submission.timestamp
                        day = dt.strftime('%d')
                        month = dt.strftime('%b')
                        year = dt.strftime('%Y')
                        date_str = f"{day}-{month}-{year}"
                        time_str = dt.strftime('%H-%M-%S')
                    else:
                        date_str = "NoDate"
                        time_str = "NoTime"
                    
                    # Create the new filename
                    zip_filename = f"Sub{submission.id}_{collector_name_clean}_{collector_id_val}_{vendor_name_clean}_{vendor_id_val}_{waste_short}_{weight_val}kg_{date_str}_{time_str}.jpg"
                    
                    # Replace spaces and special characters
                    zip_filename = zip_filename.replace(' ', '_').replace('(', '').replace(')', '').replace('/', '_').replace(':', '').replace('__', '_')
                    
                    # Save the image with overlay to bytes
                    img_bytes = BytesIO()
                    img.save(img_bytes, format='JPEG', quality=quality, optimize=True)
                    img_size = img_bytes.tell()
                    total_size += img_size
                    
                    # Add to zip with the new filename
                    zf.writestr(zip_filename, img_bytes.getvalue())
                    photo_count += 1
                    print(f"✅ Added to ZIP: {zip_filename} ({img_size} bytes)")
                    
                except Exception as e:
                    print(f"❌ Error processing {img_path}: {e}")
                    continue
        
        # Final check - if no photos were added despite earlier check, redirect
        if photo_count == 0:
            flash("No photos could be processed. Please try different filter criteria.", "warning")
            return redirect(url_for("admin_reports"))
        
        # Generate filename with filters
        filter_parts = []
        if date: filter_parts.append(date)
        elif year and month: filter_parts.append(f"{year}-{month}")
        elif year: filter_parts.append(str(year))
        if vendor_id != 'all': filter_parts.append(f"Vendor{vendor_id}")
        if collector_id != 'all': filter_parts.append(f"Collector{collector_id}")
        
        filter_str = '_'.join(filter_parts) if filter_parts else 'All'
        download_name = f"Photos_{filter_str}_{photo_count}images_{total_size//1024}KB.zip"
        
        # Clean filename for download
        download_name = download_name.replace(' ', '_').replace('(', '').replace(')', '')
        
        memory_file.seek(0)
        zip_bytes = memory_file.getvalue()

        response = make_response(zip_bytes)
        response.headers["Content-Type"] = "application/zip"
        response.headers["Content-Disposition"] = f"attachment; filename={download_name}"
        response.headers["Content-Length"] = str(len(zip_bytes))
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"

        return response

@app.route("/admin/preview_photo_count")
def preview_photo_count():
    """Preview photo count based on filters"""
    if "admin_id" not in session:
        return jsonify({"error": "Unauthorized"}), 401
    
    # Get filter parameters
    year = request.args.get('year', '')
    month = request.args.get('month', '')
    date = request.args.get('date', '')
    start_date = request.args.get('start_date', '')
    end_date = request.args.get('end_date', '')
    vendor_id = request.args.get('vendor_id', 'all')
    collector_id = request.args.get('collector_id', 'all')
    zone = request.args.get('zone', 'all')
    ward = request.args.get('ward', 'all')
    waste_type = request.args.get('waste_type', 'all')
    
    with SessionLocal() as db:
        # Build query
        query = db.query(Submission)
        
        # Apply time filters (same logic as download route)
        if date:
            d = datetime.strptime(date, '%Y-%m-%d').date()
            start = datetime.combine(d, datetime.min.time())
            end = datetime.combine(d, datetime.max.time())
            query = query.filter(Submission.timestamp >= start, Submission.timestamp <= end)
        elif year and month:
            start_date = datetime(int(year), int(month), 1)
            if month == '12':
                end_date = datetime(int(year) + 1, 1, 1) - timedelta(seconds=1)
            else:
                end_date = datetime(int(year), int(month) + 1, 1) - timedelta(seconds=1)
            query = query.filter(Submission.timestamp >= start_date, Submission.timestamp <= end_date)
        elif year:
            start_date = datetime(int(year), 1, 1)
            end_date = datetime(int(year) + 1, 1, 1) - timedelta(seconds=1)
            query = query.filter(Submission.timestamp >= start_date, Submission.timestamp <= end_date)
        elif start_date and end_date:
            start = datetime.strptime(start_date, '%Y-%m-%d')
            end = datetime.strptime(end_date, '%Y-%m-%d') + timedelta(days=1) - timedelta(seconds=1)
            query = query.filter(Submission.timestamp >= start, Submission.timestamp <= end)
        
        # Apply other filters
        if vendor_id != 'all':
            query = query.filter(Submission.vendor_id == int(vendor_id))
        if collector_id != 'all':
            query = query.filter(Submission.collector_id == int(collector_id))
        if zone != 'all':
            query = query.filter(Submission.zone == zone)
        if ward != 'all':
            query = query.filter(Submission.ward == ward)
        if waste_type != 'all':
            if waste_type == 'Both':
                query = query.filter(Submission.type_of_waste.in_(['Dry Waste', 'Wet Waste']))
            else:
                query = query.filter(Submission.type_of_waste == waste_type)
        
        submissions = query.all()
        # Check if there are any actual photos
        has_photo = False
        for submission in submissions:
            image_paths = []
            if submission.multiple_image_paths:
                image_paths = [img.strip() for img in submission.multiple_image_paths.split(',') if img.strip()]
            elif submission.image_path:
                image_paths = [submission.image_path]
            
            for img_path in image_paths:
                clean_filename = os.path.basename(img_path.replace('\\', '/'))
                full_path = os.path.join(app.config['UPLOAD_FOLDER'], clean_filename)
                if os.path.exists(full_path):
                    has_photo = True
                    break
            if has_photo:
                break

        if not has_photo:
            flash("No related photos found", "warning")
            return redirect(url_for("admin_reports"))
        photo_count = 0
        total_size = 0
        
        for submission in submissions:
            image_paths = []
            if submission.multiple_image_paths:
                image_paths = [img.strip() for img in submission.multiple_image_paths.split(',') if img.strip()]
            elif submission.image_path:
                image_paths = [submission.image_path]
            
            for img_path in image_paths:
                clean_filename = os.path.basename(img_path.replace('\\', '/'))
                full_path = os.path.join(app.config['UPLOAD_FOLDER'], clean_filename)
                if os.path.exists(full_path):
                    photo_count += 1
                    total_size += os.path.getsize(full_path)
        
        return jsonify({
            "count": photo_count,
            "size_mb": f"{total_size / (1024*1024):.1f}"
        })
@app.route("/admin/reset_vendors_table")
def reset_vendors_table():
    return "This route is disabled on production server.", 403

# ==================== WEIGHING MACHINE MANAGEMENT ====================

def generate_machine_custom_id():
    """Generate custom machine ID in format NMFWEM0001, NMFWEM0002, etc."""
    with SessionLocal() as db:
        last_machine = db.query(WeighingMachine).order_by(WeighingMachine.id.desc()).first()
        if last_machine and last_machine.machine_id:
            try:
                # Extract number after the prefix
                # For NMFWEM0001, prefix length is 6 chars (NMFWEM)
                last_number = int(last_machine.machine_id[6:])  # NMFWEM = 6 chars
                new_number = last_number + 1
            except (ValueError, IndexError):
                new_number = 1
        else:
            new_number = 1
        return f"NMFWEM{new_number:04d}"


def generate_machine_qr(machine_id, machine_name, bluetooth_name, host_url):
    """Generate QR code for weighing machine"""
    import qrcode
    import json
    
    qr_data = json.dumps({
        "machine_id": machine_id,
        "machine_name": machine_name,
        "bt_name": bluetooth_name
    })
    
    qr_dir = os.path.join(os.path.dirname(__file__), 'static', 'qrcodes')
    os.makedirs(qr_dir, exist_ok=True)
    
    qr = qrcode.make(qr_data)
    qr_filename = f"machine_{machine_id}.png"
    qr_path = os.path.join(qr_dir, qr_filename)
    qr.save(qr_path)
    
    return f"static/qrcodes/{qr_filename}"


@app.route("/admin/weigh_management")
def weigh_management():
    """Weighing machine management page"""
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))
    
    with SessionLocal() as db:  # ✅ FIXED: Use SessionLocal
        machines = db.query(WeighingMachine).all()
        print(f"✅ Found {len(machines)} weighing machines")  # Debug print
    
    return render_template("weigh_management.html", machines=machines)


@app.route("/admin/add_weigh_machine", methods=["GET", "POST"])
def add_weigh_machine():
    """Add a new weighing machine"""
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))
    
    if request.method == "POST":
        machine_name = (request.form.get("machine_name") or "").strip()
        bluetooth_name = (request.form.get("bluetooth_name") or "").strip()
        

        
        if not machine_name or not bluetooth_name:
            flash("Machine name and Bluetooth name are required", "error")
            return redirect(url_for("add_weigh_machine"))
        
        with SessionLocal() as db:  # ✅ FIXED: Use SessionLocal
            try:
                # Check if Bluetooth name already exists
                existing = db.query(WeighingMachine).filter(
                    WeighingMachine.bluetooth_name == bluetooth_name
                ).first()
                if existing:
                    flash(f"Bluetooth name '{bluetooth_name}' already exists", "error")
                    return redirect(url_for("add_weigh_machine"))
                
                # Generate unique machine ID
                machine_id = generate_machine_custom_id()
                
                # Create new machine
                new_machine = WeighingMachine(
                    machine_id=machine_id,
                    machine_name=machine_name,
                    bluetooth_name=bluetooth_name,
                  
                    is_active=1
                )
                db.add(new_machine)
                db.commit()
                
                # Generate QR code
                host_url = request.host_url.rstrip('/')
                qr_path = generate_machine_qr(machine_id, machine_name, bluetooth_name, host_url)
                new_machine.qr_code_path = qr_path
                db.commit()
                
                flash(f"Weighing machine '{machine_name}' added successfully! QR code generated.", "success")
                return redirect(url_for("weigh_management"))
                
            except IntegrityError:
                db.rollback()
                flash("Machine with this ID already exists", "error")
            except Exception as e:
                db.rollback()
                flash(f"Error adding machine: {str(e)}", "error")
    
    return render_template("add_weigh_machine.html")


@app.route("/admin/edit_weigh_machine/<int:machine_id>", methods=["GET", "POST"])
def edit_weigh_machine(machine_id):
    """Edit weighing machine details"""
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))
    
    with SessionLocal() as db:  # ✅ FIXED: Use SessionLocal
        machine = db.query(WeighingMachine).get(machine_id)
        if not machine:
            flash("Machine not found", "error")
            return redirect(url_for("weigh_management"))
        
        if request.method == "POST":
            machine.machine_name = (request.form.get("machine_name") or "").strip()
            machine.bluetooth_name = (request.form.get("bluetooth_name") or "").strip()
            
            machine.is_active = 1 if request.form.get("is_active") == "1" else 0
            
            try:
                db.commit()
                flash("Machine updated successfully", "success")
                return redirect(url_for("weigh_management"))
            except Exception as e:
                db.rollback()
                flash(f"Error updating machine: {str(e)}", "error")
                return redirect(url_for("edit_weigh_machine", machine_id=machine_id))
        
        return render_template("edit_weigh_machine.html", machine=machine)


@app.route("/admin/delete_weigh_machine/<int:machine_id>")
def delete_weigh_machine(machine_id):
    """Delete weighing machine"""
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))
    
    with SessionLocal() as db:  # ✅ FIXED: Use SessionLocal
        machine = db.query(WeighingMachine).get(machine_id)
        if not machine:
            flash("Machine not found", "error")
            return redirect(url_for("weigh_management"))
        
        # Delete QR code if exists
        if machine.qr_code_path and os.path.exists(machine.qr_code_path):
            try:
                os.remove(machine.qr_code_path)
                print(f"✅ Deleted QR code: {machine.qr_code_path}")
            except OSError as e:
                print(f"⚠️ Could not delete QR code: {e}")
        
        db.delete(machine)
        db.commit()
        flash(f"Machine '{machine.machine_name}' deleted successfully", "success")
        return redirect(url_for("weigh_management"))


@app.route("/admin/download_machine_qr/<int:machine_id>")
def download_machine_qr(machine_id):
    """Download QR code for weighing machine"""
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))
    
    with SessionLocal() as db:  # ✅ FIXED: Use SessionLocal
        machine = db.query(WeighingMachine).get(machine_id)
        if machine and machine.qr_code_path and os.path.exists(machine.qr_code_path):
            return send_file(machine.qr_code_path, as_attachment=True, download_name=f"qr_{machine.machine_id}.png")
        flash("QR code not found", "error")
        return redirect(url_for("weigh_management"))
    
@app.route("/api/weighing_machines")
def get_weighing_machines():
    """Get list of active weighing machines for collector/admin"""
    if "collector_id" not in session and "admin_id" not in session:
        return jsonify({"error": "Unauthorized"}), 401

    with SessionLocal() as db:
        machines = (
            db.query(WeighingMachine)
            .filter(WeighingMachine.is_active == 1)
            .order_by(WeighingMachine.machine_name.asc())
            .all()
        )

        return jsonify([
            {
                "id": m.id,
                "machine_id": m.machine_id,
                "machine_name": (m.machine_name or "").strip(),
                "bluetooth_name": (m.bluetooth_name or "").strip(),
                "location": getattr(m, "location", "") or "",
                "is_active": bool(m.is_active)
            }
            for m in machines
        ])

@app.route('/service-worker.js')
def service_worker():
    return send_from_directory('static', 'service-worker.js', mimetype='application/javascript')       

@app.route("/offline")
def offline():
    return render_template("offline.html")

import os
import re

def rename_photo_files(submission_id, image_paths, collector_name, collector_custom_id, vendor_name, vendor_custom_id):
    """Rename photo files to include submission ID"""
    renamed_paths = []
    
    for old_path in image_paths:
        try:
            # Get the full path of the old file
            old_file_path = os.path.join(app.config['UPLOAD_FOLDER'], old_path)
            
            if os.path.exists(old_file_path):
                # Parse the old filename to extract components
                # Expected format: collector_name_collector_id_vendor_name_vendor_id_waste_type_weightkg_date_time_EntryX.jpg
                filename = old_path
                
                # Extract components using regex
                # Pattern: (collector_name)_(collector_id)_(vendor_name)_(vendor_id)_(waste_type)_(weight)kg_(date)_(time)_Entry(entry_num).jpg
                pattern = r'(.+?)_(.+?)_(.+?)_(.+?)_(Dry|Wet)_([\d.]+)kg_([^_]+)_([^_]+)_Entry(\d+)\.jpg'
                match = re.match(pattern, filename)
                
                if match:
                    collector_name_part = match.group(1)
                    collector_id_part = match.group(2)
                    vendor_name_part = match.group(3)
                    vendor_id_part = match.group(4)
                    waste_type = match.group(5)
                    weight = match.group(6)
                    date_part = match.group(7)
                    time_part = match.group(8)
                    entry_num = match.group(9)
                    
                    # Create new filename with submission ID
                    new_filename = f"Sub{submission_id}_{collector_name_part}_{collector_id_part}_{vendor_name_part}_{vendor_id_part}_{waste_type}_{weight}kg_{date_part}_{time_part}_Entry{entry_num}.jpg"
                    
                    new_file_path = os.path.join(app.config['UPLOAD_FOLDER'], new_filename)
                    
                    # Rename the file
                    os.rename(old_file_path, new_file_path)
                    print(f"✅ Renamed: {old_path} -> {new_filename}")
                    
                    renamed_paths.append(new_filename)
                else:
                    # If pattern doesn't match, keep original name
                    print(f"⚠️ Could not parse filename: {filename}")
                    renamed_paths.append(old_path)
            else:
                renamed_paths.append(old_path)
                
        except Exception as e:
            print(f"❌ Error renaming {old_path}: {e}")
            renamed_paths.append(old_path)
    
    return renamed_paths   


@app.route('/admin/debug_photos/<submission_id>')
def debug_photos(submission_id):
    if "admin_id" not in session:
        return jsonify({"error": "Unauthorized"}), 401
    
    with SessionLocal() as db:
        submission = db.query(Submission).get(submission_id)
        if not submission:
            return jsonify({"error": "Submission not found"}), 404
        
        image_paths = []
        if submission.multiple_image_paths:
            image_paths = [img.strip() for img in submission.multiple_image_paths.split(',') if img.strip()]
        elif submission.image_path:
            image_paths = [submission.image_path]
        
        result = []
        for img_path in image_paths:
            clean_filename = os.path.basename(img_path.replace('\\', '/'))
            full_path = os.path.join(app.config['UPLOAD_FOLDER'], clean_filename)
            result.append({
                'stored_path': img_path,
                'clean_filename': clean_filename,
                'full_path': full_path,
                'exists': os.path.exists(full_path),
                'size': os.path.getsize(full_path) if os.path.exists(full_path) else 0
            })
        
        return jsonify({
            'submission_id': submission_id,
            'multiple_image_paths': submission.multiple_image_paths,
            'image_path': submission.image_path,
            'photos': result
        })    

@app.route("/api/vendors/search")
def api_vendors_search():
    if "collector_id" not in session and "admin_id" not in session:
        return jsonify({"error": "Unauthorized"}), 401

    q = (request.args.get("q") or "").strip()

    with SessionLocal() as db:
        query = db.query(Vendor)

        if q:
            like = f"%{q}%"
            query = query.filter(
                or_(
                    Vendor.custom_id.ilike(like),
                    Vendor.registered_entity_name.ilike(like),
                    Vendor.business_name.ilike(like),
                    Vendor.permanent_phone_number.ilike(like)
                )
            )

        vendors = query.order_by(Vendor.custom_id.asc()).limit(50).all()

        return jsonify([
            {
                "id": str(v.id),
                "custom_id": v.custom_id or "",
                "registered_entity_name": v.registered_entity_name or "",
                "business_name": v.business_name or "",
                "phone": v.permanent_phone_number or "",
                "label": f"{v.custom_id or ''} | {v.business_name or v.registered_entity_name or 'N/A'} | {v.permanent_phone_number or 'N/A'}"
            }
            for v in vendors
        ])

if __name__ == "__main__":


    app.run(debug=False, host='0.0.0.0', port=5000, threaded=True)

    

# if __name__ == "__main__":
#     app.run(host='0.0.0.0', port=5000, debug=True, use_reloader=False)






















