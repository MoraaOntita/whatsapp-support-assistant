from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
from data_ingestion.config_loader import load_config
from data_ingestion.drive.drive_utils import get_drive_service, fetch_drive_files, download_file
from data_ingestion.drive.file_extractors import (
    extract_text_from_pdf, extract_text_from_docx, extract_text_from_pptx, Transcriber
)
from data_ingestion.logger import setup_logger
from googleapiclient.errors import HttpError
import os

logger = setup_logger("drive_ingest")

def process_drive_documents(config_path: Path):
    """
    Ingest documents from Google Drive and return them in-memory as a list of dicts:
    [{"file_name": str, "content": str}, ...]
    """
    config = load_config(config_path)
    drive_cfg = config["drive"]
    trans_cfg = drive_cfg.get("transcription", {})

    # Set CPU thread environment variables for better CPU utilization
    os.environ["OMP_NUM_THREADS"] = str(trans_cfg.get("omp_num_threads", 4))
    os.environ["MKL_NUM_THREADS"] = str(trans_cfg.get("omp_num_threads", 4))

    try:
        service = get_drive_service(drive_cfg["service_account_file"], drive_cfg["scopes"])
        files = fetch_drive_files(service, drive_cfg["folder_id"])

        if not files:
            logger.info("No files found.")
            return []

        logger.info(f"Found {len(files)} file(s).")

        # Initialize transcriber with config options
        transcriber = Transcriber(
            model_size=trans_cfg.get("model_size", "tiny"),
            use_faster_whisper=trans_cfg.get("use_faster_whisper", False)
        )

        def process_file_wrapper(file):
            return process_file(service, file, transcriber)

        documents = []
        max_workers = trans_cfg.get("max_workers", 4)

        # Use ThreadPoolExecutor for parallel processing
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = {executor.submit(process_file_wrapper, file): file for file in files}
            for future in as_completed(futures):
                file = futures[future]
                try:
                    text = future.result()
                    if text:
                        documents.append({
                            "file_name": file["name"],
                            "content": text
                        })
                except Exception as e:
                    logger.error(f"Failed processing {file['name']}: {e}")

        return documents

    except Exception as e:
        logger.error(f"Unexpected error: {e}", exc_info=True)
        return []

def process_file(service, file: dict, transcriber: Transcriber):
    """
    Download, extract, and return text content from a Google Drive file.
    Returns None if unsupported or failed.
    """
    file_id = file["id"]
    file_name = file["name"].replace("/", "_").replace("\\", "_")
    mime_type = file["mimeType"]
    temp_dir = Path("/tmp/lagosmum_transcribe")
    temp_dir.mkdir(parents=True, exist_ok=True)

    try:
        logger.info(f"Processing: {file_name} ({mime_type})")

        if mime_type == "application/vnd.google-apps.shortcut":
            try:
                shortcut_details = service.files().get(fileId=file_id, fields="shortcutDetails").execute()
                target_id = shortcut_details["shortcutDetails"]["targetId"]
                logger.info(f"Resolving shortcut: {file_name} -> {target_id}")

                try:
                    target_file = service.files().get(fileId=target_id, fields="id, name, mimeType").execute()
                    return process_file(service, target_file, transcriber)
                except HttpError as e:
                    if e.resp.status == 404:
                        logger.warning(f"Shortcut target not found or inaccessible: {target_id} (from {file_name})")
                    else:
                        logger.error(f"Error accessing shortcut target: {target_id}", exc_info=True)
                return None

            except HttpError as e:
                logger.error(f"Failed to resolve shortcut: {file_name}", exc_info=True)
                return None

        if mime_type == "application/vnd.google-apps.document":
            from io import BytesIO
            req = service.files().export_media(fileId=file_id, mimeType="text/plain")
            from googleapiclient.http import MediaIoBaseDownload
            fh = BytesIO()
            downloader = MediaIoBaseDownload(fh, req)
            done = False
            while not done:
                _, done = downloader.next_chunk()
            return fh.getvalue().decode("utf-8")

        elif mime_type == "application/vnd.openxmlformats-officedocument.wordprocessingml.document":
            temp = temp_dir / f"{file_name}.docx"
            req = service.files().get_media(fileId=file_id)
            download_file(service, req, temp)
            text = extract_text_from_docx(temp)
            temp.unlink()
            return text

        elif mime_type == "application/vnd.google-apps.presentation":
            temp = temp_dir / f"{file_name}.pdf"
            req = service.files().export_media(fileId=file_id, mimeType="application/pdf")
            download_file(service, req, temp)
            text = extract_text_from_pdf(temp)
            temp.unlink()
            return text

        elif mime_type == "application/vnd.openxmlformats-officedocument.presentationml.presentation":
            temp = temp_dir / f"{file_name}.pptx"
            req = service.files().get_media(fileId=file_id)
            download_file(service, req, temp)
            text = extract_text_from_pptx(temp)
            temp.unlink()
            return text

        elif mime_type == "application/pdf":
            temp = temp_dir / f"{file_name}.pdf"
            req = service.files().get_media(fileId=file_id)
            download_file(service, req, temp)
            text = extract_text_from_pdf(temp)
            temp.unlink()
            return text

        elif mime_type.startswith("video/"):
            temp = temp_dir / f"{file_name}"
            req = service.files().get_media(fileId=file_id)
            download_file(service, req, temp)
            logger.info(f"Transcribing video: {file_name}")
            transcript = transcriber.transcribe_video(temp)
            temp.unlink()
            return transcript

        else:
            logger.warning(f"Skipped unsupported type: {mime_type}")
            return None

    except HttpError as e:
        if e.resp.status == 404:
            logger.warning(f"File not found or inaccessible: {file_name} (ID: {file_id})")
        else:
            logger.error(f"HttpError while processing {file_name}: {e}", exc_info=True)

    except Exception as e:
        logger.error(f"Unexpected error processing {file_name}: {e}", exc_info=True)

    return None
