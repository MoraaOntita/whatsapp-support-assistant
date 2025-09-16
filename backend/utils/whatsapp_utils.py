import re

def markdown_to_whatsapp(md_text: str) -> str:
    md_text = re.sub(r"^#{1,6}\s*(.+)$", r"*\1*", md_text, flags=re.MULTILINE)
    md_text = re.sub(r"^\s*[-*+]\s+", "• ", md_text, flags=re.MULTILINE)
    md_text = re.sub(r"^\s*(\d+)\.\s+", r"\1. ", md_text, flags=re.MULTILINE)
    md_text = re.sub(r"\*\*(.+?)\*\*", r"*\1*", md_text)
    md_text = re.sub(r"__(.+?)__", r"_\1_", md_text)
    md_text = re.sub(r"\n{3,}", "\n\n", md_text)
    return md_text.strip()