from datetime import date
from fastapi import APIRouter, Depends
from fastapi.responses import Response
from sqlalchemy.orm import Session
from app.api.dependencies import get_db, require_permission
from app.services import logistics_reporting as service

router = APIRouter(prefix="/logistics-report", tags=["reports"], dependencies=[Depends(require_permission("queue.read")), Depends(require_permission("order.read"))])


@router.get("")
def report(start: date, through: date, db: Session = Depends(get_db)):
    return service.report(db, start, through)


@router.get("/exceptions.csv")
def exceptions(db: Session = Depends(get_db)):
    return Response(service.exceptions_csv(db), media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="current-delivery-exceptions.csv"', "Cache-Control": "no-store"})
