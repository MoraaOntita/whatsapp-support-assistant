from pathlib import Path
from data_ingestion.drive.drive_ingest import process_drive_documents

if __name__ == "__main__":
    CONFIG_PATH = Path(__file__).parent / "data_ingestion" / "config.yaml"
    process_drive_documents(CONFIG_PATH)
