from pathlib import Path
from data_ingestion.config_loader import load_config
from data_ingestion.drive.drive_utils import get_drive_service, fetch_drive_files, download_file
from data_ingestion.drive.file_extractors import extract_text_from_pdf, extract_text_from_docx, extract_text_from_pptx
from data_ingestion.logger import setup_logger

logger = setup_logger("drive_ingest")

def process_drive_documents(config_path: Path):
    config = load_config(config_path)
    drive_cfg = config["drive"]

    artifacts_dir = Path(drive_cfg["artifacts_dir"])
    artifacts_dir.mkdir(parents=True, exist_ok=True)

    try:
        service = get_drive_service(drive_cfg["service_account_file"], drive_cfg["scopes"])
        files = fetch_drive_files(service, drive_cfg["folder_id"])

        if not files:
            logger.info("No files found.")
            return

        logger.info(f"Found {len(files)} file(s).")

        for file in files:
            process_file(service, file, artifacts_dir)

    except Exception as e:
        logger.error(f"Unexpected error: {e}", exc_info=True)

def process_file(service, file: dict, output_dir: Path):
    file_id = file["id"]
    file_name = file["name"].replace("/", "_").replace("\\", "_")
    mime_type = file["mimeType"]
    output_txt = output_dir / f"{file_name}.txt"

    try:
        logger.info(f"Processing: {file_name} ({mime_type})")

        if mime_type == "application/vnd.google-apps.document":
            req = service.files().export_media(fileId=file_id, mimeType="text/plain")
            download_file(service, req, output_txt)

        elif mime_type == "application/vnd.openxmlformats-officedocument.wordprocessingml.document":
            temp = output_dir / f"{file_name}.docx"
            req = service.files().get_media(fileId=file_id)
            download_file(service, req, temp)
            output_txt.write_text(extract_text_from_docx(temp), encoding="utf-8")
            temp.unlink()

        elif mime_type == "application/vnd.google-apps.presentation":
            temp = output_dir / f"{file_name}.pdf"
            req = service.files().export_media(fileId=file_id, mimeType="application/pdf")
            download_file(service, req, temp)
            output_txt.write_text(extract_text_from_pdf(temp), encoding="utf-8")
            temp.unlink()

        elif mime_type == "application/vnd.openxmlformats-officedocument.presentationml.presentation":
            temp = output_dir / f"{file_name}.pptx"
            req = service.files().get_media(fileId=file_id)
            download_file(service, req, temp)
            output_txt.write_text(extract_text_from_pptx(temp), encoding="utf-8")
            temp.unlink()

        elif mime_type == "application/pdf":
            temp = output_dir / f"{file_name}.pdf"
            req = service.files().get_media(fileId=file_id)
            download_file(service, req, temp)
            output_txt.write_text(extract_text_from_pdf(temp), encoding="utf-8")
            temp.unlink()

        else:
            logger.warning(f"Skipped unsupported type: {mime_type}")
            return

        logger.info(f"Saved: {output_txt.name}")

    except Exception as e:
        logger.error(f"Failed processing {file_name}: {e}", exc_info=True)
