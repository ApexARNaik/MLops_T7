"""PDF-based answer sheet evaluation with OCR support."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pymupdf

from backend.config.integrations import settings


class PDFExtractionError(ValueError):
    """Error during PDF extraction."""
    pass


class OCRProcessor:
    """OCR processing for scanned documents."""

    @staticmethod
    def process_scanned_pdf(file_path: str | Path) -> str:
        """Process scanned PDF using OCR."""
        try:
            import easyocr
        except ImportError:
            raise PDFExtractionError("EasyOCR not available. Install via requirements-dev.txt")

        try:
            reader = easyocr.Reader(['en'], gpu=False)
            doc = pymupdf.open(file_path)
            extracted_text = []

            for page_num, page in enumerate(doc):
                # Render page to image
                pix = page.get_pixmap(matrix=pymupdf.Matrix(2, 2))  # 2x zoom for better OCR
                image_data = pix.tobytes("ppm")

                # OCR the image
                try:
                    results = reader.readtext(image_data)
                    page_text = "\n".join([text for (_, text, _) in results])
                    extracted_text.append(f"[Page {page_num + 1}]\n{page_text}")
                except Exception as e:
                    extracted_text.append(f"[Page {page_num + 1}] OCR failed: {str(e)}")

            doc.close()
            return "\n\n".join(extracted_text)
        except Exception as e:
            raise PDFExtractionError(f"OCR processing failed: {str(e)}")


def extract_pdf_text(file_path: str | Path, use_ocr: bool = False) -> tuple[str, dict[str, Any]]:
    """
    Extract text from PDF with metadata.

    Returns:
        (extracted_text, metadata)
        metadata includes: page_count, has_selectable_text, ocr_used, extraction_confidence
    """
    try:
        doc = pymupdf.open(file_path)
        pages = []
        has_selectable_text = False

        for page_num, page in enumerate(doc):
            text = page.get_text()
            if text.strip():
                has_selectable_text = True
            pages.append(f"[Page {page_num + 1}]\n{text}")

        doc.close()

        full_text = "\n\n".join(pages)

        # If no selectable text and OCR requested, use OCR
        if not has_selectable_text and use_ocr:
            full_text = OCRProcessor.process_scanned_pdf(file_path)
            ocr_used = True
        else:
            ocr_used = False

        metadata = {
            "page_count": len(pages),
            "has_selectable_text": has_selectable_text,
            "ocr_used": ocr_used,
            "extraction_confidence": 0.95 if has_selectable_text else 0.60 if ocr_used else 1.0
        }

        if not full_text.strip():
            raise PDFExtractionError("PDF contains no extractable text")

        return full_text, metadata

    except PDFExtractionError:
        raise
    except Exception as e:
        raise PDFExtractionError(f"Failed to extract PDF: {str(e)}")


def parse_questions(text: str) -> list[dict[str, Any]]:
    """
    Parse question paper text to extract individual questions.

    Returns list of dicts with keys: number, text, max_marks, page
    """
    questions = []

    # Pattern matching for various question formats
    patterns = [
        (r'^Q(\d+)[.\s]+(.+?)(?=Q\d+|$)', 'Q-format'),  # Q1. Question text
        (r'^(\d+)[.\s]+(.+?)(?=\n\d+[.\s]|$)', 'number-format'),  # 1. Question text
    ]

    # Split by common question delimiters
    lines = text.split('\n')
    current_q = None

    for line in lines:
        line = line.strip()
        if not line:
            continue

        # Try to match question numbers
        q_match = re.match(r'^[Qq](\d+)\s*[.\):]?\s*(.+)', line)
        if q_match:
            if current_q:
                questions.append(current_q)
            current_q = {
                "number": f"Q{q_match.group(1)}",
                "text": q_match.group(2),
                "max_marks": extract_max_marks(line),
                "page": None
            }
        elif re.match(r'^\d+\s*[.\):]?\s*(.+)', line) and current_q is None:
            # Numbered question without Q prefix
            num_match = re.match(r'^(\d+)\s*[.\):]?\s*(.+)', line)
            if num_match:
                if current_q:
                    questions.append(current_q)
                current_q = {
                    "number": num_match.group(1),
                    "text": num_match.group(2),
                    "max_marks": extract_max_marks(line),
                    "page": None
                }
        elif current_q and line and not re.match(r'^[Qq]?\d+', line):
            # Continuation of current question
            current_q["text"] += " " + line

        # Extract marks if mentioned
        if current_q:
            marks = extract_max_marks(line)
            if marks and not current_q.get("max_marks"):
                current_q["max_marks"] = marks

    if current_q:
        questions.append(current_q)

    return questions


def extract_max_marks(text: str) -> float | None:
    """Extract maximum marks from text like '(5 marks)' or '[10]'."""
    patterns = [
        r'\((\d+)\s*marks?\)',
        r'\[(\d+)\s*marks?\]',
        r'marks?\s*[:\-]?\s*(\d+)',
        r'max\s*[:\-]?\s*(\d+)',
    ]

    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            try:
                return float(match.group(1))
            except (ValueError, IndexError):
                continue

    return None


def parse_answers(text: str, questions: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """
    Parse answer sheet text and match answers to questions.

    Returns dict mapping question number to answer dict with keys: text, page, confidence
    """
    answers = {}
    lines = text.split('\n')
    current_answer_num = None
    current_answer_text = []

    for line_num, line in enumerate(lines):
        line = line.strip()
        if not line:
            continue

        # Check if this line starts a new answer
        answer_match = re.match(r'^[Qq]?(\d+)\s*[.\):]?\s*(.+)', line)
        if answer_match:
            # Save previous answer
            if current_answer_num:
                answer_key = f"Q{current_answer_num}" if not current_answer_num.startswith('Q') else current_answer_num
                answers[answer_key] = {
                    "text": " ".join(current_answer_text).strip(),
                    "page": None,
                    "confidence": 0.9
                }

            current_answer_num = answer_match.group(1)
            current_answer_text = [answer_match.group(2)] if answer_match.group(2) else []
        elif current_answer_num and line:
            # Continuation of current answer
            current_answer_text.append(line)

    # Save last answer
    if current_answer_num:
        answer_key = f"Q{current_answer_num}" if not current_answer_num.startswith('Q') else current_answer_num
        answers[answer_key] = {
            "text": " ".join(current_answer_text).strip(),
            "page": None,
            "confidence": 0.9
        }

    # Flag uncertain matches
    for q in questions:
        q_num = q["number"]
        if q_num not in answers:
            # Try alternative numbering
            alt_num = q_num.lstrip('Q') if q_num.startswith('Q') else f"Q{q_num}"
            if alt_num in answers:
                answers[q_num] = answers.pop(alt_num)
            else:
                answers[q_num] = {"text": "", "page": None, "confidence": 0.0}

        if answers[q_num]["text"]:
            answers[q_num]["confidence"] = 0.85  # Flag for review if no question number found

    return answers


def save_extracted_content(content_id: str, content: dict[str, Any]) -> None:
    """Save extracted PDF content for later retrieval."""
    settings.processed_directory.mkdir(parents=True, exist_ok=True)
    path = settings.processed_directory / f"pdf_extraction_{content_id}.json"
    path.write_text(json.dumps(content, indent=2), encoding="utf-8")


def load_extracted_content(content_id: str) -> dict[str, Any]:
    """Load extracted PDF content."""
    path = settings.processed_directory / f"pdf_extraction_{content_id}.json"
    if not path.exists():
        raise PDFExtractionError(f"Extracted content not found: {content_id}")
    return json.loads(path.read_text(encoding="utf-8"))
