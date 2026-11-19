"""Optional, append-only delivery details on the existing proof record."""
import hashlib
import json
from datetime import UTC, datetime
from uuid import UUID

from fastapi import HTTPException
from botocore.exceptions import BotoCoreError, ClientError
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models import FulfillmentProof, FulfillmentEvent
from app.services.operations import _require_operation_context
from app.services.object_storage import _build_object_storage_client, _ensure_storage_is_configured
from app.config import get_settings

PROOF_TYPE = 'optional_delivery_details'
MAX_ATTACHMENT = 10 * 1024 * 1024
FIELDS = ('rider_name', 'rider_contact', 'recipient', 'note')


def _context(db, auth, order_id, *, write=False, lock=False):
    context = _require_operation_context(db, order_id, lock=lock)
    provider = 'provider_user' in auth.role_codes
    if provider:
        current = context.assignments[0] if context.assignments else None
        if not current or current.provider_code != auth.provider_code:
            raise HTTPException(403, 'Order is not currently assigned to this provider')
    elif ('proof.capture' if write else 'order.read') not in auth.permissions:
        raise HTTPException(403, 'forbidden')
    return context


def _value(row):
    try:
        value = json.loads(row.proof_value_text or '{}')
        return value if isinstance(value, dict) else {}
    except ValueError:
        return {}


def _item(row, current, attempt):
    value = _value(row)
    return dict(id=str(row.id), assignment_id=value.get('assignment_id'), current_attempt=value.get('assignment_id') == current and value.get('attempt_number', 1) == attempt,
                **{key: value.get(key) for key in FIELDS}, captured_by=row.captured_by, captured_at=row.captured_at,
                attachment_name=value.get('attachment_name'), has_attachment=bool(value.get('storage_key')))


def list_details(db, auth, order_id):
    context = _context(db, auth, order_id)
    current = str(context.assignments[0].id) if context.assignments else None
    rows = db.scalars(select(FulfillmentProof).where(FulfillmentProof.order_operation_id == order_id,
                      FulfillmentProof.proof_type == PROOF_TYPE).order_by(FulfillmentProof.captured_at.desc(), FulfillmentProof.id)).all()
    if 'provider_user' in auth.role_codes:
        rows = [row for row in rows if _value(row).get('assignment_id') == current]
    return dict(assignment_id=current, attempt_number=context.operation.attempt_number, items=[_item(row, current, context.operation.attempt_number) for row in rows])


def save_details(db: Session, auth, order_id: UUID, request_id: UUID, expected_assignment_id: UUID | None,
                 fields: dict, file_name=None, content_type=None, payload=b'', expected_attempt=None):
    context = _context(db, auth, order_id, write=True, lock=True)
    current = str(context.assignments[0].id) if context.assignments else None
    expected = str(expected_assignment_id) if expected_assignment_id else None
    values = {key: str(fields.get(key) or '').strip() for key in FIELDS}
    if any(len(value) > (2000 if key == 'note' else 255) for key, value in values.items()):
        raise HTTPException(422, 'Keep rider and recipient fields under 255 characters and notes under 2000')
    if len(payload) > MAX_ATTACHMENT:
        raise HTTPException(413, 'Keep the optional attachment under 10 MB')
    if not any(values.values()) and not payload:
        return dict(status='no_change', id=None)
    media_type = None
    if payload:
        if payload.startswith(b'%PDF-'):
            media_type = 'application/pdf'
        elif payload.startswith(b'\xff\xd8\xff'):
            media_type = 'image/jpeg'
        elif payload.startswith(b'\x89PNG\r\n\x1a\n'):
            media_type = 'image/png'
        elif payload.startswith(b'RIFF') and payload[8:12] == b'WEBP':
            media_type = 'image/webp'
        if media_type is None:
            raise HTTPException(415, 'Choose a JPG, PNG, WEBP or PDF attachment')
    fingerprint_values = dict(order_id=str(order_id), assignment_id=expected, values=values,
        attachment_sha256=hashlib.sha256(payload).hexdigest(), attachment_name=file_name)
    if expected_attempt is not None:
        fingerprint_values['attempt_number'] = expected_attempt
    fingerprint = hashlib.sha256(json.dumps(fingerprint_values, sort_keys=True).encode()).hexdigest()
    previous = db.get(FulfillmentProof, request_id)
    if previous:
        value = _value(previous)
        if previous.order_operation_id != order_id or previous.proof_type != PROOF_TYPE or value.get('fingerprint') != fingerprint or previous.captured_by != auth.email:
            raise HTTPException(409, 'This save reference already belongs to different details')
        return dict(status='no_change', id=str(previous.id))
    if expected != current or (expected_attempt is not None and expected_attempt != context.operation.attempt_number) or (context.operation.attempt_started_at is not None and expected_attempt is None):
        raise HTTPException(409, 'The delivery attempt changed. Refresh before saving these optional details.')
    values.update(assignment_id=current, attempt_number=context.operation.attempt_number, fingerprint=fingerprint)
    settings = get_settings()
    storage = None
    key = None
    if payload:
        key = '/'.join(filter(None, [settings.object_storage_prefix.strip('/'), 'delivery-evidence', str(order_id), str(request_id)]))
        try:
            _ensure_storage_is_configured(settings)
            storage = _build_object_storage_client(settings)
            storage.put_object(Bucket=settings.object_storage_bucket, Key=key, Body=payload, ContentType=media_type, ACL='private')
        except (HTTPException, BotoCoreError, ClientError) as exc:
            raise HTTPException(503, 'The optional attachment could not be saved. Retry later or save the text without a file.') from exc
        values.update(storage_key=key, attachment_name=(file_name or 'Attachment').replace('\\', '/').rsplit('/', 1)[-1][:255], content_type=media_type)
    try:
        db.add(FulfillmentProof(id=request_id, order_operation_id=order_id, proof_type=PROOF_TYPE,
            proof_status='recorded', proof_value_text=json.dumps(values), captured_by=auth.email, captured_at=datetime.now(UTC)))
        db.add(FulfillmentEvent(order_operation_id=order_id, event_type='optional_delivery_details_saved',
            from_status=context.operation.current_status, to_status=context.operation.current_status,
            actor_type='provider' if 'provider_user' in auth.role_codes else 'user', actor_ref=auth.email,
            note=f'Optional details saved for assignment {current or "not yet assigned"}; evidence {request_id}.'))
        db.commit()
    except Exception:
        db.rollback()
        # A failed commit can have an uncertain result. Keep the private, deterministic
        # object so retry/readback cannot find a committed proof with a deleted file.
        raise
    return dict(status='saved', id=str(request_id))


def attachment(db, auth, order_id, proof_id):
    context = _context(db, auth, order_id)
    row = db.get(FulfillmentProof, proof_id)
    if not row or row.order_operation_id != order_id or row.proof_type != PROOF_TYPE:
        raise HTTPException(404, 'Attachment not found')
    value = _value(row)
    current = str(context.assignments[0].id) if context.assignments else None
    if 'provider_user' in auth.role_codes and value.get('assignment_id') != current:
        raise HTTPException(403, 'This evidence belongs to an earlier delivery attempt')
    if not value.get('storage_key'):
        raise HTTPException(404, 'No attachment was saved')
    settings = get_settings()
    response = _build_object_storage_client(settings).get_object(Bucket=settings.object_storage_bucket, Key=value['storage_key'])
    return response['Body'], value.get('content_type') or 'application/octet-stream'
