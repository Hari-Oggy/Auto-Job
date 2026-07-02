from pdf2docx import Converter
import os

def pdf2DocumentConverter(pdfpath: str, docxpath: str = None) -> str:
    """
    Converts a PDF file to a DOCX file using pdf2docx.
    If docxpath is not provided, it will create one in the same directory as the pdf.
    """
    if not os.path.exists(pdfpath):
        print(f"Error: The PDF file at {pdfpath} was not found.")
        return None
        
    if not docxpath:
        # Automatically generate the docx path in the same folder if not provided
        base_name = os.path.splitext(pdfpath)[0]
        docxpath = f"{base_name}.docx"

    print(f"Converting PDF to DOCX...\nInput: {pdfpath}\nOutput: {docxpath}")
    
    try:
        # Initialize the converter
        cv = Converter(pdfpath)
        
        # Convert all pages (start=0, end=None)
        cv.convert(docxpath, start=0, end=None)
        
        # Close the converter safely
        cv.close()
        
        print(f"Successfully converted to: {docxpath}")
        return docxpath
    except Exception as e:
        print(f"Error during PDF to DOCX conversion: {e}")
        return None

if __name__ == "__main__":
    # Test block using the exact path you mentioned
    # This resolves the path relative to this script's location
    project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    test_pdf_path = os.path.join(project_root, "resume", "rendercv_output", "rendercv_output", "Hareesh_T_CV.pdf")
    
    if os.path.exists(test_pdf_path):
        pdf2DocumentConverter(test_pdf_path)
    else:
        print(f"Could not find test PDF at: {test_pdf_path}")
