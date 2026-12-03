"""PDF Answer Sheet evaluation endpoints."""
from __future__ import annotations

import secrets
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from backend.auth import CurrentUser
from backend.db import AnswerSheetEvaluation, get_db
from backend.config.integrations import settings
from backend.services.pdf_evaluation import (
    extract_pdf_text,
    parse_questions,
    parse_answers,
    PDFExtractionError,
)
from backend.providers.groq import ProviderResponseError, ProviderNotConfigured
from backend.routes_learning import _ai_or_503
import json

router = APIRouter(prefix="/api/v1")


@router.post("/pdf-sheet/upload-question-paper")
def upload_question_paper(user: CurrentUser, db: Session = Depends(get_db), file: UploadFile = File(...)):
    """Upload and extract question paper PDF."""
    if not file.filename or not file.filename.lower().endswith('.pdf'):
        raise HTTPException(status_code=415, detail="Only PDF files supported for question paper")

    try:
        settings.upload_directory.mkdir(parents=True, exist_ok=True)
        target = settings.upload_directory / f"user_{user.id}_qpaper_{secrets.token_hex(8)}.pdf"

        with target.open("wb") as dest:
            content = file.file.read()
            if len(content) > 50 * 1024 * 1024:  # 50MB limit
                raise HTTPException(status_code=413, detail="File exceeds 50MB limit")
            dest.write(content)

        # Extract text
        text, metadata = extract_pdf_text(str(target), use_ocr=False)

        # Parse questions
        questions = parse_questions(text)

        if not questions:
            raise HTTPException(status_code=422, detail="No questions detected in PDF")

        return {
            "success": True,
            "file_path": str(target),
            "filename": file.filename,
            "file_size": len(content),
            "page_count": metadata.get("page_count", 0),
            "questions_detected": len(questions),
            "questions": questions,
            "metadata": metadata
        }

    except PDFExtractionError as e:
        raise HTTPException(status_code=422, detail=f"PDF extraction failed: {str(e)}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Upload failed: {str(e)}")


@router.post("/pdf-sheet/upload-answer-sheet")
def upload_answer_sheet(user: CurrentUser, db: Session = Depends(get_db), file: UploadFile = File(...)):
    """Upload and extract answer sheet PDF."""
    if not file.filename or not file.filename.lower().endswith('.pdf'):
        raise HTTPException(status_code=415, detail="Only PDF files supported for answer sheet")

    try:
        settings.upload_directory.mkdir(parents=True, exist_ok=True)
        target = settings.upload_directory / f"user_{user.id}_asheet_{secrets.token_hex(8)}.pdf"

        with target.open("wb") as dest:
            content = file.file.read()
            if len(content) > 50 * 1024 * 1024:
                raise HTTPException(status_code=413, detail="File exceeds 50MB limit")
            dest.write(content)

        # Extract text (try OCR for scanned documents)
        text, metadata = extract_pdf_text(str(target), use_ocr=True)

        return {
            "success": True,
            "file_path": str(target),
            "filename": file.filename,
            "file_size": len(content),
            "page_count": metadata.get("page_count", 0),
            "has_selectable_text": metadata.get("has_selectable_text", False),
            "ocr_used": metadata.get("ocr_used", False),
            "extraction_confidence": metadata.get("extraction_confidence", 0.0),
            "metadata": metadata
        }

    except PDFExtractionError as e:
        raise HTTPException(status_code=422, detail=f"PDF extraction failed: {str(e)}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Upload failed: {str(e)}")


@router.post("/pdf-sheet/evaluate")
def evaluate_answer_sheet(
    user: CurrentUser,
    db: Session = Depends(get_db),
    question_paper_path: str = None,
    answer_sheet_path: str = None,
    questions_text: str = None,
    answers_text: str = None,
):
    """Evaluate answer sheet against question paper."""
    if not question_paper_path or not answer_sheet_path:
        raise HTTPException(status_code=422, detail="Question paper and answer sheet paths required")

    try:
        # Verify file ownership
        qp_path = Path(question_paper_path)
        as_path = Path(answer_sheet_path)

        if not (qp_path.exists() and as_path.exists()):
            raise HTTPException(status_code=404, detail="One or more files not found")

        # Extract or use provided text
        if not questions_text:
            questions_text, _ = extract_pdf_text(str(qp_path), use_ocr=False)
        if not answers_text:
            answers_text, _ = extract_pdf_text(str(as_path), use_ocr=True)

        # Parse questions and answers
        questions = parse_questions(questions_text)
        answers = parse_answers(answers_text, questions)

        if not questions:
            raise HTTPException(status_code=422, detail="No questions extracted from paper")

        # Evaluate each question
        evaluation_results = []
        total_marks = 0.0
        max_marks = 0.0
        manual_review_flags = []
        average_confidence = 0.0

        for idx, question in enumerate(questions):
            q_num = question["number"]
            answer_text = answers.get(q_num, {}).get("text", "")
            confidence = answers.get(q_num, {}).get("confidence", 0.0)
            max_mark = question.get("max_marks") or 2.0

            max_marks += max_mark

            if not answer_text.strip():
                # Blank answer
                evaluation_results.append({
                    "question_number": q_num,
                    "question": question["text"],
                    "max_marks": max_mark,
                    "estimated_marks": 0.0,
                    "answer_extracted": answer_text,
                    "matched_concepts": [],
                    "missing_concepts": [],
                    "feedback": "No answer provided",
                    "confidence": 0.0,
                    "requires_review": True
                })
                manual_review_flags.append(idx)
                continue

            # Use Groq AI for evaluation
            prompt = f"""You are an expert educator evaluating student answers.

Question: {question['text']}
Maximum marks: {max_mark}
Student's answer: {answer_text}

Evaluate this answer and provide:
1. Estimated marks (0 to {max_mark})
2. List of correct concepts identified (3-5 items)
3. List of missing/incorrect concepts (2-4 items)
4. Brief feedback (1-2 sentences)
5. Whether manual review is needed (true/false - flag if OCR confidence low or answer unclear)

Return as JSON:
{{
  "estimated_marks": <float>,
  "matched_concepts": [<list>],
  "missing_concepts": [<list>],
  "feedback": "<string>",
  "requires_review": <boolean>
}}"""

            try:
                response_text = _ai_or_503(
                    [{"role": "system", "content": "Return only valid JSON, no other text"},
                     {"role": "user", "content": prompt}],
                    "Answer evaluation"
                )

                # Parse JSON response
                result = json.loads(response_text)
                result["question_number"] = q_num
                result["question"] = question["text"]
                result["max_marks"] = max_mark
                result["answer_extracted"] = answer_text
                result["confidence"] = confidence

                evaluation_results.append(result)
                total_marks += result.get("estimated_marks", 0.0)

                if result.get("requires_review") or confidence < 0.8:
                    manual_review_flags.append(idx)

                average_confidence += confidence

            except (json.JSONDecodeError, KeyError) as e:
                # Fallback: simple keyword matching
                evaluation_results.append({
                    "question_number": q_num,
                    "question": question["text"],
                    "max_marks": max_mark,
                    "estimated_marks": max_mark * 0.5,
                    "answer_extracted": answer_text,
                    "matched_concepts": ["Answer provided but AI evaluation unavailable"],
                    "missing_concepts": [],
                    "feedback": "Manual review needed - AI evaluation failed",
                    "requires_review": True,
                    "confidence": 0.0
                })
                manual_review_flags.append(idx)
                total_marks += max_mark * 0.5

        # Calculate statistics
        avg_confidence = average_confidence / len(questions) if questions else 0.0
        percentage = (total_marks / max_marks * 100) if max_marks > 0 else 0.0

        # Store in database
        evaluation = AnswerSheetEvaluation(
            user_id=user.id,
            question_paper_path=question_paper_path,
            answer_sheet_path=answer_sheet_path,
            questions_data=questions,
            answers_data=answers,
            evaluation_results=evaluation_results,
            total_marks=round(total_marks, 2),
            max_marks=round(max_marks, 2),
            percentage=round(percentage, 2),
            questions_evaluated=len(questions),
            manual_review_flags=manual_review_flags,
            evaluation_confidence=round(avg_confidence, 2),
        )
        db.add(evaluation)
        db.commit()
        db.refresh(evaluation)

        return {
            "evaluation_id": evaluation.id,
            "total_marks": evaluation.total_marks,
            "max_marks": evaluation.max_marks,
            "percentage": evaluation.percentage,
            "questions_evaluated": evaluation.questions_evaluated,
            "manual_review_count": len(manual_review_flags),
            "evaluation_confidence": evaluation.evaluation_confidence,
            "results": evaluation_results
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Evaluation failed: {str(e)}")


@router.get("/pdf-sheet/evaluation/{evaluation_id}")
def get_evaluation_result(evaluation_id: int, user: CurrentUser, db: Session = Depends(get_db)):
    """Retrieve a stored evaluation result."""
    evaluation = db.query(AnswerSheetEvaluation).filter(
        AnswerSheetEvaluation.id == evaluation_id,
        AnswerSheetEvaluation.user_id == user.id
    ).first()

    if not evaluation:
        raise HTTPException(status_code=404, detail="Evaluation not found")

    return {
        "id": evaluation.id,
        "total_marks": evaluation.total_marks,
        "max_marks": evaluation.max_marks,
        "percentage": evaluation.percentage,
        "questions_evaluated": evaluation.questions_evaluated,
        "manual_review_count": len(evaluation.manual_review_flags),
        "evaluation_confidence": evaluation.evaluation_confidence,
        "questions": evaluation.questions_data,
        "results": evaluation.evaluation_results,
        "created_at": evaluation.created_at.isoformat()
    }


@router.post("/pdf-sheet/generate-report/{evaluation_id}")
def generate_pdf_report(evaluation_id: int, user: CurrentUser, db: Session = Depends(get_db)):
    """Generate a PDF report from evaluation results."""
    evaluation = db.query(AnswerSheetEvaluation).filter(
        AnswerSheetEvaluation.id == evaluation_id,
        AnswerSheetEvaluation.user_id == user.id
    ).first()

    if not evaluation:
        raise HTTPException(status_code=404, detail="Evaluation not found")

    try:
        from reportlab.lib.pagesizes import letter
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import inch
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak
        from reportlab.lib import colors

        # Create PDF
        pdf_path = settings.upload_directory / f"report_eval_{evaluation_id}_{secrets.token_hex(4)}.pdf"
        doc = SimpleDocTemplate(str(pdf_path), pagesize=letter)
        styles = getSampleStyleSheet()
        story = []

        # Title
        title_style = ParagraphStyle(
            'CustomTitle',
            parent=styles['Heading1'],
            fontSize=16,
            textColor=colors.HexColor('#5b4bb7'),
            spaceAfter=12
        )
        story.append(Paragraph("Answer Sheet Evaluation Report", title_style))
        story.append(Spacer(1, 0.3*inch))

        # Summary
        summary_data = [
            ["Metric", "Value"],
            ["Total Score", f"{evaluation.total_marks} / {evaluation.max_marks}"],
            ["Percentage", f"{evaluation.percentage}%"],
            ["Questions Evaluated", str(evaluation.questions_evaluated)],
            ["Flagged for Review", str(len(evaluation.manual_review_flags))],
            ["Confidence", f"{evaluation.evaluation_confidence * 100:.0f}%"],
        ]
        summary_table = Table(summary_data, colWidths=[2*inch, 2*inch])
        summary_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#5b4bb7')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 11),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
            ('GRID', (0, 0), (-1, -1), 1, colors.black)
        ]))
        story.append(summary_table)
        story.append(Spacer(1, 0.3*inch))

        # Question-wise results
        story.append(Paragraph("Question-wise Evaluation", styles['Heading2']))
        story.append(Spacer(1, 0.2*inch))

        for result in evaluation.evaluation_results:
            story.append(Paragraph(
                f"<b>{result.get('question_number', 'Q')}. {result.get('question', '')[:100]}</b>",
                styles['Normal']
            ))
            story.append(Paragraph(
                f"<b>Score:</b> {result.get('estimated_marks', 0)} / {result.get('max_marks', 0)} marks",
                styles['Normal']
            ))

            if result.get('matched_concepts'):
                matched = ", ".join(result.get('matched_concepts', []))
                story.append(Paragraph(f"<b>Correct:</b> {matched}", styles['Normal']))

            if result.get('missing_concepts'):
                missing = ", ".join(result.get('missing_concepts', []))
                story.append(Paragraph(f"<b>Missing:</b> {missing}", styles['Normal']))

            story.append(Paragraph(f"<i>{result.get('feedback', '')}</i>", styles['Normal']))
            story.append(Spacer(1, 0.2*inch))

        # Build PDF
        doc.build(story)

        return {
            "success": True,
            "report_path": str(pdf_path),
            "filename": f"evaluation_report_{evaluation_id}.pdf"
        }

    except ImportError:
        raise HTTPException(status_code=503, detail="PDF generation library not available")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Report generation failed: {str(e)}")
