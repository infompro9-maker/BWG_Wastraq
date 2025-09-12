#!/usr/bin/env python3
"""
Setup script for Namma Mysore Foundation Waste Management System
"""

import subprocess
import sys
import os

def install_requirements():
    """Install all required packages from requirements.txt"""
    print("🚀 Installing required packages...")
    try:
        subprocess.check_call([sys.executable, "-m", "pip", "install", "-r", "requirements.txt"])
        print("✅ All packages installed successfully!")
        return True
    except subprocess.CalledProcessError as e:
        print(f"❌ Error installing packages: {e}")
        return False

def check_database():
    """Check if database file exists"""
    db_path = "backend/waste_management.db"
    if os.path.exists(db_path):
        print("✅ Database file found!")
        return True
    else:
        print("⚠️  Database file not found. It will be created when you first run the app.")
        return False

def main():
    """Main setup function"""
    print("=" * 60)
    print("🏢 Namma Mysore Foundation Waste Management System")
    print("=" * 60)
    
    # Check if we're in the right directory
    if not os.path.exists("backend"):
        print("❌ Please run this script from the project root directory!")
        print("   Make sure you're in the directory containing the 'backend' folder.")
        return
    
    # Install requirements
    if not install_requirements():
        return
    
    # Check database
    check_database()
    
    print("\n" + "=" * 60)
    print("🎉 Setup Complete!")
    print("=" * 60)
    print("\n📋 Next Steps:")
    print("1. Navigate to the backend directory:")
    print("   cd backend")
    print("\n2. Run the application:")
    print("   python app.py")
    print("\n3. Open your browser and go to:")
    print("   http://127.0.0.1:5000")
    print("\n🔐 Default Admin Login:")
    print("   Username: admin")
    print("   Password: admin123")
    print("\n" + "=" * 60)

if __name__ == "__main__":
    main()