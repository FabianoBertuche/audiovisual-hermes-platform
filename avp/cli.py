"""CLI da plataforma AVP.

Uso rápido:
    avp project create --base ./workspace --client "Cliente" --name "Campanha" --type commercial_video
    avp project asset --project <dir> --source footage.mp4 --category video
    avp timeline init --project <dir> --profile 1920x1080 --fps 30
    avp timeline add --project <dir> --track v1 --asset AST-0001 --scene S1 --start 0 --duration 5
    avp render --project <dir> --preset final
    avp qa --project <dir>
    avp approve --project <dir> --gate preview --artifact <sha> --reviewer "Fabiano"
    avp publish --project <dir> --platform youtube --account canal --approval-id APR-...
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Sequence

from . import __version__
from .approvals import GATES, ApprovalService
from .errors import AVPError
from .ffmpeg_adapter import FFmpegAdapter, ensure_tools
from .project import Project
from .publishing import PLATFORM_ENV
from .qa import qa_exit_code
from .versioning import sha256_file


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True, default=str)


def _print(value: Any) -> None:
    print(_json(value))


def _project(path: str | Path) -> Project:
    return Project.open(Path(path))


def _resolve_artifact(value: str | Path | None) -> str | None:
    if value is None:
        return None
    path = Path(value).expanduser()
    if path.is_file():
        return sha256_file(path)
    return str(value)


def _meta_pairs(values: Sequence[str] | None) -> dict[str, str]:
    meta: dict[str, str] = {}
    for item in values or []:
        if "=" not in item:
            raise AVPError(f"Parâmetro de meta inválido (use chave=valor): '{item}'")
        key, value = item.split("=", 1)
        meta[key] = value
    return meta


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="avp",
        description="Plataforma Audiovisual Inteligente para Hermes Agent (produção + aprovação humana)",
    )
    parser.add_argument("--version", action="version", version=f"avp {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    # ------------------------------------------------------------ project
    p_create = sub.add_parser("project", help="Comandos de projeto")
    project_sub = p_create.add_subparsers(dest="project_command", required=True)

    p_new = project_sub.add_parser("create", help="Criar projeto e estrutura de pastas")
    p_new.add_argument("--base", required=True, help="Raiz de workspace (ex.: C:\\FB\\YT-Agents\\workspace)")
    p_new.add_argument("--client", required=True)
    p_new.add_argument("--name", required=True)
    p_new.add_argument("--type", dest="project_type", required=True, help="ex.: commercial_video")
    p_new.add_argument("--objective", default="")
    p_new.add_argument("--audience", default="")
    p_new.add_argument("--brief", help="JSON de briefing opcional")
    p_new.add_argument("--project-id", default=None)

    p_asset = project_sub.add_parser("asset", help="Ingerir asset (copia sem alterar a origem)")
    p_asset.add_argument("--project", required=True, help="Diretório do projeto")
    p_asset.add_argument("--source", required=True)
    p_asset.add_argument("--category", required=True, help="video/audio/image/subtitle/music/sfx/document/other")
    p_asset.add_argument("--generated", action="store_true", help="Marcar como gerado (não original)")
    p_asset.add_argument("--meta", action="append", default=[], help="chave=valor (repetível)")

    # ------------------------------------------------------------ timeline
    p_tl = sub.add_parser("timeline", help="Criar e editar a timeline própria")
    tl_sub = p_tl.add_subparsers(dest="timeline_command", required=True)

    p_tl_init = tl_sub.add_parser("init", help="Criar timeline v1 com trilhas v1/a1/s1")
    p_tl_init.add_argument("--project", required=True)
    p_tl_init.add_argument("--profile", default="1920x1080", help="WxH (padrão 1920x1080)")
    p_tl_init.add_argument("--fps", type=float, default=30.0)
    p_tl_init.add_argument("--audio-sample-rate", type=int, default=48000)

    p_tl_add = tl_sub.add_parser("add", help="Adicionar clip a uma trilha")
    p_tl_add.add_argument("--project", required=True)
    p_tl_add.add_argument("--track", default="v1", help="ID da trilha (v1/a1/s1) ou tipo (video/audio/subtitle)")
    p_tl_add.add_argument("--asset", required=True, help="ID do asset (AST-0001) ou caminho")
    p_tl_add.add_argument("--scene", required=True)
    p_tl_add.add_argument("--start", type=float, required=True)
    p_tl_add.add_argument("--duration", type=float, required=True)
    p_tl_add.add_argument("--source-in", type=float, default=0.0)
    p_tl_add.add_argument("--volume", type=float, default=1.0)
    p_tl_add.add_argument("--effect", action="append", default=[], help="fade_in/fade_out (repetível)")

    p_tl_show = tl_sub.add_parser("show", help="Mostrar timeline")
    p_tl_show.add_argument("--project", required=True)
    p_tl_show.add_argument("--version", default=None)

    p_tl_list = tl_sub.add_parser("list", help="Listar versões da timeline")
    p_tl_list.add_argument("--project", required=True)

    # ---------------------------------------------------------------- render
    p_render = sub.add_parser("render", help="Renderizar timeline com FFmpeg")
    p_render.add_argument("--project", required=True)
    p_render.add_argument("--output", default=None, help="Caminho de saída (padrão em 07_RENDER)")
    p_render.add_argument("--preset", choices=("preview", "review", "final"), default="final")
    p_render.add_argument("--require-gate", choices=GATES, default=None, help="Gate que deve estar aprovado")

    # -------------------------------------------------------------------- qa
    p_qa = sub.add_parser("qa", help="Rodar QA automatizado")
    p_qa.add_argument("--project", required=True)
    p_qa.add_argument("--video", default=None)
    p_qa.add_argument("--checklist", default=None, help="JSON com lista de itens editoriais")
    p_qa.add_argument("--no-audio-required", action="store_true")

    # -------------------------------------------------------------- approvals
    p_app = sub.add_parser("approve", help="Registrar decisão humana em um gate")
    p_app.add_argument("--project", required=True)
    p_app.add_argument("--gate", required=True, choices=GATES)
    p_app.add_argument("--artifact", default=None, help="SHA-256 ou caminho do artefato")
    p_app.add_argument("--reviewer", required=True)
    p_app.add_argument("--platform", default=None)
    p_app.add_argument("--account", default=None)
    p_app.add_argument("--note", default="")

    p_rej = sub.add_parser("reject", help="Registrar recusa humana em um gate")
    p_rej.add_argument("--project", required=True)
    p_rej.add_argument("--gate", required=True, choices=GATES)
    p_rej.add_argument("--artifact", default=None)
    p_rej.add_argument("--reviewer", required=True)
    p_rej.add_argument("--platform", default=None)
    p_rej.add_argument("--account", default=None)
    p_rej.add_argument("--note", default="")

    # ------------------------------------------------------------- publishing
    p_pub = sub.add_parser("publish", help="Publicar (dry-run por padrão; exige aprovação)")
    p_pub.add_argument("--project", required=True)
    p_pub.add_argument("--platform", required=True, choices=tuple(PLATFORM_ENV))
    p_pub.add_argument("--account", required=True)
    p_pub.add_argument("--approval-id", required=True)
    p_pub.add_argument("--artifact", default=None, help="SHA-256 ou caminho (padrão: último render)")
    p_pub.add_argument("--execute", action="store_true", help="Tentar publicação real (exige sender configurado)")

# ------------------------------------------------------------ brief -> video
    p_brief = sub.add_parser("brief-to-video", help="Criar vídeo a partir de script em texto")
    p_brief.add_argument("--script", required=True, help="JSON com cenas (headline/text/seconds/color)")
    p_brief.add_argument("--out", required=True, help="Saída .mp4")
    p_brief.add_argument("--voice", choices=("auto", "on", "off"), default="auto")
    p_brief.add_argument("--rate", type=int, default=175, help="Velocidade da narração")

    # ---------------------------------------------------------------- analyze
    p_an = sub.add_parser("analyze", help="Analisar mídia (FFprobe/áudio/cenas/quadros)")
    p_an.add_argument("--input", required=True)
    p_an.add_argument("--out", default=None, help="Gravar JSON de análise")
    p_an.add_argument("--workdir", default=None)
    p_an.add_argument("--transcript-model", default=None, help="Modelo Whisper.cpp (opcional)")
    p_an.add_argument("--language", default=None)
    p_an.add_argument("--no-frames", action="store_true")

    # ----------------------------------------------------------------- audit
    p_audit = sub.add_parser("audit", help="Ver trilha de auditoria do projeto")
    p_audit.add_argument("--project", required=True)
    p_audit.add_argument("--limit", type=int, default=30)

    # -------------------------------------------------------- versions/list
    p_ver = sub.add_parser("versions", help="Listar versões do projeto")
    p_ver.add_argument("--project", required=True)

    return parser


def _cmd_project_create(args: argparse.Namespace) -> int:
    brief = Path(args.brief) if args.brief else None
    project = Project.create(
        args.base,
        args.client,
        args.name,
        args.project_type,
        objective=args.objective,
        target_audience=args.audience,
        brief=brief,
        project_id=args.project_id,
    )
    _print(
        {
            "project_id": project.project_id,
            "project_dir": str(project.project_dir),
            "db": str(project.db_path),
            "manifest": str(project.project_dir / "project_manifest.json"),
        }
    )
    return 0


def _cmd_project_asset(args: argparse.Namespace) -> int:
    project = _project(args.project)
    asset = project.add_asset(args.source, args.category, generated=args.generated, **_meta_pairs(args.meta))
    _print(asset)
    return 0


def _cmd_timeline_init(args: argparse.Namespace) -> int:
    project = _project(args.project)
    try:
        width, height = (int(part) for part in args.profile.lower().split("x"))
    except Exception as exc:
        raise AVPError(f"Perfil inválido: '{args.profile}' (use WxH, ex.: 1920x1080)") from exc
    timeline = {
        "project_id": project.project_id,
        "profile": {
            "width": width,
            "height": height,
            "fps": args.fps,
            "audio_sample_rate": args.audio_sample_rate,
        },
        "tracks": [
            {"id": "v1", "type": "video", "clips": []},
            {"id": "a1", "type": "audio", "clips": []},
            {"id": "s1", "type": "subtitle", "clips": []},
        ],
    }
    saved = project.save_timeline(timeline)
    _print({"version": saved["version"], "profile": saved["profile"], "tracks": len(saved["tracks"])})
    return 0


def _resolve_track(project: Project, timeline: dict[str, Any], requested: str) -> dict[str, Any]:
    for track in timeline["tracks"]:
        if track["id"] == requested:
            return track
    matches = [t for t in timeline["tracks"] if t["type"] == requested]
    if len(matches) == 1:
        return matches[0]
    raise AVPError(f"Trilha '{requested}' não encontrada (IDs: {[t['id'] for t in timeline['tracks']]})")


def _cmd_timeline_add(args: argparse.Namespace) -> int:
    project = _project(args.project)
    timeline = project.load_timeline()
    track = _resolve_track(project, timeline, args.track)
    asset_path = project.asset_path(args.asset)
    if asset_path is None:
        raise AVPError(f"Asset não encontrado no projeto: '{args.asset}'")
    track["clips"].append(
        {
            "scene_id": args.scene,
            "asset": args.asset,
            "start": args.start,
            "duration": args.duration,
            "source_in": args.source_in,
            "volume": args.volume,
            "effects": list(args.effect),
        }
    )
    # Mantém a referência canônica: ID do asset quando possível.
    for item in project.assets():
        if item["file_path"] == str(asset_path):
            track["clips"][-1]["asset"] = item["id"]
            break
    saved = project.save_timeline(timeline)
    _print(
        {
            "version": saved["version"],
            "track": track["id"],
            "scene_id": args.scene,
            "asset": track["clips"][-1]["asset"],
            "start": args.start,
            "duration": args.duration,
        }
    )
    return 0


def _cmd_timeline_show(args: argparse.Namespace) -> int:
    project = _project(args.project)
    timeline = project.load_timeline(int(args.version) if args.version else None)
    _print(timeline)
    return 0


def _cmd_timeline_list(args: argparse.Namespace) -> int:
    project = _project(args.project)
    _print(project.list_timelines())
    return 0


def _cmd_render(args: argparse.Namespace) -> int:
    ensure_tools()
    project = _project(args.project)
    result = project.render(
        preset=args.preset,
        output=args.output,
        require_gate=args.require_gate,
    )
    _print(result)
    return 0


def _load_checklist(path: str | None) -> list[dict[str, Any]] | None:
    if not path:
        return None
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(data, dict):
        data = data.get("checklist") or data.get("items") or []
    if not isinstance(data, list):
        raise AVPError("Checklist deve ser um JSON array (ou objeto com 'checklist')")
    return data


def _cmd_qa(args: argparse.Namespace) -> int:
    project = _project(args.project)
    report = project.qa(
        video=args.video,
        checklist=_load_checklist(args.checklist),
        require_audio=not args.no_audio_required,
    )
    _print(
        {
            "status": report["status"],
            "summary": report["summary"],
            "failed_checks": report["failed_checks"],
            "warnings": report["warnings"],
            "report": report.get("report_file"),
        }
    )
    return qa_exit_code(report["status"])


def _cmd_approve(args: argparse.Namespace) -> int:
    project = _project(args.project)
    artifact = _resolve_artifact(args.artifact)
    if args.gate == "publication" and not artifact:
        raise AVPError("Gate de publicação exige --artifact (SHA-256 ou caminho do vídeo aprovado)")
    approval = project.approvals.request(
        project.project_id,
        args.gate,
        requested_by=args.reviewer,
        artifact_sha256=artifact,
        platform=args.platform,
        account=args.account,
        note=args.note or None,
    )
    decided = project.approvals.approve(approval["id"], args.reviewer, note=args.note)
    project.refresh()
    _print(
        {
            "approval_id": decided["id"],
            "gate": decided["gate"],
            "status": decided["status"],
            "reviewer": decided["reviewer"],
            "artifact_sha256": decided.get("artifact_sha256"),
            "publication_approved": bool((project.manifest.get("workflow") or {}).get("publication_approved")),
        }
    )
    return 0


def _cmd_reject(args: argparse.Namespace) -> int:
    project = _project(args.project)
    artifact = _resolve_artifact(args.artifact)
    approval = project.approvals.request(
        project.project_id,
        args.gate,
        requested_by=args.reviewer,
        artifact_sha256=artifact,
        platform=args.platform,
        account=args.account,
        note=args.note or None,
    )
    decided = project.approvals.reject(approval["id"], args.reviewer, note=args.note)
    _print({"approval_id": decided["id"], "gate": decided["gate"], "status": decided["status"], "reviewer": decided["reviewer"]})
    return 0


def _cmd_publish(args: argparse.Namespace) -> int:
    from .publishing import PLATFORM_ENV, PublishingAdapter

    project = _project(args.project)
    artifact = _resolve_artifact(args.artifact)
    if artifact is None:
        renders = project.manifest.get("renders") or []
        if not renders:
            raise AVPError("Nenhum render encontrado; informe --artifact")
        latest = max(renders, key=lambda item: str(item.get("created_at") or ""))
        artifact = latest["sha256"]

    qa_matches = [
        item for item in (project.manifest.get("qa") or [])
        if item.get("sha256") == artifact
    ]
    if not qa_matches:
        raise AVPError(
            "Publicação bloqueada: nenhum QA registrado para este artefato. Rode `avp qa` primeiro."
        )
    last_qa = qa_matches[-1]
    if last_qa.get("status") != "success":
        raise AVPError(
            f"Publicação bloqueada: último QA deste artefato está '{last_qa.get('status')}' (exige success)."
        )

    adapter = PublishingAdapter(db_path=str(project.db_path))
    artifact_path = None
    if args.artifact is None:
        renders = project.manifest.get("renders") or []
        if not renders:
            raise AVPError("Nenhum render encontrado; informe --artifact")
        latest = max(renders, key=lambda item: str(item.get("created_at") or ""))
        artifact = latest["sha256"]
        artifact_path = latest.get("output")
    result = adapter.publish(
        project_id=project.project_id,
        platform=args.platform,
        account=args.account,
        artifact_sha256=artifact,
        approval_id=args.approval_id,
        dry_run=not args.execute,
        metadata={"artifact": artifact_path},
    )
    _print(
        {
            **result,
            "platform_env_var": PLATFORM_ENV.get(args.platform),
            "note": "Publicação real exige adapter de upload configurado; o padrão é dry-run.",
        }
    )
    return 0


def _cmd_brief_video(args: argparse.Namespace) -> int:
    from .brief_video import render_brief_video
    from .qa import qa_exit_code

    result = render_brief_video(args.script, args.out, voice=args.voice, rate=args.rate)
    qa = result.get("qa_report") or {}
    _print(
        {
            "output": result["output"],
            "sha256": result["sha256"],
            "duration": result["duration"],
            "scenes": result["scenes"],
            "voice": result["voice"],
            "warnings": result.get("warnings") or [],
            "qa_status": result.get("qa_status"),
            "qa_summary": qa.get("summary"),
            "qa_warnings": [w.get("name") for w in qa.get("warnings", [])],
        }
    )
    return qa_exit_code(result.get("qa_status") or "failed")


def _cmd_analyze(args: argparse.Namespace) -> int:
    from .analysis import analyze_media

    result = analyze_media(
        args.input,
        workdir=args.workdir,
        transcript_model=args.transcript_model,
        language=args.language,
    )
    if args.no_frames:
        result["frames"] = []
    if args.out:
        Path(args.out).write_text(_json(result), encoding="utf-8")
    _print(result)
    return 0


def _cmd_audit(args: argparse.Namespace) -> int:
    from . import db

    project = _project(args.project)
    conn = db.connect(project.db_path)
    try:
        rows = conn.execute(
            "SELECT * FROM audit_logs WHERE project_id = ? ORDER BY id DESC LIMIT ?",
            (project.project_id, args.limit),
        ).fetchall()
    finally:
        conn.close()
    _print([dict(row) for row in rows])
    return 0


def _cmd_versions(args: argparse.Namespace) -> int:
    project = _project(args.project)
    _print(project.manifest.get("versions") or [])
    return 0


def build_parser() -> argparse.ArgumentParser:
    return _build_parser()


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    handlers = {
        "project": lambda a: _cmd_project_create(a) if a.project_command == "create" else _cmd_project_asset(a),
        "timeline": lambda a: {
            "init": _cmd_timeline_init,
            "add": _cmd_timeline_add,
            "show": _cmd_timeline_show,
            "list": _cmd_timeline_list,
        }[a.timeline_command](a),
        "render": _cmd_render,
        "qa": _cmd_qa,
        "approve": _cmd_approve,
        "reject": _cmd_reject,
        "publish": _cmd_publish,
        "brief-to-video": _cmd_brief_video,
        "analyze": _cmd_analyze,
        "audit": _cmd_audit,
        "versions": _cmd_versions,
    }
    handler = handlers.get(args.command)
    if handler is None:
        parser.error(f"Comando desconhecido: {args.command}")
        return 2
    try:
        return handler(args)
    except AVPError as exc:
        print(f"ERRO: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Interrompido pelo usuário.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())