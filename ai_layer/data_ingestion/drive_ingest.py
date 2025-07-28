# ai_layer/data_ingestion/drive_ingest.py
import io
import yaml
from pathlib import Path
from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload

from docx import Document
from pptx import Presentation
from PyPDF2 import PdfReader

# === Load Config ===
CONFIG_PATH = Path(__file__).parent / "config.yaml"
with open(CONFIG_PATH) as f:
    config = yaml.safe_load(f)

drive_config = config['drive']
SERVICE_ACCOUNT_FILE = drive_config['service_account_file']
SCOPES = drive_config['scopes']
FOLDER_ID = drive_config['folder_id']
ARTIFACTS_DIR = Path(drive_config['artifacts_dir'])
ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)

# === Auth ===
credentials = service_account.Credentials.from_service_account_file(
    SERVICE_ACCOUNT_FILE, scopes=SCOPES)
service = build('drive', 'v3', credentials=credentials)

# === Fetch Files ===
query = f"'{FOLDER_ID}' in parents and trashed = false"
results = service.files().list(q=query, fields="files(id, name, mimeType)").execute()
files = results.get('files', [])

if not files:
    print("No files found.")
    exit()

print(f"✅ Found {len(files)} files.")

for file in files:
    file_id = file['id']
    file_name = file['name'].replace('/', '_').replace('\\', '_')
    mime_type = file['mimeType']

    print(f"\n🔍 Processing: {file_name} ({mime_type})")

    def download_file(request, dest_path):
        fh = io.BytesIO()
        downloader = MediaIoBaseDownload(fh, request)
        done = False
        while not done:
            _, done = downloader.next_chunk()
        with open(dest_path, "wb") as f:
            f.write(fh.getvalue())

    def extract_text_from_pdf(path):
        reader = PdfReader(path)
        return "\n".join(page.extract_text() or "" for page in reader.pages)

    def extract_text_from_docx(path):
        doc = Document(path)
        return "\n".join(para.text for para in doc.paragraphs)

    def extract_text_from_pptx(path):
        prs = Presentation(path)
        return "\n".join(shape.text for slide in prs.slides for shape in slide.shapes if hasattr(shape, "text"))

    output_txt = ARTIFACTS_DIR / f"{file_name}.txt"

    if mime_type == 'application/vnd.google-apps.document':
        req = service.files().export_media(fileId=file_id, mimeType='text/plain')
        download_file(req, output_txt)
        print(f"✅ Saved: {output_txt}")

    elif mime_type == 'application/vnd.openxmlformats-officedocument.wordprocessingml.document':
        temp_path = ARTIFACTS_DIR / f"{file_name}.docx"
        req = service.files().get_media(fileId=file_id)
        download_file(req, temp_path)
        with open(output_txt, "w", encoding="utf-8") as f:
            f.write(extract_text_from_docx(temp_path))
        temp_path.unlink()
        print(f"✅ Extracted & saved: {output_txt}")

    elif mime_type == 'application/vnd.google-apps.presentation':
        temp_path = ARTIFACTS_DIR / f"{file_name}.pdf"
        req = service.files().export_media(fileId=file_id, mimeType='application/pdf')
        download_file(req, temp_path)
        with open(output_txt, "w", encoding="utf-8") as f:
            f.write(extract_text_from_pdf(temp_path))
        temp_path.unlink()
        print(f"✅ Extracted & saved: {output_txt}")

    elif mime_type == 'application/vnd.openxmlformats-officedocument.presentationml.presentation':
        temp_path = ARTIFACTS_DIR / f"{file_name}.pptx"
        req = service.files().get_media(fileId=file_id)
        download_file(req, temp_path)
        with open(output_txt, "w", encoding="utf-8") as f:
            f.write(extract_text_from_pptx(temp_path))
        temp_path.unlink()
        print(f"✅ Extracted & saved: {output_txt}")

    elif mime_type == 'application/pdf':
        temp_path = ARTIFACTS_DIR / f"{file_name}.pdf"
        req = service.files().get_media(fileId=file_id)
        download_file(req, temp_path)
        with open(output_txt, "w", encoding="utf-8") as f:
            f.write(extract_text_from_pdf(temp_path))
        temp_path.unlink()
        print(f"✅ Extracted & saved: {output_txt}")

    else:
        print(f"⚠️ Skipped unsupported type: {mime_type}")
