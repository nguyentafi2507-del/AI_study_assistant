from app.core.exceptions import DocumentProcessingException


def _fitz():
    import fitz  # PyMuPDF (lazy import để giảm RSS lúc khởi động)
    return fitz


class PDFExtractor:
    """Các helper static hỗ trợ trích xuất văn bản từ file PDF sử dụng PyMuPDF."""
    
    @staticmethod
    def get_page_count(file_path: str) -> int:
        """Đếm số trang của tài liệu PDF."""
        try:
            with _fitz().open(file_path) as doc:
                return len(doc)
        except Exception as e:
            raise DocumentProcessingException(f"Không thể đọc file PDF để đếm trang: {str(e)}")

    @staticmethod
    def extract_text(file_path: str) -> str:
        """Trích xuất toàn bộ văn bản từ file PDF."""
        try:
            text = ""
            with _fitz().open(file_path) as doc:
                for page in doc:
                    text += page.get_text() + "\n"
            
            if not text.strip():
                raise DocumentProcessingException("Tài liệu PDF này không chứa văn bản (có thể là file scan hoặc ảnh chụp).")
            return text
        except DocumentProcessingException:
            raise
        except Exception as e:
            raise DocumentProcessingException(f"Có lỗi xảy ra khi trích xuất văn bản từ PDF: {str(e)}")

    @staticmethod
    def extract_by_page(file_path: str) -> list[str]:
        """Trích xuất văn bản theo từng trang từ file PDF."""
        try:
            pages_text = []
            with _fitz().open(file_path) as doc:
                for page in doc:
                    pages_text.append(page.get_text())
            
            combined = "".join(pages_text)
            if not combined.strip():
                raise DocumentProcessingException("Tài liệu PDF này không chứa văn bản (có thể là file scan hoặc ảnh chụp).")
            return pages_text
        except DocumentProcessingException:
            raise
        except Exception as e:
            raise DocumentProcessingException(f"Có lỗi xảy ra khi trích xuất văn bản theo trang từ PDF: {str(e)}")

