"""Gates de aprovação e auditoria.

Cinco gates (documento 06): briefing, concept_and_script, preview,
final_material, publication.

Aprovação é vinculada a operação + artefato (hash) + conta + momento.
Aprovar um vídeo para YouTube não autoriza versão para Instagram.
Sem aprovação de publicação no hash exato, publicar é bloqueado.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Mapping

from . import db
from .errors import ApprovalRequired, ApprovalStateError

GATES: tuple[str, ...] = (
    "briefing",
    "concept_and_script",
    "preview",
    "final_material",
    "publication",
)

GATE_LABELS = {
    "briefing": "Briefing",
    "concept_and_script": "Conceito + roteiro",
    "preview": "Prévia",
    "final_material": "Material final",
    "publication": "Publicação",
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class ApprovalService:
    def __init__(self, db_path: str) -> None:
        self.db_path = str(db_path)

    # ----------------------------------------------------------------- requests
    def request(
        self,
        project_id: str,
        gate: str,
        *,
        requested_by: str,
        artifact_sha256: str | None = None,
        platform: str | None = None,
        account: str | None = None,
        note: str | None = None,
    ) -> dict[str, Any]:
        if gate not in GATES:
            raise ApprovalStateError(f"Gate desconhecido: '{gate}'")
        approval_id = db.new_id("APR")
        approval = {
            "id": approval_id,
            "project_id": project_id,
            "gate": gate,
            "artifact_sha256": artifact_sha256,
            "platform": platform,
            "account": account,
            "requested_by": requested_by,
            "reviewer": None,
            "status": "pending",
            "note": note,
            "requested_at": _now(),
            "decided_at": None,
        }
        conn = db.connect(self.db_path)
        try:
            db.save_approval(conn, approval)
            db.add_audit(
                conn,
                actor=requested_by,
                action=f"approval_requested:{gate}",
                project_id=project_id,
                approval_id=approval_id,
                details={"artifact_sha256": artifact_sha256, "platform": platform, "account": account},
            )
            conn.commit()
        finally:
            conn.close()
        return approval

    # ------------------------------------------------------------------ decide
    def decide(
        self,
        approval_id: str,
        decision: str,
        reviewer: str,
        *,
        note: str = "",
    ) -> dict[str, Any]:
        """Registra decisão humana. Só 'pending' aceita transição."""
        if decision not in ("approved", "rejected"):
            raise ApprovalStateError(f"Decisão inválida: '{decision}'")
        conn = db.connect(self.db_path)
        try:
            row = db.get_approval(conn, approval_id)
            if row is None:
                raise ApprovalStateError(f"Aprovação não encontrada: {approval_id}")
            if row["status"] != "pending":
                raise ApprovalStateError(
                    f"Aprovação {approval_id} está '{row['status']}' e não pode ser decidida de novo"
                )
            updated = dict(row)
            updated["status"] = decision
            updated["reviewer"] = reviewer
            updated["note"] = note or row.get("note")
            updated["decided_at"] = _now()
            db.save_approval(conn, updated)

            details: dict[str, Any] = {"gate": row["gate"], "decision": decision}
            if decision == "approved" and row["gate"] == "publication":
                # Só a aprovação explícita de publicação libera a flag do projeto.
                project = db.get_project(conn, row["project_id"]) or {}
                workflow = dict(project.get("workflow") or {})
                workflow["publication_approved"] = True
                project["workflow"] = workflow
                db.save_project(conn, project)
                details["publication_approved"] = True

            db.add_audit(
                conn,
                actor=reviewer,
                action=f"approval_{decision}:{row['gate']}",
                project_id=row["project_id"],
                approval_id=approval_id,
                details=details,
            )
            conn.commit()
            return updated
        finally:
            conn.close()

    def approve(self, approval_id: str, reviewer: str, *, note: str = "") -> dict[str, Any]:
        return self.decide(approval_id, "approved", reviewer, note=note)

    def reject(self, approval_id: str, reviewer: str, *, note: str = "") -> dict[str, Any]:
        return self.decide(approval_id, "rejected", reviewer, note=note)

    # ------------------------------------------------------------------- lookup
    def check_publication(
        self,
        project_id: str,
        artifact_sha256: str,
        platform: str,
        account: str,
    ) -> tuple[bool, str]:
        """Autoriza publicação só com aprovação do hash + conta + flag do projeto."""
        conn = db.connect(self.db_path)
        try:
            project = db.get_project(conn, project_id)
            if project is None:
                return False, "projeto não encontrado"
            workflow = project.get("workflow") or {}
            if not workflow.get("publication_approved"):
                return False, "projeto sem publicação aprovada (gate publication não concedido)"

            row = conn.execute(
                """
                SELECT * FROM approvals
                WHERE project_id = ? AND gate = 'publication' AND status = 'approved'
                  AND artifact_sha256 = ?
                  AND (platform = ? OR platform IS NULL)
                  AND (account = ? OR account IS NULL)
                ORDER BY decided_at DESC LIMIT 1
                """,
                (project_id, artifact_sha256, platform, account),
            ).fetchone()
            if row is None:
                return (
                    False,
                    "nenhuma aprovação de publicação vinculada a esta versão (hash) e conta",
                )
            return True, f"aprovação {row['id']} válida"
        finally:
            conn.close()

    def require_gate(
        self,
        project_id: str,
        gate: str,
        *,
        artifact_sha256: str | None = None,
    ) -> dict[str, Any]:
        """Usado por comandos que só podem rodar após um gate aprovado."""
        if gate not in GATES:
            raise ApprovalStateError(f"Gate desconhecido: '{gate}'")
        conn = db.connect(self.db_path)
        try:
            if gate == "publication":
                ok, reason = self.check_publication(project_id, artifact_sha256 or "", "", "")
                if not ok:
                    raise ApprovalRequired(reason)
                row = conn.execute(
                    "SELECT * FROM approvals WHERE project_id = ? AND gate = 'publication' "
                    "AND status = 'approved' AND artifact_sha256 = ? ORDER BY decided_at DESC LIMIT 1",
                    (project_id, artifact_sha256),
                ).fetchone()
                return dict(row)
            row = conn.execute(
                """
                SELECT * FROM approvals
                WHERE project_id = ? AND gate = ? AND status = 'approved'
                  AND (? IS NULL OR artifact_sha256 = ?)
                ORDER BY decided_at DESC LIMIT 1
                """,
                (project_id, gate, artifact_sha256, artifact_sha256),
            ).fetchone()
            if row is None:
                raise ApprovalRequired(
                    f"Gate '{gate}' não aprovado para este artefato"
                )
            return dict(row)
        finally:
            conn.close()

    def list(self, project_id: str) -> list[dict[str, Any]]:
        conn = db.connect(self.db_path)
        try:
            return db.list_approvals(conn, project_id)
        finally:
            conn.close()