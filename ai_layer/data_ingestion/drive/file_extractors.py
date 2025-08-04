from pathlib import Path
from docx import Document
from pptx import Presentation
from PyPDF2 import PdfReader
import whisper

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

model = whisper.load_model("base")  # Or use "small", "medium", etc.

def transcribe_video(path: Path) -> str:
    result = model.transcribe(str(path))
    return result["text"]

