import os
from datetime import datetime
from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
import pytz

class GoogleSheetsService:
    def __init__(self):
        # Path to the credentials file
        self.credentials_path = os.path.join(os.path.dirname(__file__), 'Creds.json')
        self.spreadsheet_id = None
        self.sheets_service = None
        self.drive_service = None
        self._initialize_services()
    
    def _initialize_services(self):
        """Initialize both Google Sheets and Drive services"""
        try:
            credentials = service_account.Credentials.from_service_account_file(
                self.credentials_path,
                scopes=[
                    'https://www.googleapis.com/auth/spreadsheets',
                    'https://www.googleapis.com/auth/drive'
                ]
            )
            
            self.sheets_service = build('sheets', 'v4', credentials=credentials)
            self.drive_service = build('drive', 'v3', credentials=credentials)
            print("✅ Google Sheets and Drive services initialized successfully")
            print(f"✅ Using credentials from: {self.credentials_path}")
            
        except Exception as e:
            print(f"❌ Error initializing services: {e}")
            self.sheets_service = None
            self.drive_service = None
    
    def set_spreadsheet_id(self, spreadsheet_id):
        """Set the Google Sheets spreadsheet ID"""
        self.spreadsheet_id = spreadsheet_id
        print(f"✅ Spreadsheet ID set to: {spreadsheet_id}")
    
    def upload_to_drive(self, image_path):
        """Upload image to Google Drive folder"""
        try:
            if not os.path.exists(image_path):
                print(f"❌ Image not found: {image_path}")
                return None
            
            file_name = os.path.basename(image_path)
            print(f"📤 Uploading to Drive: {file_name}")
            
            # Your Namma-Mysore-Photos folder ID
            FOLDER_ID = "1NScObYEfymlqdDMR8DPxyBr71yaTPY_l"
            
            # Check if file already exists in Drive
            response = self.drive_service.files().list(
                q=f"name='{file_name}' and '{FOLDER_ID}' in parents and trashed=false",
                fields="files(id, name)"
            ).execute()
            
            files = response.get('files', [])
            
            if files:
                # File exists, use existing file
                file_id = files[0]['id']
                print(f"✅ File already exists in Drive with ID: {file_id}")
            else:
                # Upload new file to your folder
                file_metadata = {
                    'name': file_name,
                    'parents': [FOLDER_ID]
                }
                
                media = MediaFileUpload(image_path, mimetype='image/jpeg', resumable=True)
                
                file = self.drive_service.files().create(
                    body=file_metadata,
                    media_body=media,
                    fields='id'
                ).execute()
                
                file_id = file.get('id')
                print(f"✅ Uploaded new file to Drive with ID: {file_id}")
            
            # Make file publicly accessible
            try:
                permissions = self.drive_service.permissions().list(
                    fileId=file_id,
                    fields="permissions(id, type)"
                ).execute()
                
                already_public = any(p.get('type') == 'anyone' for p in permissions.get('permissions', []))
                
                if not already_public:
                    permission = {
                        'type': 'anyone',
                        'role': 'reader'
                    }
                    self.drive_service.permissions().create(
                        fileId=file_id,
                        body=permission
                    ).execute()
                    print(f"✅ Made file publicly accessible")
                else:
                    print(f"✅ File already public")
            except Exception as e:
                print(f"⚠️ Permission error: {e}")
            
            # Return direct URL for Google Sheets
            drive_url = f"https://drive.google.com/uc?export=view&id={file_id}"
            return drive_url
            
        except Exception as e:
            print(f"❌ Upload failed: {e}")
            return None
    
    def append_submission_data(self, submission_data):
        """Append submission data to Google Sheets with 35 columns matching your format"""
        if not self.sheets_service or not self.drive_service:
            print("❌ Services not initialized")
            return False
        
        if not self.spreadsheet_id:
            print("❌ Spreadsheet ID not set")
            return False
        
        try:
            print("\n" + "="*50)
            print("📝 Preparing to append data to Google Sheets...")
            print(f"Spreadsheet ID: {self.spreadsheet_id}")
            print(f"Received data keys: {list(submission_data.keys())}")
            
            # Convert timestamp to IST
            ist = pytz.timezone('Asia/Kolkata')
            if isinstance(submission_data['timestamp'], str):
                timestamp = datetime.fromisoformat(submission_data['timestamp'].replace('Z', '+00:00'))
            else:
                timestamp = submission_data['timestamp']
            
            timestamp_ist = timestamp.astimezone(ist)
            formatted_timestamp = timestamp_ist.strftime('%Y-%m-%d %H:%M:%S')
            print(f"✅ Timestamp: {formatted_timestamp}")
            
            # Base URL for server images
            base_url = "https://nmfwastecollection.in"
            
            # ===== HANDLE MULTIPLE IMAGES - FIX FOR GOOGLE SHEETS =====
            multiple_images = submission_data.get('multiple_image_paths', '')
            image_list = [img.strip() for img in multiple_images.split(',') if img.strip()] if multiple_images else []
            
            # Also check for individual image_path if multiple_images is empty
            if not image_list and submission_data.get('image_path'):
                image_list = [submission_data.get('image_path')]
            
            print(f"📸 Found {len(image_list)} images")
            
            # FIX: Create a single column with ALL images as plain text (not HYPERLINK formula)
            # Google Sheets will automatically convert URLs to clickable links
            image_urls = []
            for img_path in image_list:
                clean_filename = os.path.basename(img_path.replace('\\', '/'))
                img_url = f"{base_url}/uploads/{clean_filename}"
                image_urls.append(img_url)
            
            # Join all URLs with comma and space for better readability
            image_column_value = ", ".join(image_urls) if image_urls else "No Images"
            
            # ===== EXACTLY 35 COLUMNS MATCHING YOUR SHEET =====
            row_data = [
                # A: Timestamp
                formatted_timestamp,
                # B: Collector Custom_ID
                submission_data.get('collector_custom_id', ''),
                # C: Vendor Custom_ID
                submission_data.get('vendor_custom_id', ''),
                # D: Collector Name
                submission_data.get('collector_name', ''),
                # E: Collector Mobile
                submission_data.get('collector_mobile', ''),
                # F: Registered Entity Name
                submission_data.get('registered_entity_name', ''),
                # G: Business Name
                submission_data.get('business_name', ''),
                # H: Vendor_Permanent_Phone_Number
                submission_data.get('vendor_permanent_phone_number', ''),
                # I: Vendor_Permanent_Whatsapp_Number
                submission_data.get('vendor_permanent_whatsapp_number', ''),
                # J: Vendor Email
                submission_data.get('vendor_email', ''),
                # K: vendor_gstin
                "NONE" if not submission_data.get('vendor_gstin') else submission_data.get('vendor_gstin'),
                # L: vendor_trade_lisence
                "NONE" if not submission_data.get('vendor_trade_license') else submission_data.get('vendor_trade_license'),
                # M: vendor_trade_lisence_validity_date
                "NONE" if not submission_data.get('vendor_trade_licence_validity_date') else str(submission_data.get('vendor_trade_licence_validity_date')),
                # N: Zone
                submission_data.get('zone', ''),
                # O: Ward
                submission_data.get('ward', ''),
                # P: Vendor Address
                submission_data.get('vendor_address', ''),
                # Q: type_of_waste
                submission_data.get('type_of_waste', ''),
                # R: Location
                submission_data.get('location', ''),
                # S: pin_code_number
                submission_data.get('pin_code_number', ''),
                # T: Image Path (ALL IMAGES AS PLAIN URLs)
                image_column_value,
                # U: Geo Lat
                str(submission_data.get('geo_lat', '')),
                # V: Geo Lan
                str(submission_data.get('geo_lon', '')),
                # W: Manual Dry Waste Total (KG)
                str(submission_data.get('dry_waste_total', '0.0')),
                # X: Manual Wet Waste Total (KG)
                str(submission_data.get('wet_waste_total', '0.0')),
                # Y: Manual Total Quantity in KG
                str(float(submission_data.get('dry_waste_total', 0.0)) + float(submission_data.get('wet_waste_total', 0.0))),
                # Z: Auto Dry Waste Total (KG)
                str(submission_data.get('auto_dry_waste_total', '0.0')),
                # AA: Auto Wet Waste Total (KG)
                str(submission_data.get('auto_wet_waste_total', '0.0')),
                # AB: Auto Total Quantity in KG
                str(submission_data.get('auto_total', '0.0')),
                # AC: Dry Entries Count
                str(submission_data.get('dry_entries_count', '0')),
                # AD: Wet Entries Count
                str(submission_data.get('wet_entries_count', '0')),
                # AE: Revenue Tax Document
                "NONE" if not submission_data.get('revenue_tax_document_name') else submission_data.get('revenue_tax_document_name')
            ]
            
            # Verify we have 35 columns (A to AE)
            print(f"\n📊 Row data prepared with {len(row_data)} columns (A to AE)")
            print(f"✅ Column A: Timestamp")
            print(f"✅ Column T: Images - {len(image_list)} image URLs: {image_column_value[:100]}...")
            print(f"✅ Column W: Manual Dry Waste Total: {submission_data.get('dry_waste_total', '0.0')} KG")
            print(f"✅ Column X: Manual Wet Waste Total: {submission_data.get('wet_waste_total', '0.0')} KG")
            print(f"✅ Column Y: Manual Total: {float(submission_data.get('dry_waste_total', 0.0)) + float(submission_data.get('wet_waste_total', 0.0))} KG")
            print(f"✅ Column Z: Auto Dry Waste Total: {submission_data.get('auto_dry_waste_total', '0.0')} KG")
            print(f"✅ Column AA: Auto Wet Waste Total: {submission_data.get('auto_wet_waste_total', '0.0')} KG")
            print(f"✅ Column AB: Auto Total: {submission_data.get('auto_total', '0.0')} KG")
            print(f"✅ Column AC: Dry Entries Count: {submission_data.get('dry_entries_count', '0')}")
            print(f"✅ Column AD: Wet Entries Count: {submission_data.get('wet_entries_count', '0')}")
            print(f"✅ Column AE: Revenue Tax Document: {submission_data.get('revenue_tax_document_name', 'NONE')}")
            
            # Append to sheet - RANGE A:AE (35 columns)
            body = {'values': [row_data]}
            
            print("\n📤 Sending data to Google Sheets API...")
            
            result = self.sheets_service.spreadsheets().values().append(
                spreadsheetId=self.spreadsheet_id,
                range='Sheet1!A:AE',
                valueInputOption='USER_ENTERED',
                insertDataOption='INSERT_ROWS',
                body=body
            ).execute()
            
            updated_rows = result.get('updates', {}).get('updatedRows', 0)
            print(f"\n✅ SUCCESS! Added {updated_rows} row to Google Sheets")
            print(f"✅ Range updated: {result.get('updates', {}).get('updatedRange', 'Unknown')}")
            print("="*50 + "\n")
            
            return True
            
        except Exception as e:
            print(f"❌ ERROR: {e}")
            import traceback
            traceback.print_exc()
            print("="*50 + "\n")
            return False
    
    def test_connection(self):
        """Test the connection to Google Sheets and Drive"""
        if not self.sheets_service:
            return False, "Services not initialized"
        
        try:
            # Test Sheets
            spreadsheet = self.sheets_service.spreadsheets().get(
                spreadsheetId=self.spreadsheet_id
            ).execute()
            
            # Test Drive - try to access your folder
            folder_id = "1NScObYEfymlqdDMR8DPxyBr71yaTPY_l"
            folder = self.drive_service.files().get(fileId=folder_id, fields="name").execute()
            print(f"✅ Successfully accessed Drive folder: {folder.get('name')}")
            
            return True, f"✅ Connected to: {spreadsheet.get('properties', {}).get('title')} (35 columns A:AE ready)"
        except Exception as e:
            return False, f"❌ Connection failed: {e}"

# Global instance
google_sheets_service = GoogleSheetsService()