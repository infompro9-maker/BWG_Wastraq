

from flask import Flask, render_template, request, redirect, url_for, session, flash, send_file, jsonify, make_response, send_from_directory
# from flask_wtf import CSRFProtect  # Disabled
from werkzeug.security import generate_password_hash, check_password_hash
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
import os
import zipfile
import io
import time
from datetime import datetime
import pytz
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

from database import engine, Base
from models import Admin, Vendor, Collector, Submission
from utils import generate_vendor_qr, append_to_excel, allowed_file
from google_sheets_service import google_sheets_service

app = Flask(__name__)
app.secret_key = os.getenv('SECRET_KEY', os.urandom(24).hex())
# csrf = CSRFProtect(app)  # Disabled
app.config['WTF_CSRF_ENABLED'] = False

# Google Sheets Configuration
GOOGLE_SHEETS_SPREADSHEET_ID = "1Pj5DsCT0S9XyvUMJX4cl4qKxDqmmqHBHmF7mGdgZ_4k"
google_sheets_service.set_spreadsheet_id(GOOGLE_SHEETS_SPREADSHEET_ID)

# IST timezone for consistent timestamp handling
IST = pytz.timezone('Asia/Kolkata')

# Initialize database (skip table creation since tables are manual)
def init_db():
    with Session(engine) as db:
        # Only create default admin if not present
        if not db.query(Admin).filter(Admin.username == "admin").first():
            admin = Admin(username="admin", password=generate_password_hash("admin123"))
            db.add(admin)
            db.commit()
            print("✅ Default admin created")
    print("✅ Using existing MySQL database tables")

init_db()  # Call database initialization

# ---------------- Home ---------------- #
@app.route("/")
def home():
    return render_template("home.html")

# ---------------- Admin Auth ---------------- #
# from flask_wtf.csrf import CSRFProtect  # Disabled

@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        login_input = request.form["username"]
        password = request.form["password"]
        with Session(engine) as db:
            admin = db.query(Admin).filter(
                (Admin.username == login_input) | (Admin.email == login_input)
            ).first()
            if admin and check_password_hash(admin.password, password):
                session["admin_id"] = admin.id
                return redirect(url_for("admin_dashboard"))
            else:
                flash("Invalid login details", "error")
    return render_template("admin_login.html")

@app.route("/admin/logout")
def admin_logout():
    session.pop("admin_id", None)
    return redirect(url_for("home"))

# ---------------- Admin Dashboard ---------------- #
@app.route("/admin/dashboard")
def admin_dashboard():
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))
    with Session(engine) as db:
        vendors = db.query(Vendor).all()
        collectors = db.query(Collector).all()
        admins = db.query(Admin).all()
    
    show_admin_section = request.args.get('section') == 'admins'
    
    response = make_response(render_template("admin_dashboard.html", 
                         vendors=vendors, 
                         collectors=collectors, 
                         admins=admins,
                         show_admin_section=show_admin_section))
    response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
    response.headers['Pragma'] = 'no-cache'
    response.headers['Expires'] = '0'
    return response

# ---------------- Add Admin (via modal in dashboard) ---------------- #
@app.route("/admin/add_admin", methods=["POST"])
def add_admin():
    if "admin_id" not in session:
        return jsonify({"success": False, "message": "Unauthorized"})
    name = request.form.get("name")
    email = request.form.get("email")
    password = request.form.get("password")
    role = request.form.get("role")
    with Session(engine) as db:
        try:
            new_admin = Admin(
                username=email,  # Assuming username is email for simplicity
                password=generate_password_hash(password),
                name=name,
                email=email,
                role=role
            )
            db.add(new_admin)
            db.commit()
            flash("Administrator added successfully", "success")
            return jsonify({"success": True})
        except IntegrityError:
            db.rollback()
            return jsonify({"success": False, "message": "Email already exists"})
        except Exception as e:
            db.rollback()
            return jsonify({"success": False, "message": str(e)})

# ---------------- Reset Admin Password (via modal in dashboard) ---------------- #
@app.route("/admin/reset_password/<int:admin_id>", methods=["POST"])
def reset_password(admin_id):
    if "admin_id" not in session:
        return jsonify({"success": False, "message": "Unauthorized"})
    new_password = request.form.get("new_password")
    with Session(engine) as db:
        admin = db.query(Admin).get(admin_id)
        if admin:
            admin.password = generate_password_hash(new_password)
            db.commit()
            flash("Password reset successfully", "success")
            return jsonify({"success": True})
        else:
            return jsonify({"success": False, "message": "Admin not found"})

# ---------------- Delete Admin ---------------- #
@app.route("/admin/delete_admin/<int:admin_id>")
def delete_admin(admin_id):
    if "admin_id" not in session:
        return redirect(url_for("admin_dashboard"))
    with Session(engine) as db:
        admin = db.query(Admin).get(admin_id)
        if admin and admin.id != session["admin_id"]:  # Prevent self-delete
            db.delete(admin)
            db.commit()
            flash("Administrator deleted successfully", "success")
        else:
            flash("Cannot delete this administrator", "error")
    return redirect(url_for("admin_dashboard"))

# ---------------- Manage Vendors ---------------- #
@app.route("/admin/manage_vendors")
def manage_vendors():
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))
    with Session(engine) as db:
        vendors = db.query(Vendor).all()
    timestamp = time.time()  # For cache busting if needed
    return render_template("manage_vendors.html", vendors=vendors, timestamp=timestamp)

# ---------------- Add Vendor ---------------- #
@app.route("/admin/add_vendor", methods=["GET", "POST"])
def add_vendor():
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))
    if request.method == "POST":
        zonenumber = request.form["zonenumber"]
        wardnumber = request.form["wardnumber"]
        entity_name = request.form["entity_name"]
        permanent_phone_number = request.form["permanent_phone_number"]
        permanent_whatsapp_number = request.form.get("permanent_whatsapp_number")
        email_id = request.form["email_id"]
        gstin = request.form["gstin"]
        trade_license_number = request.form["trade_license_number"]
        trade_licence_validity_date = request.form.get("trade_licence_validity_date")
        if trade_licence_validity_date:
            try:
                trade_licence_validity_date = datetime.strptime(trade_licence_validity_date, '%Y-%m-%d').date()
            except ValueError:
                flash("Invalid trade license validity date format", "error")
                return redirect(url_for("add_vendor"))
        ENTITY_address = request.form["ENTITY_address"]
        pin_code_number = request.form.get("pin_code_number")
        with Session(engine) as db:
            try:
                new_vendor = Vendor(
                    zonenumber=zonenumber,
                    wardnumber=wardnumber,
                    entity_name=entity_name,
                    permanent_phone_number=permanent_phone_number,
                    permanent_whatsapp_number=permanent_whatsapp_number,
                    email_id=email_id,
                    gstin=gstin,
                    trade_license_number=trade_license_number,
                    trade_licence_validity_date=trade_licence_validity_date,
                    ENTITY_address=ENTITY_address,
                    pin_code_number=pin_code_number
                )
                db.add(new_vendor)
                db.commit()
                # Generate QR code
                host_url = request.host_url.rstrip('/')
                qr_path = generate_vendor_qr(new_vendor.id, entity_name, host_url)
                new_vendor.qr_code_path = qr_path
                db.commit()
                flash("Vendor added successfully", "success")
                return redirect(url_for("manage_vendors"))
            except IntegrityError:
                db.rollback()
                flash("Vendor with this details already exists", "error")
            except Exception as e:
                db.rollback()
                flash(f"Error adding vendor: {str(e)}", "error")
    # Assuming a template 'add_vendor.html' similar to add_collector.html exists or create one
    return render_template("add_vendor.html")  # User needs to create this template if not present

# ---------------- Edit Vendor ---------------- #
@app.route("/admin/edit_vendor/<int:vendor_id>", methods=["GET", "POST"])
def edit_vendor(vendor_id):
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))
    with Session(engine) as db:
        vendor = db.query(Vendor).get(vendor_id)
        if not vendor:
            flash("Vendor not found", "error")
            return redirect(url_for("manage_vendors"))
        if request.method == "POST":
            vendor.zonenumber = request.form["zonenumber"]
            vendor.wardnumber = request.form["wardnumber"]
            vendor.entity_name = request.form["entity_name"]
            vendor.permanent_phone_number = request.form["permanent_phone_number"]
            vendor.permanent_whatsapp_number = request.form.get("permanent_whatsapp_number")
            vendor.email_id = request.form["email_id"]
            vendor.gstin = request.form["gstin"]
            vendor.trade_license_number = request.form["trade_license_number"]
            trade_licence_validity_date = request.form.get("trade_licence_validity_date")
            if trade_licence_validity_date:
                try:
                    vendor.trade_licence_validity_date = datetime.strptime(trade_licence_validity_date, '%Y-%m-%d').date()
                except ValueError:
                    flash("Invalid trade license validity date format", "error")
                    return render_template("edit_vendor.html", vendor=vendor)
            vendor.ENTITY_address = request.form["ENTITY_address"]
            vendor.pin_code_number = request.form.get("pin_code_number")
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

# ---------------- Delete Vendor ---------------- #
@app.route("/admin/delete_vendor/<int:vendor_id>")
def delete_vendor(vendor_id):
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))
    with Session(engine) as db:
        vendor = db.query(Vendor).get(vendor_id)
        if vendor:
            if vendor.qr_code_path and os.path.exists(vendor.qr_code_path):
                try:
                    os.remove(vendor.qr_code_path)
                except OSError:
                    pass  # Ignore if file not found
            db.delete(vendor)
            db.commit()
            flash("Vendor deleted successfully", "success")
        else:
            flash("Vendor not found", "error")
    return redirect(url_for("manage_vendors"))

# ---------------- Download Single QR ---------------- #
@app.route("/admin/download_qr/<int:vendor_id>")
def download_qr(vendor_id):
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))
    with Session(engine) as db:
        vendor = db.query(Vendor).get(vendor_id)
        if vendor and vendor.qr_code_path and os.path.exists(vendor.qr_code_path):
            return send_file(vendor.qr_code_path, as_attachment=True)
        flash("QR code not found", "error")
        return redirect(url_for("manage_vendors"))

# ---------------- Download All QR Codes as ZIP ---------------- #
@app.route("/admin/download_all_qr")
def download_all_qr():
    # ... code to download all QR codes as a ZIP file ...
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))
    with Session(engine) as db:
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

# ---------------- Manage Collectors ---------------- #
@app.route("/admin/manage_collectors")
def manage_collectors():
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))
    with Session(engine) as db:
        collectors = db.query(Collector).all()
    timestamp = time.time()
    return render_template("manage_collectors.html", collectors=collectors, timestamp=timestamp)

# ---------------- Add Collector ---------------- #
@app.route("/admin/add_collector", methods=["GET", "POST"])
def add_collector():
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))
    if request.method == "POST":
        collector_name = request.form["collector_name"]
        mobile_number = request.form["mobile_number"]
        password = request.form["password"]
        with Session(engine) as db:
            try:
                new_collector = Collector(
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

# ---------------- Edit Collector ---------------- #
@app.route("/admin/edit_collector/<int:collector_id>", methods=["GET", "POST"])
def edit_collector(collector_id):
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))
    with Session(engine) as db:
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

# ---------------- Delete Collector ---------------- #
@app.route("/admin/delete_collector/<int:collector_id>")
def delete_collector(collector_id):
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))
    with Session(engine) as db:
        collector = db.query(Collector).get(collector_id)
        if collector:
            db.delete(collector)
            db.commit()
            flash("Collector deleted successfully", "success")
        else:
            flash("Collector not found", "error")
    return redirect(url_for("manage_collectors"))

# ---------------- Collector Auth ---------------- #
@app.route("/collector/login", methods=["GET", "POST"])
def collector_login():
    if request.method == "POST":
        mobile_number = request.form["mobile_number"]
        password = request.form["password"]
        with Session(engine) as db:
            collector = db.query(Collector).filter_by(mobile_number=mobile_number).first()
            if collector and check_password_hash(collector.password, password):
                session["collector_id"] = collector.id
                return redirect(url_for("collector_form"))
            else:
                flash("Invalid login details", "error")
    return render_template("collector_login.html")

@app.route("/collector/logout")
def collector_logout():
    session.pop("collector_id", None)
    return redirect(url_for("home"))

# ---------------- Collector Form (Submission) ---------------- #
@app.route("/collector_form", methods=["GET", "POST"])
def collector_form():
    if "collector_id" not in session:
        return redirect(url_for("collector_login"))
    with Session(engine) as db:
        collector = db.query(Collector).get(session["collector_id"])
    vendor = None
    vendor_id = request.args.get("vendor_id")
    if vendor_id:
        with Session(engine) as db:
            vendor = db.query(Vendor).get(vendor_id)
    if request.method == "POST":
        vendor_id = request.form.get("vendor_id")
        type_of_waste = request.form.get("type_of_waste")
        quantity_kg = request.form.get("quantity_kg")
        location = request.form.get("location")
        geo_lat = request.form.get("geo_lat")
        geo_lon = request.form.get("geo_lon")
        
        # Validate required fields
        if not type_of_waste:
            flash("Type of waste is required", "error")
            return redirect(url_for("collector_form"))
        if not quantity_kg:
            flash("Quantity is required", "error")
            return redirect(url_for("collector_form"))
        image_path = None
        if 'photo' in request.files:
            file = request.files['photo']
            if file and file.filename:  # Check if file exists and has a filename
                # Handle camera capture files that might have generic names
                if file.filename in ['camera_photo.jpg', 'blob'] or not file.filename:
                    filename = f"proof_{vendor_id}_{collector.id}_{datetime.now(IST).strftime('%Y%m%d_%H%M%S')}.jpg"
                else:
                    filename = f"{datetime.now(IST).strftime('%Y%m%d_%H%M%S')}_{file.filename}"
                
                if allowed_file(filename):
                    image_path = os.path.join(app.config.get('UPLOAD_FOLDER', 'uploads'), filename)
                    file.save(image_path)
                    print(f"✅ Image saved: {image_path}")
                else:
                    print(f"❌ File type not allowed: {filename}")
            else:
                print("❌ No file or filename provided")
        with Session(engine) as db:
            vendor = db.query(Vendor).get(vendor_id) if vendor_id else None
            submission = Submission(
                timestamp=datetime.now(IST),
                vendor_id=vendor_id,
                collector_id=collector.id,
                zone=vendor.zonenumber if vendor else None,
                ward=vendor.wardnumber if vendor else None,
                entity_name=vendor.entity_name if vendor else None,
                vendor_phone=vendor.permanent_phone_number if vendor else None,
                vendor_email=vendor.email_id if vendor else None,
                vendor_address=vendor.ENTITY_address if vendor else None,
                vendor_gstin=vendor.gstin if vendor else None,
                vendor_trade_license=vendor.trade_license_number if vendor else None,
                collector_name=collector.collector_name,
                collector_mobile=collector.mobile_number,
                type_of_waste=type_of_waste,
                quantity_kg=float(quantity_kg) if quantity_kg else None,
                location=location,
                image_path=image_path,
                geo_lat=geo_lat,
                geo_lon=geo_lon
            )
            db.add(submission)
            db.commit()
            # Prepare data for Excel and Google Sheets
            submission_data = {
                "timestamp": submission.timestamp,
                "vendor_id": submission.vendor_id,
                "collector_id": submission.collector_id,
                "zone": submission.zone,
                "ward": submission.ward,
                "entity_name": submission.entity_name,
                "vendor_permanent_phone_number": submission.vendor_phone,
                "vendor_email": submission.vendor_email,
                "vendor_permanent_whatsapp_number": vendor.permanent_whatsapp_number if vendor else '',
                "vendor_gstin": submission.vendor_gstin,
                "vendor_trade_license_number": submission.vendor_trade_license,
                "vendor_trade_licence_validity_date": vendor.trade_licence_validity_date if vendor else '',
                "vendor_address": submission.vendor_address,
                "type_of_waste": submission.type_of_waste,
                "quantity_kg": submission.quantity_kg,
                "location": submission.location,
                "image_path": submission.image_path,
                "geo_lat": submission.geo_lat,
                "geo_lon": submission.geo_lon,
                "collector_name": submission.collector_name,
                "collector_mobile": submission.collector_mobile
            }
            try:
                append_to_excel(submission_data)
            except Exception as e:
                print(f"Error appending to Excel: {e}")
            # Append to Google Sheets
            google_sheets_service.append_submission_data(submission_data)
        return redirect(url_for("success"))
    return render_template("collector_form.html", collector=collector, vendor=vendor)

# ---------------- API Endpoints for Collector Form ---------------- #
@app.route("/get_collector_details")
def get_collector_details():
    """API endpoint to get collector details"""
    if "collector_id" not in session:
        return jsonify({"error": "Not authenticated"}), 401
    
    with Session(engine) as db:
        collector = db.query(Collector).get(session["collector_id"])
        if collector:
            return jsonify({
                "id": collector.id,
                "collector_name": collector.collector_name,
                "mobile_number": collector.mobile_number
            })
        else:
            return jsonify({"error": "Collector not found"}), 404

@app.route("/manage_vendor/<int:vendor_id>")
def get_vendor_details(vendor_id):
    """API endpoint to get vendor details"""
    with Session(engine) as db:
        vendor = db.query(Vendor).get(vendor_id)
        if vendor:
            return jsonify({
                "id": vendor.id,
                "entity_name": vendor.entity_name,
                "permanent_phone_number": vendor.permanent_phone_number,
                "permanent_whatsapp_number": vendor.permanent_whatsapp_number,
                "email_id": vendor.email_id,
                "gstin": vendor.gstin,
                "trade_license_number": vendor.trade_license_number,
                "trade_licence_validity_date": vendor.trade_licence_validity_date.strftime('%Y-%m-%d') if vendor.trade_licence_validity_date else None,
                "ENTITY_address": vendor.ENTITY_address,
                "pin_code": vendor.pin_code_number,
                "zonenumber": vendor.zonenumber,
                "wardnumber": vendor.wardnumber
            })
        else:
            return jsonify({"error": "Vendor not found"}), 404

# ---------------- Success Page ---------------- #
@app.route("/success")
def success():
    return render_template("success.html")

# ---------------- Google Sheets Configuration ---------------- #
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

# ---------------- Reports ---------------- #
@app.route("/admin/reports")
def admin_reports():
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))
    
    with Session(engine) as db:
        submissions = db.query(Submission).order_by(Submission.timestamp.desc()).all()
        
        total_submissions = len(submissions)
        total_quantity = sum(sub.quantity_kg for sub in submissions if sub.quantity_kg) if submissions else 0
        unique_collectors = len(set(sub.collector_id for sub in submissions if sub.collector_id))
        unique_vendors = len(set(sub.vendor_id for sub in submissions if sub.vendor_id))
        
        zone_stats = {}
        for sub in submissions:
            if sub.zone:
                if sub.zone not in zone_stats:
                    zone_stats[sub.zone] = {"count": 0, "quantity": 0}
                zone_stats[sub.zone]["count"] += 1
                zone_stats[sub.zone]["quantity"] += sub.quantity_kg or 0
    
    response = make_response(render_template("admin_reports.html", 
        submissions=submissions,
        total_submissions=total_submissions,
        total_quantity=total_quantity,
        unique_collectors=unique_collectors,
        unique_vendors=unique_vendors,
        zone_stats=zone_stats
    ))
    response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
    response.headers['Pragma'] = 'no-cache'
    response.headers['Expires'] = '0'
    return response

# ---------------- Download Excel Reports ---------------- #
@app.route("/admin/download_excel")
def download_excel_reports():
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))
    
    excel_file = os.path.join(os.path.dirname(__file__), "submissions.xlsx")
    
    if not os.path.exists(excel_file):
        flash("No Excel file available. Submissions will be created when collectors submit data.", "warning")
        return redirect(url_for("admin_reports"))
    
    return send_file(excel_file, as_attachment=True, download_name=f"waste_collection_reports_{datetime.now(IST).strftime('%Y%m%d_%H%M%S')}.xlsx")

# ---------------- Static Files ---------------- #
@app.route('/static/<path:filename>')
def static_files(filename):
    return send_from_directory('static', filename)

# ---------------- Error Handling ---------------- #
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
    return '''
    <!DOCTYPE html>
    <html>
    <head>
        <title>500 - Internal Server Error</title>
        <style>
            body { font-family: Arial, sans-serif; text-align: center; padding: 50px; }
            h1 { color: #e74c3c; }
            a { color: #3498db; text-decoration: none; }
        </style>
    </head>
    <body>
        <h1>500 - Internal Server Error</h1>
        <p>Something went wrong on our end. Please try again later.</p>
        <a href="/">Go to Home</a>
    </body>
    </html>
    ''', 500

if __name__ == "__main__":
    app.run(debug=True, host='0.0.0.0', port=5000)