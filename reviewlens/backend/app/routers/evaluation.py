"""Evaluation router: run and retrieve LLM vs Gold Labels vs VADER benchmark."""

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database import get_db
from app.schemas import EvaluationReportResponse
from app.services.evaluator import get_latest_evaluation_report, run_evaluation


router = APIRouter(prefix="/api/evaluation", tags=["Evaluation"])

DEFAULT_GOLD_CSV = Path(__file__).resolve().parent.parent.parent / "data" / "gold_labels.csv"


@router.post("/run", response_model=EvaluationReportResponse)
async def trigger_evaluation(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> EvaluationReportResponse:
    """Compare LLM predictions and VADER baseline against gold human annotations."""
    try:
        return await run_evaluation(db, settings, gold_csv_path=DEFAULT_GOLD_CSV)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/report", response_model=EvaluationReportResponse)
def fetch_evaluation_report(
    db: Session = Depends(get_db),
) -> EvaluationReportResponse:
    """Fetch the latest saved evaluation report."""
    report = get_latest_evaluation_report(db)
    if not report:
        raise HTTPException(
            status_code=404,
            detail="No evaluation report generated yet. Run POST /api/evaluation/run first.",
        )
    return report
