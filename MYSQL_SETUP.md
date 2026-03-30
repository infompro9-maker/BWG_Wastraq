# MySQL Database Setup Guide

## Overview
The waste management system is now configured to use MySQL database with automatic fallback to SQLite. This ensures the system works immediately while allowing for MySQL integration when ready.

## Current Status
- ✅ **Working**: System currently uses SQLite database (fallback mode)
- ⚠️ **MySQL**: Ready for MySQL integration when connection is established

## MySQL Setup Instructions

### 1. Install MySQL Server
Make sure MySQL server is installed and running on your system.

### 2. Configure MySQL Access
Open MySQL Command Line Client or MySQL Workbench and run:

```sql
-- Option 1: Create dedicated user (Recommended)
CREATE DATABASE IF NOT EXISTS NMF CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER IF NOT EXISTS 'nmf_user'@'localhost' IDENTIFIED BY 'nmf_password';
GRANT ALL PRIVILEGES ON NMF.* TO 'nmf_user'@'localhost';
FLUSH PRIVILEGES;

-- Option 2: Use root user with password
ALTER USER 'root'@'localhost' IDENTIFIED BY 'root';
FLUSH PRIVILEGES;
```

### 3. Update .env File
Update the `.env` file in the project root with your MySQL credentials:

```env
# For dedicated user
DB_USER=nmf_user
DB_PASSWORD=nmf_password

# OR for root user
DB_USER=root
DB_PASSWORD=root
```

### 4. Test Connection
Run the Flask application. If MySQL connection is successful, you'll see:
```
✅ Using MySQL database
✅ All tables created successfully in MYSQL
```

If MySQL connection fails, the system will automatically fall back to SQLite:
```
⚠️ MySQL connection failed: [error message]
✅ Falling back to SQLite database
✅ All tables created successfully in SQLITE
```

## Features

### Automatic Database Creation
- Creates `NMF` database automatically if it doesn't exist
- Creates all required tables automatically
- No manual SQL queries needed

### Automatic Table Creation
The system automatically creates these tables:
- `admins` - System administrators
- `vendors` - Waste vendors
- `collectors` - Waste collectors  
- `submissions` - Collection submissions

### Data Migration
When switching from SQLite to MySQL, all existing data will be automatically migrated.

## Environment Variables

The `.env` file contains:
```env
DATABASE_URL=mysql+pymysql://root:root@127.0.0.1:3306/nmf_waste_collection
DB_HOST=127.0.0.1
DB_PORT=3306
DB_USER=root
DB_PASSWORD=root
DB_NAME=nmf_waste_collection
SECRET_KEY=your-secret-key-here-change-in-production
FLASK_ENV=development
```

## Troubleshooting

### Connection Issues
1. **Access Denied**: Check username/password in `.env` file
2. **Connection Refused**: Ensure MySQL server is running
3. **Port Issues**: Verify MySQL is running on port 3306

### Database Issues
1. **Tables Not Created**: Check database permissions
2. **Data Migration**: Ensure SQLite database exists in backend folder

## Production Notes
- Change `SECRET_KEY` in `.env` file for production
- Use strong passwords for MySQL users
- Consider using dedicated MySQL user instead of root
- Enable SSL for production MySQL connections

