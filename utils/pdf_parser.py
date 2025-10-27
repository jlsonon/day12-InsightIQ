import pdfplumber
import re
import logging
from typing import List, Optional, Tuple
import os

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def clean_text(text: str) -> str:
    """Clean and normalize extracted text."""
    if not text:
        return ""
    
    # Remove excessive whitespace and normalize line breaks
    text = re.sub(r'\s+', ' ', text)
    text = re.sub(r'\n\s*\n', '\n\n', text)
    
    # Remove common PDF artifacts
    text = re.sub(r'[^\w\s\.\,\!\?\;\:\-\(\)\[\]\{\}\"\'\/\\\@\#\$\%\^\&\*\+\=\<\>\|`~]', '', text)
    
    # Fix common OCR errors
    text = re.sub(r'\bfl\b', 'fl', text)  # common OCR error
    text = re.sub(r'\bfi\b', 'fi', text)  # common OCR error
    
    return text.strip()


def chunk_text(text: str, max_chunk_size: int = 4000, overlap: int = 200) -> List[str]:
    """
    Split text into overlapping chunks for better processing.
    
    Args:
        text: The text to chunk
        max_chunk_size: Maximum size of each chunk
        overlap: Number of characters to overlap between chunks
    
    Returns:
        List of text chunks
    """
    if len(text) <= max_chunk_size:
        return [text]
    
    chunks = []
    start = 0
    
    while start < len(text):
        end = start + max_chunk_size
        
        # Try to break at sentence boundaries
        if end < len(text):
            # Look for sentence endings within the last 200 characters
            sentence_end = text.rfind('.', start + max_chunk_size - 200, end)
            if sentence_end == -1:
                sentence_end = text.rfind('!', start + max_chunk_size - 200, end)
            if sentence_end == -1:
                sentence_end = text.rfind('?', start + max_chunk_size - 200, end)
            
            if sentence_end > start:
                end = sentence_end + 1
        
        chunks.append(text[start:end].strip())
        
        if end >= len(text):
            break
            
        # Move start position with overlap
        start = end - overlap
        if start < 0:
            start = 0
    
    return [chunk for chunk in chunks if chunk.strip()]


def extract_metadata(pdf_path: str) -> dict:
    """Extract metadata from PDF."""
    metadata = {}
    try:
        with pdfplumber.open(pdf_path) as pdf:
            if pdf.metadata:
                metadata = {
                    'title': pdf.metadata.get('Title', ''),
                    'author': pdf.metadata.get('Author', ''),
                    'subject': pdf.metadata.get('Subject', ''),
                    'creator': pdf.metadata.get('Creator', ''),
                    'producer': pdf.metadata.get('Producer', ''),
                    'creation_date': str(pdf.metadata.get('CreationDate', '')),
                    'modification_date': str(pdf.metadata.get('ModDate', ''))
                }
            metadata['page_count'] = len(pdf.pages)
    except Exception as e:
        logger.warning(f"Could not extract metadata: {e}")
    
    return metadata


def extract_text_from_pdf(pdf_path: str, max_chars: int = 60000) -> str:
    """
    Extract and clean text from a PDF file with advanced processing.
    
    Args:
        pdf_path: Path to the PDF file
        max_chars: Maximum number of characters to extract
    
    Returns:
        Cleaned and processed text from the PDF
    """
    if not os.path.exists(pdf_path):
        raise FileNotFoundError(f"PDF file not found: {pdf_path}")
    
    text_parts = []
    total_chars = 0
    
    try:
        with pdfplumber.open(pdf_path) as pdf:
            logger.info(f"Processing PDF with {len(pdf.pages)} pages")
            
            for page_num, page in enumerate(pdf.pages, 1):
                try:
                    # Extract text from page
                    page_text = page.extract_text()
                    
                    if page_text:
                        # Clean the text
                        cleaned_text = clean_text(page_text)
                        
                        if cleaned_text:
                            # Add page separator for better context
                            if text_parts:
                                text_parts.append(f"\n\n--- Page {page_num} ---\n\n")
                            
                            text_parts.append(cleaned_text)
                            total_chars += len(cleaned_text)
                            
                            # Check if we've reached the character limit
                            if total_chars >= max_chars:
                                logger.info(f"Reached character limit at page {page_num}")
                                break
                    
                except Exception as e:
                    logger.warning(f"Error processing page {page_num}: {e}")
                    continue
            
            if not text_parts:
                raise ValueError("No text could be extracted from the PDF")
            
            full_text = ''.join(text_parts)
            
            # Truncate if necessary
            if len(full_text) > max_chars:
                full_text = full_text[:max_chars]
                # Try to end at a sentence boundary
                last_sentence = max(
                    full_text.rfind('.'),
                    full_text.rfind('!'),
                    full_text.rfind('?')
                )
                if last_sentence > max_chars * 0.8:  # If we can find a sentence ending in the last 20%
                    full_text = full_text[:last_sentence + 1]
            
            logger.info(f"Extracted {len(full_text)} characters from PDF")
            return full_text
            
    except Exception as e:
        logger.error(f"Error extracting text from PDF: {e}")
        raise ValueError(f"Failed to extract text from PDF: {str(e)}")


def extract_text_chunks(pdf_path: str, chunk_size: int = 4000, overlap: int = 200) -> List[str]:
    """
    Extract text from PDF and return it as chunks.
    
    Args:
        pdf_path: Path to the PDF file
        chunk_size: Maximum size of each chunk
        overlap: Number of characters to overlap between chunks
    
    Returns:
        List of text chunks
    """
    full_text = extract_text_from_pdf(pdf_path)
    return chunk_text(full_text, chunk_size, overlap)


def get_pdf_info(pdf_path: str) -> dict:
    """
    Get comprehensive information about a PDF file.
    
    Args:
        pdf_path: Path to the PDF file
    
    Returns:
        Dictionary containing PDF information
    """
    if not os.path.exists(pdf_path):
        raise FileNotFoundError(f"PDF file not found: {pdf_path}")
    
    info = {
        'file_size': os.path.getsize(pdf_path),
        'file_name': os.path.basename(pdf_path)
    }
    
    try:
        with pdfplumber.open(pdf_path) as pdf:
            info.update({
                'page_count': len(pdf.pages),
                'metadata': extract_metadata(pdf_path)
            })
            
            # Estimate text length
            sample_text = ""
            for i, page in enumerate(pdf.pages[:3]):  # Sample first 3 pages
                page_text = page.extract_text()
                if page_text:
                    sample_text += page_text
            
            if sample_text:
                avg_chars_per_page = len(sample_text) / min(3, len(pdf.pages))
                info['estimated_text_length'] = int(avg_chars_per_page * len(pdf.pages))
            else:
                info['estimated_text_length'] = 0
                
    except Exception as e:
        logger.error(f"Error getting PDF info: {e}")
        info.update({
            'page_count': 0,
            'metadata': {},
            'estimated_text_length': 0,
            'error': str(e)
        })
    
    return info