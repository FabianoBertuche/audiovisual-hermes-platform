"""Publicação — sempre atrás de gate humano e credencial.

Nenhum código aqui publica sozinho. A chamada exige:
  1. aprovação de publicação vinculada ao SHA-256 exato do artefato e à conta;
  2. credencial do serviço (injetada ou via variável de ambiente);
  3. sender real (adapter de upload). Sem sender, a operação é dry-run.

Publicação é Level 3 (autorização explícita). Aprovar para YouTube não
autoriza Instagram, e vice-versa.
"""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Mapping, Protocol

from . import db
from .approvals import ApprovalService
from .errors import PublishingBlocked

PLATFORM_ENV = {
    "youtube": "YOUTUBE_CLIENT_SECRETS",
    "instagram": "INSTAGRAM_ACCESS_TOKEN",
    "tiktok": "TIKTOK_ACCESS_TOKEN",
    "linkedin": "LINKEDIN_ACCESS_TOKEN",
}


class Sender(Protocol):
    def __call__(self, *, platform: str, account: str, artifact: str, metadata: Mapping[str, Any]) -> str:
        """Devolve o id externo criado pelo serviço."""


def _utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class PublishingAdapter:
    def __init__(
        self,
        *,
        credentials: Mapping[str, str] | None = None,
        sender: Sender | None = None,
        db_path: str | None = None,
    ) -> None:
        self.credentials = dict(credentials or {})
        self.sender = sender
        self.db_path = str(db_path) if db_path else None

    def _credential(self, platform: str) -> str | None:
        if platform in self.credentials:
            return self.credentials[platform]
        env_name = PLATFORM_ENV.get(platform, f"{platform.upper()}_TOKEN")
        return os.environ.get(env_name)

    def publish(
        self,
        *,
        project_id: str,
        platform: str,
        account: str,
        artifact_sha256: str,
        approval_id: str | None = None,
        approval_service: ApprovalService | None = None,
        dry_run: bool = True,
        metadata: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        if platform not in PLATFORM_ENV:
            raise PublishingBlocked(f"Plataforma não suportada: '{platform}'")

        if not self.db_path:
            raise PublishingBlocked(
                "Caminho do banco do projeto não informado (db_path); nada foi publicado."
            )

        service = approval_service or ApprovalService(self.db_path)
        allowed, reason = service.check_publication(
            project_id, artifact_sha256, platform, account
        )
        if not allowed:
            raise PublishingBlocked(f"Publicação bloqueada: {reason}")

        credential = self._credential(platform)
        if not credential and not dry_run:
            raise PublishingBlocked(
                f"Credencial de '{platform}' não configurada "
                f"(esperada {PLATFORM_ENV[platform]}); nada foi enviado."
            )

        publication_id = f"PUB-{uuid.uuid4().hex[:12].upper()}"
        record = {
            "id": publication_id,
            "project_id": project_id,
            "artifact_sha256": artifact_sha256,
            "platform": platform,
            "account": account,
            "approval_id": approval_id,
            "status": "dry_run" if dry_run else "published",
            "external_id": None,
            "created_at": _utc(),
        }

        if dry_run:
            # Dry-run grava a intenção, sem efeito externo.
            conn = db.connect(self.db_path)
            try:
                db.save_publication(conn, record)
                db.add_audit(
                    conn,
                    actor="system",
                    action="publication_dry_run",
                    project_id=project_id,
                    approval_id=approval_id,
                    details={"platform": platform, "account": account, "artifact_sha256": artifact_sha256},
                )
                conn.commit()
            finally:
                conn.close()
            return {
                "status": "dry_run",
                "publication_id": publication_id,
                "platform": platform,
                "account": account,
                "artifact_sha256": artifact_sha256,
                "message": "Dry-run registrado; nada foi publicado.",
            }

        if self.sender is None:
            raise PublishingBlocked(
                "Publicação real exige um sender de upload configurado; "
                "nada foi enviado. Use dry_run para validar a gate."
            )

        if not credential:
            raise PublishingBlocked(
                f"Credencial de '{platform}' não configurada; nada foi enviado."
            )

        artifact_path = metadata.get("artifact") if metadata else None
        if not artifact_path:
            raise PublishingBlocked("Caminho do artefato não informado para o sender.")
        external_id = self.sender(
            platform=platform,
            account=account,
            artifact=str(artifact_path),
            metadata=dict(metadata or {}),
        )
        record["external_id"] = external_id
        conn = db.connect(self.db_path)
        try:
            db.save_publication(conn, record)
            db.add_audit(
                conn,
                actor="system",
                action="publication_executed",
                project_id=project_id,
                approval_id=approval_id,
                details={
                    "platform": platform,
                    "account": account,
                    "external_id": external_id,
                    "artifact_sha256": artifact_sha256,
                },
            )
            conn.commit()
        finally:
            conn.close()
        return {**record, "status": "published"}