# Configuration Guide

## Database Setup

### Option 1: SQLite (Easy Setup - Default)
The system will automatically use SQLite if no PostgreSQL is configured. No additional setup required.

### Option 2: PostgreSQL (Production)
1. Install PostgreSQL
2. Create database:
```sql
CREATE DATABASE waste_management_db;
```
3. Set environment variable:
```bash
set DATABASE_URL=postgresql+psycopg2://username:password@localhost:5432/waste_management_db
```

## Environment Variables

Create a `.env` file in the root directory:

```env
# Database Configuration
DATABASE_URL=postgresql+psycopg2://username:password@localhost:5432/waste_management_db

# Flask Configuration  
SECRET_KEY=your-secret-key-here
FLASK_ENV=development
FLASK_DEBUG=True
```

## Default Credentials

- **Admin Login**: `admin` / `admin123`
- **Database**: SQLite (automatic) or PostgreSQL (if configured)

## File Permissions

Ensure these directories are writable:
- `backend/uploads/`
- `backend/downloads/`
- `backend/uploads/qrcodes/`

