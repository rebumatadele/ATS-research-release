"""
Fast PDF text extraction
"""
import io
import PyPDF2

def extract_text_from_pdf(pdf_content: bytes) -> str:
    """Extract text from PDF using PyPDF2"""
    try:
        pdf_reader = PyPDF2.PdfReader(io.BytesIO(pdf_content))
        text = ""
        # Extract all pages but prioritize first 2
        num_pages = len(pdf_reader.pages)
        pages_to_read = min(num_pages, 5)  # Read up to 5 pages
        
        for i in range(pages_to_read):
            page_text = pdf_reader.pages[i].extract_text()
            text += page_text + "\n"
        
        # Return full text (no char limit here, let LLM handle it)
        return text
    except Exception as e:
        return f"Error extracting PDF: {e}"
