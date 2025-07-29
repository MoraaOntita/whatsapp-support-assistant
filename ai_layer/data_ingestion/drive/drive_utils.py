import io
from pathlib import Path
from typing import List, Dict, Union
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload
from google.oauth2 import service_account

def get_drive_service(service_account_file: Union[str, Path], scopes: List[str]):
    """Authenticate and return a Google Drive API service."""
    credentials = service_account.Credentials.from_service_account_file(
        str(service_account_file), scopes=scopes
    )
    return build("drive", "v3", credentials=credentials)

def fetch_drive_files(service, folder_id: str) -> List[Dict[str, str]]:
    """List all non-trashed files in a folder."""
    query = f"'{folder_id}' in parents and trashed = false"
    results = service.files().list(q=query, fields="files(id, name, mimeType)").execute()
    return results.get("files", [])

def download_file(service, request, dest_path: Path):
    """Download file from Google Drive."""
    fh = io.BytesIO()
    downloader = MediaIoBaseDownload(fh, request)
    done = False
    while not done:
        _, done = downloader.next_chunk()
    with dest_path.open("wb") as f:
        f.write(fh.getvalue())
