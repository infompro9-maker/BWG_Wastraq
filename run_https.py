#!/usr/bin/env python3
"""
Run Flask app with HTTPS for development
This allows geolocation API to work properly
"""

from app import app

if __name__ == '__main__':
    print("Starting Flask app with HTTPS...")
    print("Access the app at: https://localhost:5000")
    print("Note: You may need to accept the self-signed certificate in your browser")
    
    # Use Flask's built-in adhoc SSL context
    app.run(
        host='0.0.0.0',
        port=5000,
        ssl_context='adhoc',  # Flask will create a self-signed certificate
        debug=True
    )
