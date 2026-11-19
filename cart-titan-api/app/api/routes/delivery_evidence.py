from uuid import UUID
from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from app.api.dependencies import get_auth_context, get_db
from app.services.token_auth import AuthContext
from app.services import delivery_evidence as service

router = APIRouter(prefix='/orders', tags=['delivery-details'])

@router.get('/{order_id}/delivery-details')
def details(order_id: UUID, db: Session = Depends(get_db), auth: AuthContext = Depends(get_auth_context)):
    return service.list_details(db, auth, order_id)

@router.post('/{order_id}/delivery-details')
def save(order_id: UUID, request_id: UUID = Form(...), expected_assignment_id: UUID | None = Form(None), expected_attempt: int | None = Form(None),
               rider_name: str = Form(''), rider_contact: str = Form(''), recipient: str = Form(''), note: str = Form(''),
               attachment: UploadFile | None = File(None), db: Session = Depends(get_db), auth: AuthContext = Depends(get_auth_context)):
    # Bound reads before passing to the existing configured storage client.
    payload = attachment.file.read(service.MAX_ATTACHMENT + 1) if attachment else b''
    return service.save_details(db, auth, order_id, request_id, expected_assignment_id,
        dict(rider_name=rider_name, rider_contact=rider_contact, recipient=recipient, note=note),
        attachment.filename if attachment else None, attachment.content_type if attachment else None, payload, expected_attempt=expected_attempt)

@router.get('/{order_id}/delivery-details/{proof_id}/attachment')
def download(order_id: UUID, proof_id: UUID, db: Session = Depends(get_db), auth: AuthContext = Depends(get_auth_context)):
    body, content_type = service.attachment(db, auth, order_id, proof_id)
    def chunks():
        try:
            while data := body.read(65536):
                yield data
        finally:
            body.close()
    return StreamingResponse(chunks(), media_type=content_type, headers={'Content-Disposition': 'attachment', 'Cache-Control': 'private, no-store'})
