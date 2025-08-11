from pathlib import Path
from docx import Document
from pptx import Presentation
from PyPDF2 import PdfReader
import os

# Import whisper OR faster-whisper based on flag (dynamic import)
# We'll pass 'use_faster_whisper' and 'model_size' from drive_ingest

def extract_text_from_pdf(path: Path) -> str:
    return "\n".join(page.extract_text() or "" for page in PdfReader(path).pages)

def extract_text_from_docx(path: Path) -> str:
    doc = Document(path)
    return "\n".join(para.text for para in doc.paragraphs)

def extract_text_from_pptx(path: Path) -> str:
    prs = Presentation(path)
    return "\n".join(
        shape.text for slide in prs.slides for shape in slide.shapes if hasattr(shape, "text")
    )

class Transcriber:
    def __init__(self, model_size: str = "tiny", use_faster_whisper: bool = False):
        self.use_faster_whisper = use_faster_whisper
        self.model_size = model_size

        if self.use_faster_whisper:
            from faster_whisper import WhisperModel
            # int8 quantization for better CPU performance
            self.model = WhisperModel(model_size, device="cpu", compute_type="int8")
        else:
            import whisper
            self.model = whisper.load_model(model_size)

    def transcribe_video(self, path: Path) -> str:
        if self.use_faster_whisper:
            segments, _ = self.model.transcribe(str(path))
            return "".join(segment.text for segment in segments)
        else:
            result = self.model.transcribe(str(path))
            return result["text"]

# Instantiate transcriber globally after loading config in drive_ingest.py
# For now, just leave this class here and call it from drive_ingest.py
