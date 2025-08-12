import os
from google.oauth2 import service_account
from googleapiclient.discovery import build

# Path to your service account JSON key
SERVICE_ACCOUNT_FILE = 'ai_layer/indexing/data_ingestion/drive/lagosmums-digital-products-b707ca8133cd.json'

# Folder ID to list contents from
FOLDER_ID = '1RCP1_WBz_OkUxd3GkjzjqPamaoZsOoYY'

# Define the scopes required
SCOPES = ['https://www.googleapis.com/auth/drive.metadata.readonly']

def list_drive_folder_contents(folder_id):
    creds = service_account.Credentials.from_service_account_file(
        SERVICE_ACCOUNT_FILE, scopes=SCOPES)

    service = build('drive', 'v3', credentials=creds)

    query = f"'{folder_id}' in parents and trashed = false"

    page_token = None
    while True:
        response = service.files().list(
            q=query,
            spaces='drive',
            fields='nextPageToken, files(id, name, mimeType, fileExtension, size, createdTime, modifiedTime)',
            pageToken=page_token
        ).execute()

        files = response.get('files', [])
        if not files:
            print("No files found.")
        else:
            for file in files:
                type_str = "Folder" if file['mimeType'] == 'application/vnd.google-apps.folder' else "File"
                ext = file.get('fileExtension', '')
                size = file.get('size', 'N/A')
                created = file.get('createdTime', 'N/A')
                modified = file.get('modifiedTime', 'N/A')
                print(f"{type_str}: {file['name']} (ID: {file['id']})")
                print(f"   MIME type: {file['mimeType']}")
                print(f"   Extension: {ext}")
                print(f"   Size: {size} bytes")
                print(f"   Created: {created}")
                print(f"   Modified: {modified}")
                print()  # blank line for readability

        page_token = response.get('nextPageToken', None)
        if page_token is None:
            break

if __name__ == '__main__':
    list_drive_folder_contents(FOLDER_ID)
