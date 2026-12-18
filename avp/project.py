"""Projeto: estrutura de diretórios, manifesto, assets, timelines, render e QA.

A estrutura segue o documento 03 (WORKSPACE/CLIENTE/PRJ/00_BRIEFING ... 10_DELIVERY
e project_manifest.json). Assets são copiados para a pasta de origem do projeto;
os arquivos de origem nunca são movidos, renomeados ou sobrescritos.
"""

from __future__ import annotations

import json
import mimetypes
import re
import shutil
import uuid
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from . import db
from .approvals import ApprovalService
from .contracts import validate_project, validate_timeline_semantics
from .errors import AssetNotFound, AVPError
from .ffmpeg_adapter import FFmpegAdapter, FFmpegConfig
from .qa import run_qa
from .versioning import sha256_file, utc_now, version_record

CATEGORIES = {"video", "audio", "image", "subtitle", "music", "sfx", "document", "other"}

AGENTS_SEED: tuple[dict[str, Any], ...] = (
    {"id": "executive_director", "name": "Diretor Executivo", "mission": "Interpretar demandas, planejar, delegar, coordenar e controlar aprovações.", "can_publish": False, "tools": ["orchestration", "approvals", "project_management"]},
    {"id": "research", "name": "Pesquisa e Inteligência", "mission": "Descobrir oportunidades, pesquisar mercados, referências e fontes confiáveis.", "can_publish": False, "tools": ["research"]},
    {"id": "strategy", "name": "Estratégia Editorial", "mission": "Transformar pesquisa em plano de comunicação e produção.", "can_publish": False, "tools": ["planning"]},
    {"id": "script", "name": "Roteiro e Narrativa", "mission": "Desenvolver conteúdo verbal e narrativo.", "can_publish": False, "tools": ["scripting"]},
    {"id": "art_direction", "name": "Direção de Arte", "mission": "Garantir unidade estética, thumbnails, identidade e assets visuais.", "can_publish": False, "tools": ["assets"]},
    {"id": "production", "name": "Produção Audiovisual", "mission": "Preparar e gerar materiais audiovisuais e assets.", "can_publish": False, "tools": ["production"]},
    {"id": "editing", "name": "Edição e Pós-produção", "mission": "Montar, editar, legendar, tratar áudio e renderizar.", "can_publish": False, "tools": ["editing", "ffmpeg"]},
    {"id": "distribution", "name": "Distribuição", "mission": "Preparar metadados, formatos, canais e publicação (após aprovação).", "can_publish": False, "tools": ["distribution"]},
    {"id": "analytics", "name": "Análise e Otimização", "mission": "Avaliar retenção, desempenho, qualidade e recomendar melhorias.", "can_publish": False, "tools": ["analytics"]},
)

DIRS = (
    "00_BRIEFING",
    "01_RESEARCH",
    "02_CREATIVE",
    "03_PRE_PRODUCTION",
    "04_ASSETS/originals",
    "04_ASSETS/generated",
    "04_ASSETS/stock",
    "04_ASSETS/voice",
    "04_ASSETS/music",
    "04_ASSETS/sound_effects",
    "04_ASSETS/references",
    "04_ASSETS/approved",
    "04_ASSETS/metadata",
    "05_TIMELINE",
    "06_PREVIEWS",
    "07_RENDER",
    "08_QUALITY",
    "09_APPROVALS",
    "10_DELIVERY",
    ".avp",
)


def _slug(value: str, limit: int = 40) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9._-]+", "-", value).strip("-")
    return (cleaned or "cliente")[:limit]


def _client_id(client: str) -> str:
    import hashlib

    return "CLI-" + hashlib.sha256(client.encode("utf-8")).hexdigest()[:8].upper()


def _next_asset_id(assets: Sequence[Mapping[str, Any]]) -> str:
    highest = 0
    for asset in assets:
        match = re.match(r"AST-(\d+)$", str(asset.get("id", "")))
        if match:
            highest = max(highest, int(match.group(1)))
    return f"AST-{highest + 1:04d}"


class Project:
    def __init__(self, root: str | Path, manifest: Mapping[str, Any], db_path: str | Path | None = None) -> None:
        self.root = Path(root)
        self.manifest: dict[str, Any] = json.loads(json.dumps(manifest))
        self.db_path = Path(db_path) if db_path else self.root / ".avp" / "project.db"
        self._timeline_id: str | None = None

    # ---------------------------------------------------------------- construção
    @classmethod
    def create(
        cls,
        base: str | Path,
        client: str,
        name: str,
        project_type: str,
        *,
        objective: str = "",
        target_audience: str = "",
        brief: str | Path | Mapping[str, Any] | None = None,
        deliverables: Sequence[Mapping[str, Any]] | None = None,
        brand: Mapping[str, Any] | None = None,
        project_id: str | None = None,
    ) -> "Project":
        base_path = Path(base).expanduser().resolve()
        base_path.mkdir(parents=True, exist_ok=True)
        pid = project_id or f"PRJ-{uuid.uuid4().hex[:4].upper()}"
        client_folder = _slug(client)
        project_dir = base_path / "WORKSPACE" / client_folder / pid
        if project_dir.exists() and any(project_dir.iterdir()):
            raise AVPError(f"Pasta de projeto já existe e não está vazia: {project_dir}")
        for relative in DIRS:
            (project_dir / relative).mkdir(parents=True, exist_ok=True)

        briefing: dict[str, Any] = {}
        if brief is not None:
            if isinstance(brief, (str, Path)):
                briefing = json.loads(Path(brief).read_text(encoding="utf-8"))
            else:
                briefing = dict(brief)

        manifest = {
            "project_id": pid,
            "client": client,
            "client_id": _client_id(client),
            "name": name,
            "project_type": project_type,
            "objective": objective,
            "target_audience": target_audience,
            "brand": dict(brand or {"name": client, "visual_identity": "", "tone_of_voice": ""}),
            "deliverables": list(deliverables or []),
            "workflow": {
                "current_stage": "briefing",
                "approval_required": True,
                "publication_approved": False,
            },
            "assets": {"count": 0, "items": []},
            "visual_bible": "",
            "briefing": briefing,
            "timelines": [],
            "renders": [],
            "qa": [],
            "approvals": [],
            "versions": [],
            "created_at": utc_now(),
            "updated_at": utc_now(),
        }
        validate_project(manifest)

        project = cls(project_dir, manifest, db_path=project_dir / ".avp" / "project.db")
        db.init_db(project.db_path)
        project.save()
        conn = db.connect(project.db_path)
        try:
            for agent in AGENTS_SEED:
                db.add_agent(conn, agent)
            conn.commit()
        finally:
            conn.close()
        return project

    @classmethod
    def open(cls, project_dir: str | Path, db_path: str | Path | None = None) -> "Project":
        root = Path(project_dir).expanduser().resolve()
        manifest_path = root / "project_manifest.json"
        if not manifest_path.is_file():
            raise AssetNotFound(f"Manifesto não encontrado: {manifest_path}")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        db_file = Path(db_path) if db_path else root / ".avp" / "project.db"
        if not db_file.exists():
            db.init_db(db_file)
        return cls(root, manifest, db_path=db_file)

    @property
    def project_id(self) -> str:
        return str(self.manifest["project_id"])

    @property
    def project_dir(self) -> Path:
        return self.root

    # --------------------------------------------------------------- manifest
    def save(self) -> None:
        self.manifest["updated_at"] = utc_now()
        validate_project(self.manifest)
        path = self.project_dir / "project_manifest.json"
        temp = path.with_suffix(".json.tmp")
        temp.write_text(
            json.dumps(self.manifest, ensure_ascii=False, indent=2, sort_keys=True),
            encoding="utf-8",
        )
        temp.replace(path)
        conn = db.connect(self.db_path)
        try:
            db.save_project(conn, self.manifest)
            conn.commit()
        finally:
            conn.close()

    def refresh(self) -> dict[str, Any]:
        """Recarrega o manifesto a partir do banco (fonte de verdade de estados)."""
        conn = db.connect(self.db_path)
        try:
            stored = db.get_project(conn, self.project_id)
        finally:
            conn.close()
        if stored is None:
            raise AVPError(f"Projeto não encontrado no banco: {self.project_id}")
        stored.pop("_created_at", None)
        stored.pop("_updated_at", None)
        self.manifest = stored
        self.save()
        return self.manifest

    # ----------------------------------------------------------------- assets
    def add_asset(
        self,
        source: str | Path,
        category: str,
        *,
        generated: bool = False,
        **meta: Any,
    ) -> dict[str, Any]:
        if category not in CATEGORIES:
            raise AVPError(f"Categoria inválida: '{category}' (use {sorted(CATEGORIES)})")
        src = Path(source).expanduser().resolve()
        if not src.is_file():
            raise AssetNotFound(f"Asset não encontrado: {src}")

        sha = sha256_file(src)
        assets = self._asset_items()
        existing = next((item for item in assets if item.get("sha256") == sha), None)
        if existing is not None:
            existing.setdefault("meta", {}).update(meta)
            self.save()
            return existing

        folder = "generated" if generated else "originals"
        destination = self.project_dir / "04_ASSETS" / category / folder / f"{sha[:16]}__{src.name}"
        destination.parent.mkdir(parents=True, exist_ok=True)
        if not destination.exists():
            shutil.copy2(src, destination)

        asset = {
            "id": _next_asset_id(assets),
            "project_id": self.project_id,
            "client_id": self.manifest.get("client_id", ""),
            "category": category,
            "file_path": str(destination),
            "original_path": str(src),
            "sha256": sha,
            "mime": mimetypes.guess_type(src.name)[0] or "application/octet-stream",
            "size": destination.stat().st_size,
            "generated": bool(generated),
            "meta": dict(meta),
            "created_at": utc_now(),
        }
        assets.append(asset)
        self.manifest["assets"] = {"count": len(assets), "items": assets}
        conn = db.connect(self.db_path)
        try:
            db.save_asset(conn, asset)
            db.add_audit(
                conn,
                actor="executive_director",
                action="asset_ingested",
                project_id=self.project_id,
                files=[str(src), str(destination)],
                details={"asset_id": asset["id"], "category": category, "sha256": sha},
            )
            conn.commit()
        finally:
            conn.close()
        self.save()
        return asset

    def asset_path(self, asset: str) -> Path | None:
        """Resolve ID de asset ou caminho direto para arquivo existente."""
        candidate = Path(asset).expanduser()
        if candidate.is_file():
            return candidate.resolve()
        for item in self._asset_items():
            if item["id"] == asset or item.get("sha256") == asset:
                return Path(item["file_path"])
        return None

    def _asset_items(self) -> list[dict[str, Any]]:
        """Lista de assets no manifesto (o schema exige objeto contendo itens)."""
        assets = self.manifest.get("assets")
        if isinstance(assets, list):
            return assets
        if not isinstance(assets, dict):
            self.manifest["assets"] = {"count": 0, "items": []}
            return self.manifest["assets"]["items"]
        return assets.setdefault("items", [])

    def assets(self) -> list[dict[str, Any]]:
        """Lista pública de assets do projeto."""
        return self._asset_items()

    def _resolve_asset(self, asset: str) -> str:
        path = self.asset_path(asset)
        if path is None:
            raise AssetNotFound(f"Asset não encontrado no projeto: '{asset}'")
        return str(path)

    # -------------------------------------------------------------- timelines
    def save_timeline(self, timeline: Mapping[str, Any]) -> dict[str, Any]:
        data = json.loads(json.dumps(timeline, ensure_ascii=False))
        data["project_id"] = self.project_id
        versions = [int(item.get("version") or 0) for item in self.manifest.get("timelines") or []]
        data["version"] = max(versions, default=0) + 1
        validate_timeline_semantics(data, resolver=self._resolve_asset)

        conn = db.connect(self.db_path)
        try:
            timeline_id = db.save_timeline(conn, data)
            conn.commit()
        finally:
            conn.close()

        path = self.project_dir / "05_TIMELINE" / f"timeline_v{data['version']:02d}.json"
        path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True),
            encoding="utf-8",
        )
        summary = {
            "version": data["version"],
            "timeline_id": timeline_id,
            "path": str(path),
            "sha256": sha256_file(path),
            "total_duration": _timeline_duration(data),
        }
        self.manifest.setdefault("timelines", []).append(summary)
        timeline_record = version_record(
            project_id=self.project_id,
            kind="timeline",
            artifact=path,
            version=data["version"],
            metadata={"timeline_id": timeline_id, "sha256": summary["sha256"]},
        )
        # Schema do projeto: `versions` é lista de strings (ids). Detalhes completos
        # ficam em version_records, sem violar o contrato.
        self.manifest.setdefault("versions", []).append(timeline_record["version_id"])
        self.manifest.setdefault("version_records", []).append(timeline_record)
        self._timeline_id = timeline_id
        self.save()
        return data

    def load_timeline(self, version: int | str | None = None) -> dict[str, Any]:
        if version is None:
            entries = self.manifest.get("timelines") or []
            if not entries:
                raise AssetNotFound("Nenhuma timeline salva neste projeto")
            entry = max(entries, key=lambda item: int(item.get("version") or 0))
            path = Path(entry["path"])
            self._timeline_id = entry.get("timeline_id")
        else:
            matches = [item for item in self.manifest.get("timelines") or [] if int(item.get("version") or 0) == int(version)]
            if not matches:
                raise AssetNotFound(f"Timeline v{version} não encontrada")
            entry = matches[-1]
            path = Path(entry["path"])
            self._timeline_id = entry.get("timeline_id")
        data = json.loads(path.read_text(encoding="utf-8"))
        data["project_id"] = self.project_id
        return data

    def list_timelines(self) -> list[dict[str, Any]]:
        return sorted(self.manifest.get("timelines") or [], key=lambda item: int(item.get("version") or 0))

    # ----------------------------------------------------------------- render
    def render(
        self,
        *,
        preset: str = "final",
        output: str | Path | None = None,
        require_gate: str | None = None,
        adapter: FFmpegAdapter | None = None,
    ) -> dict[str, Any]:
        from .approvals import ApprovalService

        timeline = self.load_timeline()
        if require_gate:
            ApprovalService(str(self.db_path)).require_gate(self.project_id, require_gate)

        adapter = adapter or FFmpegAdapter(
            FFmpegConfig(cache_dir=self.project_dir / ".avp" / "render_cache")
        )
        if output is None:
            digest = sha256_file(self.project_dir / "05_TIMELINE" / f"timeline_v{timeline['version']:02d}.json")
            filename = f"{self.project_id}_{preset}_{digest[:8]}.mp4"
        else:
            filename = Path(output)
        output_path = Path(filename)
        if not output_path.is_absolute():
            output_path = self.project_dir / "07_RENDER" / output_path

        result = adapter.render(timeline, output_path, preset=preset, resolver=self._resolve_asset)
        artifact_sha = sha256_file(output_path)

        conn = db.connect(self.db_path)
        try:
            render_id = db.new_id("RND")
            db.save_render(
                conn,
                {
                    "id": render_id,
                    "project_id": self.project_id,
                    "timeline_id": self._timeline_id,
                    "output_path": str(output_path),
                    "preset": preset,
                    "plan_hash": result["plan_hash"],
                    "sha256": artifact_sha,
                    "cached": bool(result.get("cached")),
                    "duration": result.get("duration"),
                    "size": result.get("size"),
                    "created_at": utc_now(),
                },
            )
            db.add_audit(
                conn,
                actor="editing",
                action="render_completed",
                project_id=self.project_id,
                files=[str(output_path)],
                details={
                    "preset": preset,
                    "plan_hash": result["plan_hash"],
                    "sha256": artifact_sha,
                    "cached": bool(result.get("cached")),
                    "timeline_version": timeline["version"],
                },
            )
            conn.commit()
        finally:
            conn.close()

        version_number = len(
            [
                item
                for item in self.manifest.get("version_records") or []
                if item.get("kind") == "render"
            ]
        ) + 1
        record = version_record(
            project_id=self.project_id,
            kind="render",
            artifact=output_path,
            version=version_number,
            metadata={
                "preset": preset,
                "plan_hash": result["plan_hash"],
                "sha256": artifact_sha,
                "cached": bool(result.get("cached")),
                "timeline_version": timeline["version"],
            },
        )
        self.manifest.setdefault("versions", []).append(record["version_id"])
        self.manifest.setdefault("version_records", []).append(record)
        self.manifest.setdefault("renders", []).append(
            {
                "id": render_id,
                "output": str(output_path),
                "sha256": artifact_sha,
                "preset": preset,
                "plan_hash": result["plan_hash"],
                "cached": bool(result.get("cached")),
                "version_id": record["version_id"],
                "timeline_version": timeline["version"],
                "created_at": utc_now(),
            }
        )
        self.save()
        return {
            "output": str(output_path),
            "sha256": artifact_sha,
            "version_id": record["version_id"],
            "preset": preset,
            "plan_hash": result["plan_hash"],
            "cached": bool(result.get("cached")),
            "duration": result.get("duration"),
            "size": result.get("size"),
            "subtitle_warning": result.get("subtitle_warning"),
        }

    # --------------------------------------------------------------------- QA
    def qa(
        self,
        *,
        video: str | Path | None = None,
        checklist: Sequence[Mapping[str, Any]] | None = None,
        require_audio: bool = True,
    ) -> dict[str, Any]:
        timeline = self.load_timeline()
        if video is None:
            renders = self.manifest.get("renders") or []
            if not renders:
                raise AVPError("Nenhum render para avaliar; informe --video")
            latest = max(renders, key=lambda item: str(item.get("created_at") or ""))
            video_path = Path(latest["output"])
        else:
            video_path = Path(video).expanduser()

        profile = timeline["profile"]
        expected = {
            "width": profile.get("width"),
            "height": profile.get("height"),
            "fps": profile.get("fps"),
            "duration": _timeline_duration(timeline),
            "aspect_ratio": _aspect_ratio(profile),
        }
        report = run_qa(
            video_path,
            expected=expected,
            require_audio=require_audio,
            checklist=checklist,
        )
        report["project_id"] = self.project_id
        report["timeline_version"] = timeline["version"]

        quality_dir = self.project_dir / "08_QUALITY"
        quality_dir.mkdir(parents=True, exist_ok=True)
        video_sha = sha256_file(video_path)
        digest = video_sha[:12]
        report_path = quality_dir / f"qa_{digest}.json"
        report["report_file"] = str(report_path)
        report["sha256"] = video_sha
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        self.manifest.setdefault("qa", []).append(
            {
                "file": str(report_path),
                "status": report["status"],
                "video": str(video_path),
                "sha256": video_sha,
                "timeline_version": timeline["version"],
                "created_at": utc_now(),
            }
        )
        self.save()
        return report

    # --------------------------------------------------------------- approvals
    @property
    def approvals(self) -> ApprovalService:
        return ApprovalService(str(self.db_path))

    def approval_records(self) -> list[dict[str, Any]]:
        conn = db.connect(self.db_path)
        try:
            return db.list_approvals(conn, self.project_id)
        finally:
            conn.close()


def _timeline_duration(timeline: Mapping[str, Any]) -> float:
    return round(
        max(
            (float(c["start"]) + float(c["duration"]) for t in timeline.get("tracks") or [] for c in t.get("clips") or []),
            default=0.0,
        ),
        3,
    )


def _aspect_ratio(profile: Mapping[str, Any]) -> str | None:
    width, height = profile.get("width"), profile.get("height")
    if not width or not height:
        return None
    from fractions import Fraction

    try:
        return f"{Fraction(int(width), int(height))}"
    except Exception:
        return None