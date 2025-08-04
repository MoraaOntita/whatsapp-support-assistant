from pathlib import Path
from data_ingestion.config_loader import load_config
from data_ingestion.drive.drive_utils import get_drive_service, fetch_drive_files, download_file
from data_ingestion.drive.file_extractors import (
    extract_text_from_pdf, extract_text_from_docx, extract_text_from_pptx, transcribe_video
)
from data_ingestion.logger import setup_logger
from googleapiclient.errors import HttpError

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
    temp_dir = Path("/tmp/lagosmum_transcribe")
    temp_dir.mkdir(parents=True, exist_ok=True)

    try:
        logger.info(f"Processing: {file_name} ({mime_type})")

        # ➕ Handle Google Drive Shortcut
        if mime_type == "application/vnd.google-apps.shortcut":
            try:
                shortcut_details = service.files().get(fileId=file_id, fields="shortcutDetails").execute()
                target_id = shortcut_details["shortcutDetails"]["targetId"]
                logger.info(f"Resolving shortcut: {file_name} -> {target_id}")

                try:
                    target_file = service.files().get(fileId=target_id, fields="id, name, mimeType").execute()
                    process_file(service, target_file, output_dir)
                except HttpError as e:
                    if e.resp.status == 404:
                        logger.warning(f"Shortcut target not found or inaccessible: {target_id} (from {file_name})")
                    else:
                        logger.error(f"Error accessing shortcut target: {target_id}", exc_info=True)
                return

            except HttpError as e:
                logger.error(f"Failed to resolve shortcut: {file_name}", exc_info=True)
                return

        # ➕ Google Docs
        if mime_type == "application/vnd.google-apps.document":
            req = service.files().export_media(fileId=file_id, mimeType="text/plain")
            download_file(service, req, output_txt)

        # ➕ Word Document
        elif mime_type == "application/vnd.openxmlformats-officedocument.wordprocessingml.document":
            temp = temp_dir / f"{file_name}.docx"
            req = service.files().get_media(fileId=file_id)
            download_file(service, req, temp)
            output_txt.write_text(extract_text_from_docx(temp), encoding="utf-8")
            temp.unlink()

        # ➕ Google Slides
        elif mime_type == "application/vnd.google-apps.presentation":
            temp = temp_dir / f"{file_name}.pdf"
            req = service.files().export_media(fileId=file_id, mimeType="application/pdf")
            download_file(service, req, temp)
            output_txt.write_text(extract_text_from_pdf(temp), encoding="utf-8")
            temp.unlink()

        # ➕ PowerPoint
        elif mime_type == "application/vnd.openxmlformats-officedocument.presentationml.presentation":
            temp = temp_dir / f"{file_name}.pptx"
            req = service.files().get_media(fileId=file_id)
            download_file(service, req, temp)
            output_txt.write_text(extract_text_from_pptx(temp), encoding="utf-8")
            temp.unlink()

        # ➕ PDF
        elif mime_type == "application/pdf":
            temp = temp_dir / f"{file_name}.pdf"
            req = service.files().get_media(fileId=file_id)
            download_file(service, req, temp)
            output_txt.write_text(extract_text_from_pdf(temp), encoding="utf-8")
            temp.unlink()

        # ➕ Video
        elif mime_type.startswith("video/"):
            temp = temp_dir / f"{file_name}"
            req = service.files().get_media(fileId=file_id)
            download_file(service, req, temp)

            logger.info(f"Transcribing video: {file_name}")
            transcript = transcribe_video(temp)
            output_txt.write_text(transcript, encoding="utf-8")
            temp.unlink()

        else:
            logger.warning(f"Skipped unsupported type: {mime_type}")
            return

        logger.info(f"Saved: {output_txt.name}")

    except HttpError as e:
        if e.resp.status == 404:
            logger.warning(f"File not found or inaccessible: {file_name} (ID: {file_id})")
        else:
            logger.error(f"HttpError while processing {file_name}: {e}", exc_info=True)

    except Exception as e:
        logger.error(f"Unexpected error processing {file_name}: {e}", exc_info=True)