import os
import pymysql
import atexit
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker, declarative_base
from sqlalchemy.pool import QueuePool
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()
# DB_HOST = os.getenv('DB_HOST', '68.178.161.186')
# DB_PORT = int(os.getenv('DB_PORT', 3306))
# DB_USER = os.getenv('DB_USER', 'admin_nmf_db_D')
# DB_PASSWORD = os.getenv('DB_PASSWORD', 'Stem$#db2025')
# DB_NAME = os.getenv('DB_NAME', 'admin_nmf_db_D')
# Database Configuration
DB_HOST = os.getenv('DB_HOST', '127.0.0.1')
DB_PORT = int(os.getenv('DB_PORT', 3306))
DB_USER = os.getenv('DB_USER', 'root')
DB_PASSWORD = os.getenv('DB_PASSWORD', 'root')
DB_NAME = os.getenv('DB_NAME', 'nmff')
# DB_HOST = os.getenv('DB_HOST', '103.118.17.227')
# DB_PORT = int(os.getenv('DB_PORT', 3306))
# DB_USER = os.getenv('DB_USER', 'ourtestzone_nmgtest')
# DB_PASSWORD = os.getenv('DB_PASSWORD', 'Nmf$#db2026')
# DB_NAME = os.getenv('DB_NAME', 'nmftest')

def get_database_url():
    """Get database URL, try MySQL first, fallback to SQLite"""
    try:
        # URL encode the password to handle special characters like @
        import urllib.parse
        encoded_password = urllib.parse.quote_plus(DB_PASSWORD)
        mysql_url = f"mysql+pymysql://{DB_USER}:{encoded_password}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
        
        # Test MySQL connection
        test_engine = create_engine(mysql_url, echo=False)
        with test_engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        
        print(f"✅ Using MySQL database: {DB_HOST}:{DB_PORT}/{DB_NAME}")
        return mysql_url, 'mysql'
        
    except Exception as e:
        print(f"⚠️ MySQL connection failed: {e}")
        print("📁 Falling back to SQLite database")
        
        # Fallback to SQLite
        db_path = os.path.join(os.path.dirname(__file__), 'waste_management.db')
        sqlite_url = f"sqlite:///{db_path}"
        print(f"✅ Using SQLite database: {db_path}")
        return sqlite_url, 'sqlite'

def create_database_if_not_exists():
    """Create the database if it doesn't exist (MySQL only)"""
    try:
        # Connect to MySQL server (without specifying database)
        connection = pymysql.connect(
            host=DB_HOST,
            port=DB_PORT,
            user=DB_USER,
            password=DB_PASSWORD,
            charset='utf8mb4'
        )
        
        with connection.cursor() as cursor:
            # Create database if it doesn't exist
            cursor.execute(f"CREATE DATABASE IF NOT EXISTS {DB_NAME} CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
            print(f"✅ Database '{DB_NAME}' created or already exists")
        
        connection.close()
        return True
        
    except Exception as e:
        print(f"❌ Error creating MySQL database: {e}")
        return False

# Get database URL and type
DATABASE_URL, DB_TYPE = get_database_url()

# ✅ PRODUCTION ENGINE WITH CONNECTION POOLING
if DB_TYPE == 'mysql':
    # MySQL engine with connection pooling
    engine = create_engine(
        DATABASE_URL,
        pool_size=10,              # Keep 10 connections open
        max_overflow=20,            # Allow up to 20 extra connections during peak
        pool_timeout=30,             # Wait 30 seconds for a connection
        pool_recycle=3600,           # Recycle connections after 1 hour
        pool_pre_ping=True,          # Test connection before using (prevents stale connections)
        poolclass=QueuePool,         # Use QueuePool for connection pooling
        echo=False                    # Set to True only for debugging
    )
    print("✅ MySQL engine configured with connection pooling")
else:
    # SQLite engine (no pooling needed)
    engine = create_engine(
        DATABASE_URL,
        connect_args={"check_same_thread": False},  # Allow multi-threading for SQLite
        echo=False
    )
    print("✅ SQLite engine configured")

# Create session factory
from sqlalchemy.orm import scoped_session
SessionLocal = scoped_session(sessionmaker(bind=engine))
Base = declarative_base()

def create_tables():
    """Create all tables in the database"""
    try:
        # Import models to ensure they're registered
        from models import Admin, Vendor, Collector, Submission, VehicleDetails, GPSTracking, VehicleDistanceSummary
        
        # Create database if using MySQL
        if DB_TYPE == 'mysql':
            create_database_if_not_exists()
        
        # Create all tables (only if they don't exist)
        print("📦 Creating tables if they don't exist...")
        Base.metadata.create_all(bind=engine)
        print(f"✅ All tables created successfully in {DB_TYPE.upper()}")
        return True
        
    except Exception as e:
        print(f"❌ Error creating tables: {e}")
        return False

# Create tables after engine is created
create_tables()

# ✅ CLEANUP FUNCTION - Dispose engine connections on shutdown
def dispose_engine():
    """Dispose of the engine connections on shutdown"""
    print("🔄 Disposing database engine connections...")
    engine.dispose()
    print("✅ Database connections cleaned up")

# Register cleanup with atexit
atexit.register(dispose_engine)

# ✅ HELPER FUNCTION - Get a new session
def get_session():
    """Get a new database session"""
    return SessionLocal()

# ✅ HELPER FUNCTION - Test database connection
def test_connection():
    """Test if database connection is working"""
    try:
        with SessionLocal() as session:
            session.execute(text("SELECT 1")).scalar()
        return True, "Database connection successful"
    except Exception as e:
        return False, f"Database connection failed: {e}"

print("🚀 Database module loaded successfully")