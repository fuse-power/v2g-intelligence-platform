from __future__ import annotations

import io
from pathlib import Path


def _ocr_image(image_data: bytes, *, language: str = "eng") -> str:
    try:
        from PIL import Image
        import pytesseract
    except ImportError as error:
        raise RuntimeError(
            "PDF OCR requires pymupdf, pillow, and pytesseract."
        ) from error

    with Image.open(io.BytesIO(image_data)) as image:
        return pytesseract.image_to_string(image, lang=language).strip()


def _ocr_pixmap(pixmap: object, *, language: str = "eng") -> str:
    try:
        return _ocr_image(pixmap.tobytes("png"), language=language)  # type: ignore[attr-defined]
    except AttributeError as error:
        raise RuntimeError("PyMuPDF page rendering returned an unsupported pixmap.") from error


def extract_pdf_ocr_text(
    pdf_path: str | Path,
    *,
    sparse_page_threshold: int = 80,
    language: str = "eng",
) -> list[str]:
    """OCR PDF pages and embedded raster images without writing image files."""
    try:
        import pymupdf
    except ImportError as error:
        raise RuntimeError("PDF OCR requires PyMuPDF (pymupdf).") from error

    page_text: list[str] = []
    try:
        with pymupdf.open(str(pdf_path)) as document:
            for page_number, page in enumerate(document, start=1):
                selectable_text = page.get_text("text").strip()
                ocr_parts: list[str] = []

                for image_info in page.get_images(full=True):
                    xref = image_info[0]
                    if xref <= 0:
                        continue
                    image = document.extract_image(xref)
                    image_data = image.get("image")
                    if not image_data or len(image_data) < 5_000:
                        continue

                    width = int(image.get("width", 0))
                    height = int(image.get("height", 0))
                    if width * height < 20_000:
                        continue

                    image_text = _ocr_image(image_data, language=language)
                    if image_text:
                        ocr_parts.append(image_text)

                if len(selectable_text) < sparse_page_threshold:
                    pixmap = page.get_pixmap(matrix=pymupdf.Matrix(2, 2), alpha=False)
                    page_text_from_image = _ocr_pixmap(pixmap, language=language)
                    if page_text_from_image:
                        ocr_parts.append(page_text_from_image)

                if ocr_parts:
                    page_text.append(
                        f"[OCR text from PDF page {page_number}]\n"
                        + "\n".join(dict.fromkeys(ocr_parts))
                    )
                else:
                    page_text.append("")
    except RuntimeError:
        raise
    except Exception as error:
        raise RuntimeError(f"Could not OCR PDF {Path(pdf_path).name}: {error}") from error

    return page_text
