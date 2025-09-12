@echo off
echo Starting Waste Management System...
echo.

REM Check if virtual environment exists
if not exist "venv\Scripts\activate.bat" (
    echo Creating virtual environment...
    python -m venv venv
)

REM Activate virtual environment
echo Activating virtual environment...
call venv\Scripts\activate.bat

REM Install requirements if needed
echo Installing requirements...
pip install -r requirements.txt

REM Create necessary directories
if not exist "backend\uploads" mkdir backend\uploads
if not exist "backend\uploads\qrcodes" mkdir backend\uploads\qrcodes
if not exist "backend\downloads" mkdir backend\downloads

REM Start the Flask application
echo.
echo Starting Flask application...
echo Open your browser and go to: http://localhost:5000
echo Default admin login: admin / admin123
echo.
cd backend
python app.py

pause

