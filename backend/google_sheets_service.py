import os
import json
from datetime import datetime
from google.oauth2 import service_account
from googleapiclient.discovery import build
import pytz

class GoogleSheetsService:
    def __init__(self):
        # Path to the credentials file
        self.credentials_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'Creds.json')
        self.spreadsheet_id = None  # Will be set when we get the spreadsheet ID
        self.service = None
        self._initialize_service()
    
    def _initialize_service(self):
        """Initialize the Google Sheets service"""
        try:
            # Load credentials from the JSON file
            credentials = service_account.Credentials.from_service_account_file(
                self.credentials_path,
                scopes=['https://www.googleapis.com/auth/spreadsheets']
            )
            
            # Build the service
            self.service = build('sheets', 'v4', credentials=credentials)
            print("Google Sheets service initialized successfully")
            
        except Exception as e:
            print(f"Error initializing Google Sheets service: {e}")
            self.service = None
    
    def set_spreadsheet_id(self, spreadsheet_id):
        """Set the Google Sheets spreadsheet ID"""
        self.spreadsheet_id = spreadsheet_id
    
    def append_submission_data(self, submission_data):
        """Append submission data to Google Sheets"""
        if not self.service:
            print("❌ Google Sheets service not initialized")
            return False
        
        if not self.spreadsheet_id:
            print("❌ Google Sheets spreadsheet ID not set")
            return False
        
        print(f"📊 Preparing to append data to Google Sheets...")
        print(f"📊 Spreadsheet ID: {self.spreadsheet_id}")
        
        try:
            # Convert timestamp to IST format
            ist = pytz.timezone('Asia/Kolkata')
            if isinstance(submission_data['timestamp'], str):
                timestamp = datetime.fromisoformat(submission_data['timestamp'].replace('Z', '+00:00'))
            else:
                timestamp = submission_data['timestamp']
            
            # Convert to IST
            timestamp_ist = timestamp.astimezone(ist)
            formatted_timestamp = timestamp_ist.strftime('%Y-%m-%d %H:%M:%S')
            
            # Helper function to ensure whole numbers for quantity only
            def format_as_integer(value):
                """Convert value to integer if it's a number, otherwise return as string"""
                if value is None or value == '':
                    return ''
                try:
                    # Try to convert to float first, then to int
                    float_val = float(value)
                    int_val = int(float_val)
                    return int_val  # Return as integer, not string
                except (ValueError, TypeError):
                    return str(value) if value else ''
            
            # Helper function to keep GPS coordinates as real numbers
            def format_as_float(value):
                """Convert value to float for GPS coordinates, otherwise return as string"""
                if value is None or value == '':
                    return ''
                try:
                    float_val = float(value)
                    return float_val  # Return as float for GPS precision
                except (ValueError, TypeError):
                    return str(value) if value else ''
            
            # Prepare the row data according to the current Google Sheets headers
            row_data = [
                        formatted_timestamp,  # A: Timestamp
                        format_as_integer(submission_data.get('collector_id', '')),  # B: Collector ID
                        submission_data.get('collector_name', ''),  # C: Collector Name
                        submission_data.get('collector_mobile', ''),  # D: Collector Mobile
                        submission_data.get('entity_name', ''),  # E: Entity Name
                        submission_data.get('vendor_permanent_phone_number', ''),  # F: Vendor_Permanent_Phone_Number
                        submission_data.get('vendor_permanent_whatsapp_number', ''),  # G: Vendor_Permanent_Whatsapp_Number
                        submission_data.get('vendor_email', ''),  # H: Vendor Email
                        submission_data.get('vendor_gstin', ''),  # I: vendor_gstin
                        submission_data.get('vendor_trade_license', ''),  # J: vendor_trade_lisence
                        str(submission_data.get('vendor_trade_license_validity_date', '')),  # K: vendor_trade_lisence_validity_date
                        submission_data.get('zone', ''),  # L: Zone
                        submission_data.get('ward', ''),  # M: Ward
                        submission_data.get('vendor_address', ''),  # N: Vendor Address
                        submission_data.get('type_of_waste', ''),  # O: type_of_waste
                        format_as_float(submission_data.get('quantity_kg', '')),  # P: Quantity in KG
                        submission_data.get('location', ''),  # Q: Location
                        submission_data.get('pin_code_number', ''),  # R: pin_code_number
                        submission_data.get('image_path', ''),  # S: Image Path
                        format_as_float(submission_data.get('geo_lat', '')),  # T: Geo Lat
                        format_as_float(submission_data.get('geo_lon', ''))   # U: Geo Lan
                    ]

            
            # Append the row to the sheet
            body = {
                'values': [row_data]
            }
            
            result = self.service.spreadsheets().values().append(
                spreadsheetId=self.spreadsheet_id,
                range='Sheet1!A:U',  # Append to columns A through U (21 columns)
                valueInputOption='RAW',
                insertDataOption='INSERT_ROWS',
                body=body
            ).execute()
            
            # Format numeric columns to display as whole numbers
            self._format_numeric_columns()
            
            updated_rows = result.get('updates', {}).get('updatedRows', 0)
            print(f"✅ Successfully appended data to Google Sheets. Updated {updated_rows} rows")
            return True
            
        except Exception as e:
            print(f"❌ Error appending data to Google Sheets: {e}")
            print(f"❌ Error type: {type(e).__name__}")
            return False
    
    def _format_numeric_columns(self):
        """Format numeric columns appropriately - integers for quantity, decimals for GPS"""
        try:
            requests = []
            
            # Format Collector ID (B) as integer
            integer_columns = ['B']  # Only Collector ID as integer
            
            for column in integer_columns:
                request = {
                    'repeatCell': {
                        'range': {
                            'sheetId': 0,  # Assuming Sheet1 is the first sheet
                            'startRowIndex': 0,
                            'endRowIndex': 1000,  # Format up to 1000 rows
                            'startColumnIndex': ord(column) - ord('A'),
                            'endColumnIndex': ord(column) - ord('A') + 1
                        },
                        'cell': {
                            'userEnteredFormat': {
                                'numberFormat': {
                                    'type': 'NUMBER',
                                    'pattern': '0'  # Whole numbers (no decimals)
                                }
                            }
                        },
                        'fields': 'userEnteredFormat.numberFormat'
                    }
                }
                requests.append(request)
            
            # Format Quantity (P) and GPS coordinates (T, U) as decimals for precision
            decimal_columns = ['P', 'T', 'U']  # Quantity in KG and GPS coordinates as decimals
            
            for column in decimal_columns:
                request = {
                    'repeatCell': {
                        'range': {
                            'sheetId': 0,  # Assuming Sheet1 is the first sheet
                            'startRowIndex': 0,
                            'endRowIndex': 1000,  # Format up to 1000 rows
                            'startColumnIndex': ord(column) - ord('A'),
                            'endColumnIndex': ord(column) - ord('A') + 1
                        },
                        'cell': {
                            'userEnteredFormat': {
                                'numberFormat': {
                                    'type': 'NUMBER',
                                    'pattern': '0.000000'  # GPS coordinates with 6 decimal places
                                }
                            }
                        },
                        'fields': 'userEnteredFormat.numberFormat'
                    }
                }
                requests.append(request)
            
            # Apply the formatting
            if requests:
                body = {'requests': requests}
                self.service.spreadsheets().batchUpdate(
                    spreadsheetId=self.spreadsheet_id,
                    body=body
                ).execute()
                print("Successfully formatted columns: integers for collector ID, decimals for quantity and GPS coordinates")
                
        except Exception as e:
            print(f"Error formatting numeric columns: {e}")
    
    def test_connection(self):
        """Test the connection to Google Sheets"""
        if not self.service:
            return False, "Service not initialized"
        
        try:
            # Try to get spreadsheet metadata
            spreadsheet = self.service.spreadsheets().get(spreadsheetId=self.spreadsheet_id).execute()
            return True, f"Connected to spreadsheet: {spreadsheet.get('properties', {}).get('title', 'Unknown')}"
        except Exception as e:
            return False, f"Connection test failed: {e}"

# Global instance
google_sheets_service = GoogleSheetsService()

