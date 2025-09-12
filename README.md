# 🏢 Namma Mysore Foundation Waste Management System

A comprehensive waste management system for municipal administration and waste collection operations.

## 🚀 Quick Start

### Option 1: Automatic Setup (Recommended)
```bash
python setup.py
```

### Option 2: Manual Setup
```bash
# Install dependencies
pip install -r requirements.txt

# Navigate to backend directory
cd backend

# Run the application
python app.py
```

## 🌐 Access the Application

Once the application is running, open your browser and go to:
- **Main Portal**: http://127.0.0.1:5000
- **Admin Portal**: http://127.0.0.1:5000/admin/login
- **Collector Portal**: http://127.0.0.1:5000/collector/login

## 🔐 Default Login Credentials

### Administrator
- **Username**: admin
- **Password**: admin123

### Collector
- **Mobile**: 100
- **Password**: collector123

## 📋 Features

### Administrator Features
- ✅ Dashboard with comprehensive analytics
- ✅ Manage vendors and collectors
- ✅ Generate QR codes for vendors
- ✅ View detailed reports and analytics
- ✅ Export data to Excel
- ✅ Admin management

### Collector Features
- ✅ Mobile-friendly collection form
- ✅ QR code scanning for vendor identification
- ✅ Photo capture for proof of collection
- ✅ GPS location tracking
- ✅ Real-time data submission

### Vendor Management
- ✅ Vendor registration and management
- ✅ QR code generation and download
- ✅ Zone and ward assignment
- ✅ Contact information management

## 🛠️ Technical Requirements

- **Python**: 3.8 or higher
- **Database**: SQLite (included)
- **Dependencies**: All listed in `requirements.txt`

## 📦 Dependencies

The application uses the following key packages:
- **Flask**: Web framework
- **SQLAlchemy**: Database ORM
- **Pandas**: Data processing
- **QRCode**: QR code generation
- **Pillow**: Image processing
- **OpenPyXL**: Excel file handling

## 🔧 Configuration

The application uses SQLite database by default. The database file (`waste_management.db`) will be created automatically when you first run the application.

## 📁 Project Structure

```
waste_management/
├── backend/
│   ├── app.py              # Main Flask application
│   ├── database.py         # Database configuration
│   ├── models.py           # SQLAlchemy models
│   ├── utils.py            # Utility functions
│   ├── templates/          # HTML templates
│   ├── uploads/            # File uploads
│   └── static/             # Static files (CSS, JS, images)
├── requirements.txt        # Python dependencies
├── setup.py               # Setup script
└── README.md              # This file
```

## 🚨 Troubleshooting

### Common Issues

1. **Port already in use**: Change the port in `app.py` or kill the existing process
2. **Database errors**: Delete `waste_management.db` and restart the application
3. **Missing dependencies**: Run `pip install -r requirements.txt`

### Getting Help

If you encounter any issues:
1. Check that all dependencies are installed
2. Ensure you're running from the correct directory
3. Check the console output for error messages

## 📄 License

© 2024 Namma Mysore Foundation. All rights reserved.

---

**Made with ❤️ for Namma Mysore Foundation**