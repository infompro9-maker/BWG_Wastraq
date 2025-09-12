from flask import Flask, render_template, request, redirect, url_for, session, flash, send_file, jsonify, make_response, send_from_directory
from werkzeug.security import generate_password_hash, check_password_hash
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
import os
import zipfile
import io
import time   # ✅ moved here (instead of only in __main__)
from datetime import datetime

from database import engine, Base
from models import Admin, Vendor, Collector, Submission
from utils import generate_vendor_qr, append_to_excel, allowed_file

app = Flask(__name__)
app.secret_key = os.urandom(24).hex()  # Secure random key for production

# Create database tables and default admin
Base.metadata.create_all(bind=engine)
with Session(engine) as db:
    if not db.query(Admin).filter(Admin.username == "admin").first():
        admin = Admin(username="admin", password=generate_password_hash("admin123"))
        db.add(admin)
        db.commit()

# ---------------- Home ---------------- #
@app.route("/")
def home():
    return render_template("home.html")

# ---------------- Admin Auth ---------------- #
@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        login_input = request.form["username"]  # Can be username or email
        password = request.form["password"]
        with Session(engine) as db:
            # Try to find admin by username first, then by email
            admin = db.query(Admin).filter(
                (Admin.username == login_input) | (Admin.email == login_input)
            ).first()
            if admin and check_password_hash(admin.password, password):
                session["admin_id"] = admin.id
                return redirect(url_for("admin_dashboard"))
            else:
                flash("Invalid login details")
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
    
    # Check if we should show admin section
    show_admin_section = request.args.get('section') == 'admins'
    
    response = make_response(render_template("admin_dashboard.html", 
                         vendors=vendors, 
                         collectors=collectors, 
                         admins=admins,
                         show_admin_section=show_admin_section))
    # Prevent caching to avoid stale data
    response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
    response.headers['Pragma'] = 'no-cache'
    response.headers['Expires'] = '0'
    return response

# ---------------- Manage Vendors ---------------- #
@app.route("/admin/manage_vendors")
def manage_vendors():
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))
    with Session(engine) as db:
        vendors = db.query(Vendor).all()
    
    # Debug: Print vendor data
    print(f"DEBUG: Loading {len(vendors)} vendors for manage_vendors route")
    for vendor in vendors:
        print(f"  - Vendor {vendor.id}: {vendor.entity_name} ({vendor.phone_number})")
        print(f"    Zone: {vendor.zone}, Ward: {vendor.ward}, Email: {vendor.email_id}")
    
    response = make_response(render_template("manage_vendors.html", 
                                           vendors=vendors,
                                           timestamp=time.time()))
    # Prevent caching to avoid stale data
    response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
    response.headers['Pragma'] = 'no-cache'
    response.headers['Expires'] = '0'
    return response

# ---------------- Manage Collectors ---------------- #
@app.route("/admin/manage_collectors")
def manage_collectors():
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))
    
    with Session(engine) as db:
        collectors = db.query(Collector).all()
    
    # Debug: Print collector data
    print(f"DEBUG: Loading {len(collectors)} collectors for manage_collectors route")
    for collector in collectors:
        print(f"  - Collector {collector.id}: {collector.collector_name} ({collector.mobile_number})")
    
    response = make_response(render_template("manage_collectors.html", 
                                           collectors=collectors,
                                           timestamp=time.time()))
    # Prevent caching to avoid stale data
    response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
    response.headers['Pragma'] = 'no-cache'
    response.headers['Expires'] = '0'
    return response

# ---------------- Add Vendor ---------------- #
@app.route("/admin/add_vendor", methods=["GET", "POST"])
def add_vendor():
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))

    if request.method == "POST":
        entity_name = request.form["entity_name"]
        phone_number = request.form["phone_number"]
        email_id = request.form["email_id"]
        zone = request.form["zone"]
        ward = request.form["ward"]
        address = request.form["address"]

        with Session(engine) as db:
            vendor = Vendor(
                entity_name=entity_name,
                phone_number=phone_number,
                email_id=email_id,
                zone=zone,
                ward=ward,
                address=address
            )
            db.add(vendor)
            db.commit()
            db.refresh(vendor)

            # Generate QR code with entity name
            qr_path = generate_vendor_qr(vendor.id, entity_name)
            vendor.qr_code_path = qr_path
            db.commit()

        flash("Vendor added successfully!")
        return redirect(url_for("admin_dashboard"))

    return render_template("add_vendor.html")

# ---------------- Edit Vendor ---------------- #
@app.route("/admin/edit_vendor/<int:vendor_id>", methods=["GET", "POST"])
def edit_vendor(vendor_id):
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))

    with Session(engine) as db:
        vendor = db.query(Vendor).get(vendor_id)
        if not vendor:
            flash("Vendor not found")
            return redirect(url_for("admin_dashboard"))

        if request.method == "POST":
            vendor.entity_name = request.form["entity_name"]
            vendor.phone_number = request.form["phone_number"]
            vendor.email_id = request.form["email_id"]
            vendor.zone = request.form["zone"]
            vendor.ward = request.form["ward"]
            vendor.address = request.form["address"]
            try:
                db.commit()
                if vendor.qr_code_path:
                    os.remove(vendor.qr_code_path)
                qr_path = generate_vendor_qr(vendor.id, vendor.entity_name)
                vendor.qr_code_path = qr_path
                db.commit()
                flash("Vendor details updated successfully!")
                return redirect(url_for("admin_dashboard"))
            except IntegrityError:
                db.rollback()
                flash("Error: Phone number or email already exists")
                return render_template("edit_vendor.html", vendor=vendor)

        return render_template("edit_vendor.html", vendor=vendor)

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
                collector = Collector(
                    collector_name=collector_name,
                    mobile_number=mobile_number,
                    password=generate_password_hash(password)
                )
                db.add(collector)
                db.commit()
                flash("Collector added successfully!")
                return redirect(url_for("admin_dashboard"))
            except IntegrityError:
                db.rollback()
                flash("Error: Mobile number already exists")
                return render_template("add_collector.html")

    return render_template("add_collector.html")

# ---------------- Edit Collector ---------------- #
@app.route("/admin/edit_collector/<int:collector_id>", methods=["GET", "POST"])
def edit_collector(collector_id):
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))

    with Session(engine) as db:
        collector = db.query(Collector).get(collector_id)
        if not collector:
            flash("Collector not found")
            return redirect(url_for("admin_dashboard"))

        if request.method == "POST":
            collector.collector_name = request.form["collector_name"]
            collector.mobile_number = request.form["mobile_number"]
            if request.form["password"]:
                collector.password = generate_password_hash(request.form["password"])
            try:
                db.commit()
                flash("Collector details updated successfully!")
                return redirect(url_for("admin_dashboard"))
            except IntegrityError:
                db.rollback()
                flash("Error: Mobile number already exists")
                return render_template("edit_collector.html", collector=collector)

        return render_template("edit_collector.html", collector=collector)

# ---------------- Download Vendor QR ---------------- #
@app.route("/admin/download_vendor_qr/<int:vendor_id>")
def download_vendor_qr(vendor_id):
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))

    with Session(engine) as db:
        vendor = db.query(Vendor).get(vendor_id)
        if not vendor or not vendor.qr_code_path or not os.path.exists(vendor.qr_code_path):
            flash("QR code not available for this vendor")
            return redirect(url_for("admin_dashboard"))

        return send_file(vendor.qr_code_path, as_attachment=True, download_name=f"vendor_{vendor.entity_name.replace(' ', '_')}.png")

# ---------------- Download All Vendor QR ---------------- #
@app.route("/admin/download_qr_codes")
def download_qr_codes():
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))

    qr_dir = os.path.join(os.path.dirname(__file__), "uploads", "qrcodes")
    if not os.path.exists(qr_dir):
        flash("No QR codes available")
        return redirect(url_for("admin_dashboard"))

    download_dir = os.path.join(os.path.dirname(__file__), "downloads")
    os.makedirs(download_dir, exist_ok=True)
    zip_path = os.path.join(download_dir, "vendor_qrcodes.zip")
    
    memory_file = io.BytesIO()
    with zipfile.ZipFile(memory_file, "w") as zf:
        for file in os.listdir(qr_dir):
            file_path = os.path.join(qr_dir, file)
            if os.path.isfile(file_path):
                zf.write(file_path, file)
    memory_file.seek(0)
    
    with open(zip_path, "wb") as f:
        f.write(memory_file.getvalue())
    
    return send_file(zip_path, download_name="vendor_qrcodes.zip", as_attachment=True)

# ---------------- Add Admin ---------------- #
@app.route("/admin/add_admin", methods=["GET", "POST"])
def add_admin():
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))

    if request.method == "POST":
        admin_name = request.form["admin_name"]
        admin_email = request.form["admin_email"]
        admin_password = request.form["admin_password"]
        admin_role = request.form["admin_role"]
        
        # Generate username from email (before @)
        username = admin_email.split('@')[0]
        
        with Session(engine) as db:
            try:
                admin = Admin(
                    username=username,
                    password=generate_password_hash(admin_password),
                    name=admin_name,
                    email=admin_email,
                    role=admin_role
                )
                db.add(admin)
                db.commit()
                flash(f"Administrator '{admin_name}' added successfully!")
                return redirect(url_for("admin_dashboard"))
            except IntegrityError:
                db.rollback()
                flash("Error: Username or email already exists!")
                return redirect(url_for("admin_dashboard"))

    return redirect(url_for("admin_dashboard"))

@app.route("/admin/delete_admin", methods=["POST"])
def delete_admin():
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))
    
    admin_id = request.form.get("admin_id")
    
    if not admin_id:
        flash("Admin ID is required")
        return redirect(url_for("admin_dashboard"))
    
    with Session(engine) as db:
        try:
            admin_to_delete = db.query(Admin).filter(Admin.id == admin_id).first()
            if admin_to_delete:
                admin_name = admin_to_delete.name or admin_to_delete.username
                db.delete(admin_to_delete)
                db.commit()
                flash(f"Administrator '{admin_name}' deleted successfully!")
            else:
                flash("Administrator not found")
        except Exception as e:
            db.rollback()
            flash(f"Error deleting administrator: {str(e)}")
    
    return redirect(url_for("admin_dashboard"))

@app.route("/admin/reset_password", methods=["POST"])
def reset_admin_password():
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))
    
    admin_id = request.form.get("admin_id")
    new_password = request.form.get("new_password")
    
    if not admin_id or not new_password:
        flash("Admin ID and new password are required")
        return redirect(url_for("admin_dashboard"))
    
    with Session(engine) as db:
        try:
            admin = db.query(Admin).filter(Admin.id == admin_id).first()
            if admin:
                admin.password = generate_password_hash(new_password)
                db.commit()
                admin_name = admin.name or admin.username
                flash(f"Password reset successfully for '{admin_name}'!")
            else:
                flash("Administrator not found")
        except Exception as e:
            db.rollback()
            flash(f"Error resetting password: {str(e)}")
    
    return redirect(url_for("admin_dashboard"))

@app.route("/admin/delete_collector", methods=["POST"])
def delete_collector():
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))
    
    collector_id = request.form.get("collector_id")
    
    if not collector_id:
        flash("Collector ID is required")
        return redirect(url_for("manage_collectors"))
    
    with Session(engine) as db:
        try:
            collector_to_delete = db.query(Collector).filter(Collector.id == collector_id).first()
            if collector_to_delete:
                collector_name = collector_to_delete.collector_name
                db.delete(collector_to_delete)
                db.commit()
                flash(f"Collector '{collector_name}' deleted successfully!")
            else:
                flash("Collector not found")
        except Exception as e:
            db.rollback()
            flash(f"Error deleting collector: {str(e)}")
    
    return redirect(url_for("manage_collectors"))

# ---------------- Collector Auth ---------------- #
@app.route("/collector/login", methods=["GET", "POST"])
def collector_login():
    if request.method == "POST":
        mobile_number = request.form["mobile_number"]
        password = request.form["password"]

        with Session(engine) as db:
            collector = db.query(Collector).filter(Collector.mobile_number == mobile_number).first()
            if collector and check_password_hash(collector.password, password):
                session["collector_id"] = collector.id
                return redirect(url_for("collector_form"))
            else:
                flash("Invalid collector login details")
    return render_template("collector_login.html")

@app.route("/collector/logout")
def collector_logout():
    session.pop("collector_id", None)
    return redirect(url_for("home"))

# ---------------- Collector Form ---------------- #
@app.route("/collector_form")
def collector_form():
    if "collector_id" not in session:
        return redirect(url_for("collector_login"))

    vendor_id = request.args.get("vendor_id")
    with Session(engine) as db:
        vendor = db.query(Vendor).filter(Vendor.id == vendor_id).first() if vendor_id else None
        collector = db.query(Collector).get(session["collector_id"])

    return render_template("collector_form.html", vendor=vendor, collector=collector)

# ---------------- Get Vendor Details ---------------- #
@app.route("/get_vendor_details")
def get_vendor_details():
    vendor_id = request.args.get("vendor_id")
    if not vendor_id:
        return jsonify({"error": "Vendor ID required"}), 400
    with Session(engine) as db:
        vendor = db.query(Vendor).get(vendor_id)
        if not vendor:
            return jsonify({"error": "Vendor not found"}), 404
        return jsonify({
            "entity_name": vendor.entity_name,
            "phone_number": vendor.phone_number,
            "email_id": vendor.email_id,
            "zone": vendor.zone,
            "ward": vendor.ward,
            "address": vendor.address
        })

# ---------------- Collector Submit ---------------- #
@app.route("/collector_submit", methods=["POST"])
def collector_submit():
    if "collector_id" not in session:
        return redirect(url_for("collector_login"))

    vendor_id = request.form["vendor_id"]
    quantity = request.form["quantity"]
    location = request.form.get("location", "")
    photo = request.files.get("photo")
    
    # Get vendor details from form data
    entity_name = request.form.get("entity_name", "")
    phone_number = request.form.get("phone_number", "")
    email_id = request.form.get("email_id", "")
    zone = request.form.get("zone", "")
    ward = request.form.get("ward", "")
    address = request.form.get("address", "")

    # Validation
    if not vendor_id or not quantity or not location or not photo:
        flash("All fields are required")
        return redirect(url_for("collector_form"))

    # Validate quantity
    try:
        quantity_float = float(quantity)
        if quantity_float <= 0 or quantity_float > 1000:
            flash("Quantity must be between 0.01 and 1000 kg")
            return redirect(url_for("collector_form"))
    except ValueError:
        flash("Invalid quantity format")
        return redirect(url_for("collector_form"))

    photo_path = None
    if photo and allowed_file(photo.filename):
        upload_dir = "uploads"
        os.makedirs(upload_dir, exist_ok=True)
        photo_path = os.path.join(upload_dir, f"proof_{vendor_id}_{session['collector_id']}_{int(time.time())}.jpg")
        photo.save(photo_path)

    with Session(engine) as db:
        collector = db.query(Collector).get(session["collector_id"])
        if not collector:
            flash("Invalid collector")
            return redirect(url_for("collector_form"))

        submission = Submission(
            collector_id=session["collector_id"],
            vendor_id=vendor_id,
            quantity_kg=quantity_float,
            location=location,
            image_path=photo_path,
            zone=zone,
            ward=ward,
            entity_name=entity_name,
            vendor_phone=phone_number,
            vendor_email=email_id,
            vendor_address=address,
            collector_name=collector.collector_name,
            collector_mobile=collector.mobile_number,
            geo_lat=request.form.get("geo_lat", ""),
            geo_lon=request.form.get("geo_lon", "")
        )
        db.add(submission)
        db.commit()

        # Save to Excel with all details
        submission_dict = {
            "timestamp": submission.timestamp,
            "collector_id": submission.collector_id,
            "collector_name": submission.collector_name,
            "collector_mobile": submission.collector_mobile,
            "vendor_id": submission.vendor_id,
            "entity_name": submission.entity_name,
            "vendor_phone": submission.vendor_phone,
            "vendor_email": submission.vendor_email,
            "zone": submission.zone,
            "ward": submission.ward,
            "vendor_address": submission.vendor_address,
            "quantity_kg": submission.quantity_kg,
            "location": submission.location,
            "image_path": submission.image_path,
            "geo_lat": submission.geo_lat,
            "geo_lon": submission.geo_lon
        }
        append_to_excel(submission_dict)

    flash("Submission saved successfully!")
    return redirect(url_for("success"))

# ---------------- Success Page ---------------- #
@app.route("/success")
def success():
    return render_template("success.html")

# ---------------- Reports ---------------- #
@app.route("/admin/reports")
def admin_reports():
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))
    
    with Session(engine) as db:
        # Get all submissions with related data
        submissions = db.query(Submission).order_by(Submission.timestamp.desc()).all()
        
        # Calculate summary statistics
        total_submissions = len(submissions)
        total_quantity = sum(sub.quantity_kg for sub in submissions if sub.quantity_kg)
        unique_collectors = len(set(sub.collector_id for sub in submissions))
        unique_vendors = len(set(sub.vendor_id for sub in submissions if sub.vendor_id))
        
        # Get recent submissions (last 10)
        recent_submissions = submissions[:10]
        
        # Get submissions by zone
        zone_stats = {}
        for sub in submissions:
            if sub.zone:
                if sub.zone not in zone_stats:
                    zone_stats[sub.zone] = {"count": 0, "quantity": 0}
                zone_stats[sub.zone]["count"] += 1
                zone_stats[sub.zone]["quantity"] += sub.quantity_kg or 0
    
    response = make_response(render_template("admin_reports.html", 
        submissions=submissions,
        recent_submissions=recent_submissions,
        total_submissions=total_submissions,
        total_quantity=total_quantity,
        unique_collectors=unique_collectors,
        unique_vendors=unique_vendors,
        zone_stats=zone_stats
    ))
    # Prevent caching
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
        flash("No Excel file available. Submissions will be created when collectors submit data.")
        return redirect(url_for("admin_reports"))
    
    return send_file(excel_file, as_attachment=True, download_name=f"waste_collection_reports_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx")

# ---------------- Static Files ---------------- #
@app.route('/static/<path:filename>')
def static_files(filename):
    return send_from_directory('static', filename)

if __name__ == "__main__":
    app.run(debug=True)
