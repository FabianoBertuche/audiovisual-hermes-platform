"""Versionamento e integridade de arquivos.

Regras (documentos 03, 06 e 09):
- Toda versão é identificada por hash SHA-256.
- Originais nunca são sobrescritos.
- Timeline aprovada não é alterada silenciosamente: nova versão.
- Publicação aponta para a versão aprovada que a originou.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

CHUNK = 1024 * 1024


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sha256_file(path: str | Path, chunk_size: int = CHUNK) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as fh:
        while True:
            chunk = fh.read(chunk_size)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def next_version(existing: list[int] | tuple[int, ...] | None) -> int:
    return 1 + max([int(v) for v in (existing or [])] or [0])


def copy_immutable(source: str | Path, destination: str | Path) -> Path:
    """Copia sem sobrescrever: se o destino existir com mesmo conteúdo, reusa.

    Usado para originais e snapshots aprovados. Nunca move a fonte.
    """
    src = Path(source)
    dst = Path(destination)
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists():
        if sha256_file(src) == sha256_file(dst):
            return dst
        raise ValueError(f"Destino já existe com conteúdo diferente: {dst}")
    shutil.copy2(src, dst)
    return dst


def snapshot_json(payload: Mapping[str, Any], destination: str | Path) -> tuple[Path, str]:
    """Grava um snapshot imutável (JSON) e devolve (caminho, sha256)."""
    dst = Path(destination)
    dst.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True, default=str)
    digest = sha256_text(text)
    if dst.exists() and sha256_file(dst) != digest:
        raise ValueError(f"Snapshot existente foi alterado: {dst}")
    if not dst.exists():
        dst.write_text(text, encoding="utf-8")
    return dst, digest


def version_record(
    *,
    project_id: str,
    kind: str,
    artifact: str | Path,
    version: int,
    parent: str | None = None,
    metadata: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Registro de versão de um artefato (timeline, preview, render...)."""
    artifact_path = Path(artifact)
    return {
        "version_id": f"{kind.upper()}-V{version:04d}",
        "project_id": project_id,
        "kind": kind,
        "version": int(version),
        "artifact": str(artifact_path),
        "sha256": sha256_file(artifact_path),
        "size": artifact_path.stat().st_size,
        "parent": parent,
        "created_at": utc_now(),
        "metadata": dict(metadata or {}),
    }