import io
from pathlib import Path
from typing import List, Dict, Union
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload
from google.oauth2 import service_account
from googleapiclient.errors import HttpError

def get_drive_service(service_account_file: Union[str, Path], scopes: List[str]):
    """Authenticate and return a Google Drive API service."""
    credentials = service_account.Credentials.from_service_account_file(
        str(service_account_file), scopes=scopes
    )
    return build("drive", "v3", credentials=credentials)

def fetch_drive_files(service, folder_id: str) -> List[Dict[str, str]]:
    """
    Recursively list all non-trashed files inside folder_id and all its subfolders.
    Returns a list of dicts with keys: id, name, mimeType.
    """
    all_files = []

    query = f"'{folder_id}' in parents and trashed = false"
    page_token = None

    while True:
        response = service.files().list(
            q=query,
            fields="nextPageToken, files(id, name, mimeType)",
            pageToken=page_token
        ).execute()

        items = response.get("files", [])

        # Separate files and folders
        for item in items:
            if item["mimeType"] == "application/vnd.google-apps.folder":
                # Recursive call for subfolder
                try:
                    subfolder_files = fetch_drive_files(service, item["id"])
                    all_files.extend(subfolder_files)
                except HttpError as e:
                    # Log or handle errors, skip problematic folder
                    print(f"Error accessing folder {item['name']} ({item['id']}): {e}")
            else:
                # It's a file, add it
                all_files.append(item)

        page_token = response.get("nextPageToken", None)
        if not page_token:
            break

    return all_files


def download_file(service, request, dest_path: Path):
    """Download file from Google Drive."""
    fh = io.BytesIO()
    downloader = MediaIoBaseDownload(fh, request)
    done = False
    while not done:
        _, done = downloader.next_chunk()
    with dest_path.open("wb") as f:
        f.write(fh.getvalue())