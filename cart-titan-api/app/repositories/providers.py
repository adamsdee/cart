from __future__ import annotations

from uuid import UUID

from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.models.operations import Provider, ProviderContractDocument


def list_providers(db: Session) -> list[Provider]:
    stmt: Select[tuple[Provider]] = select(Provider).order_by(Provider.provider_name.asc())
    return list(db.scalars(stmt))


def get_provider(db: Session, provider_code: str) -> Provider | None:
    return db.get(Provider, provider_code)


def list_provider_contract_documents(db: Session, provider_code: str) -> list[ProviderContractDocument]:
    stmt: Select[tuple[ProviderContractDocument]] = (
        select(ProviderContractDocument)
        .where(ProviderContractDocument.provider_code == provider_code)
        .order_by(ProviderContractDocument.created_at.desc())
    )
    return list(db.scalars(stmt))


def create_provider(db: Session, provider: Provider) -> Provider:
    db.add(provider)
    db.flush()
    return provider


def create_provider_contract_document(db: Session, document: ProviderContractDocument) -> ProviderContractDocument:
    db.add(document)
    db.flush()
    return document


def get_provider_contract_document(db: Session, contract_id: UUID) -> ProviderContractDocument | None:
    return db.get(ProviderContractDocument, contract_id)


def delete_provider_contract_document(db: Session, document: ProviderContractDocument) -> None:
    db.delete(document)
    db.flush()
