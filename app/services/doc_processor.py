import os
from typing import Optional
from pypdf import PdfReader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from app.config import settings

class DocumentProcessor:
    @staticmethod
    def extract_text(file_path: str) -> str:
        """Extract text from PDF or TXT files."""
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"File not found at: {file_path}")
            
        _, ext = os.path.splitext(file_path.lower())
        
        if ext == ".txt":
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                return f.read()
                
        elif ext == ".pdf":
            try:
                reader = PdfReader(file_path)
                text = ""
                for page in reader.pages:
                    extracted = page.extract_text()
                    if extracted:
                        text += extracted + "\n"
                return text
            except Exception as e:
                raise ValueError(f"Failed to read PDF: {str(e)}")
                
        else:
            raise ValueError(f"Unsupported file format: {ext}. Only PDF and TXT are supported.")

    @staticmethod
    def chunk_text(text: str, chunk_size: Optional[int] = None, chunk_overlap: Optional[int] = None) -> list[str]:
        """Split text into chunks using RecursiveCharacterTextSplitter."""
        size = chunk_size or settings.CHUNK_SIZE
        overlap = chunk_overlap or settings.CHUNK_OVERLAP
        
        splitter = RecursiveCharacterTextSplitter(
            chunk_size=size,
            chunk_overlap=overlap,
            length_function=len,
            separators=["\n\n", "\n", ".", " ", ""]
        )
        
        # Split text into documents, then return string content of chunks
        chunks = splitter.split_text(text)
        # Filter out empty or whitespace-only chunks
        return [c.strip() for c in chunks if c.strip()]
