"""Contratos de Tarefa, Resultado, Timeline e Projeto.

A validação tem duas camadas:
1. JSON Schema (schemas/*.json) — forma obrigatória e enumerações.
2. Regras semânticas — ordem temporal, sobreposições, volumes, prazos e
   referências de asset. Schemas não expressam bem "clip não pode começar
   dentro de outro clip na mesma trilha".

Toda exceção lista o caminho do documento que falhou, para o Diretor
Executivo saber exatamente o que corrigir.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Callable, Iterable, Mapping, Any

import jsonschema

from .errors import ContractError

_SCHEMA_DIR = Path(__file__).resolve().parent.parent / "schemas"

_TASK_REQUIRED = ("task_id", "project_id", "assigned_to", "task_type", "status")


def _schema(name: str, schemas_dir: str | Path | None = None) -> dict[str, Any]:
    path = Path(schemas_dir or _SCHEMA_DIR) / name
    if not path.is_file():
        raise ContractError(f"Schema não encontrado: {path}")
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


def validate_document(
    document: Mapping[str, Any],
    schema_name: str,
    label: str,
    schemas_dir: str | Path | None = None,
) -> None:
    """Valida um documento contra um schema JSON Schema draft-07."""
    schema = _schema(schema_name, schemas_dir)
    validator = jsonschema.Draft7Validator(schema)
    errors = sorted(
        validator.iter_errors(document),
        key=lambda e: [str(p) for p in e.absolute_path],
    )
    if errors:
        details = "; ".join(
            f"{'/'.join(str(p) for p in e.absolute_path) or '<root>'}: {e.message}"
            for e in errors[:10]
        )
        raise ContractError(f"{label} inválido -> {details}")


def validate_task(task: Mapping[str, Any], schemas_dir=None) -> None:
    validate_document(task, "task_schema.json", "Task", schemas_dir)


def validate_result(result: Mapping[str, Any], schemas_dir=None) -> None:
    validate_document(result, "result_schema.json", "Result", schemas_dir)


def validate_timeline(timeline: Mapping[str, Any], schemas_dir=None) -> None:
    validate_document(timeline, "timeline_schema.json", "Timeline", schemas_dir)


def validate_project(project: Mapping[str, Any], schemas_dir=None) -> None:
    validate_document(project, "project_schema.json", "Projeto", schemas_dir)


def make_task(
    task_id: str,
    project_id: str,
    assigned_to: str,
    task_type: str,
    *,
    client_id: str = "",
    requested_by: str = "executive_director",
    input: Mapping[str, Any] | None = None,
    constraints: Mapping[str, Any] | None = None,
    required_outputs: Iterable[str] | None = None,
    approval_required: bool = False,
    status: str = "pending",
) -> dict[str, Any]:
    """Cria um Task já validado (ver task_schema.json)."""
    task = {
        "task_id": task_id,
        "project_id": project_id,
        "client_id": client_id,
        "requested_by": requested_by,
        "assigned_to": assigned_to,
        "task_type": task_type,
        "input": dict(input or {}),
        "constraints": dict(constraints or {}),
        "required_outputs": list(required_outputs or []),
        "approval_required": bool(approval_required),
        "status": status,
    }
    validate_task(task)
    return task


def make_result(
    task_id: str,
    agent: str,
    status: str,
    *,
    outputs: Mapping[str, Any] | None = None,
    decisions: Iterable[str] | None = None,
    warnings: Iterable[str] | None = None,
    assumptions: Iterable[str] | None = None,
    requires_human_approval: bool = False,
) -> dict[str, Any]:
    """Cria um Result já validado (ver result_schema.json).

    `assumptions` é o que separa fato de hipótese: o agente propõe, não
    transforma suposição em fato.
    """
    result = {
        "task_id": task_id,
        "status": status,
        "agent": agent,
        "outputs": dict(outputs or {}),
        "decisions": list(decisions or []),
        "warnings": list(warnings or []),
        "assumptions": list(assumptions or []),
        "requires_human_approval": bool(requires_human_approval),
    }
    validate_result(result)
    return result


def _clip_list(track: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    return list(track.get("clips") or [])


def _iter_clips(timeline: Mapping[str, Any]) -> Iterable[tuple[str, Mapping[str, Any]]]:
    for track in timeline.get("tracks") or []:
        for clip in _clip_list(track):
            yield str(track.get("id")), clip


def find_missing_assets(
    timeline: Mapping[str, Any],
    resolver: Callable[[str], str | None],
) -> list[str]:
    """Retorna os assets do timeline cujo caminho não resolve (ou não existe)."""
    missing: list[str] = []
    seen: set[str] = set()
    for _track_id, clip in _iter_clips(timeline):
        asset = str(clip.get("asset") or "")
        if not asset or asset in seen:
            continue
        seen.add(asset)
        path = resolver(asset)
        if not path or not Path(path).is_file():
            missing.append(asset)
    return missing


def validate_timeline_semantics(
    timeline: Mapping[str, Any],
    *,
    resolver: Callable[[str], str | None] | None = None,
    check_assets: bool = True,
) -> dict[str, Any]:
    """Valida regras além do schema e devolve um resumo executável.

    Levanta ContractError com o primeiro problema encontrado (falha rápido,
    mensagem acionável). Quando check_assets=True e resolver é informado,
    assets ausentes também falham — render sem asset seria só desperdício.
    """
    validate_timeline(timeline)
    profile = timeline["profile"]
    if int(profile["width"]) <= 0 or int(profile["height"]) <= 0:
        raise ContractError("Timeline: width/height do profile devem ser > 0")
    if float(profile["fps"]) <= 0:
        raise ContractError("Timeline: fps do profile deve ser > 0")
    sample_rate = profile.get("audio_sample_rate")
    if sample_rate is not None and int(sample_rate) <= 0:
        raise ContractError("Timeline: audio_sample_rate deve ser > 0 quando informado")

    track_ids: set[str] = set()
    total = 0.0
    clip_count = 0
    for track in timeline["tracks"]:
        if track["id"] in track_ids:
            raise ContractError(f"Timeline: id de trilha duplicado '{track['id']}'")
        track_ids.add(track["id"])
        last_end: float | None = None
        for clip in _clip_list(track):
            start = float(clip.get("start", 0))
            duration = float(clip["duration"])
            source_in = float(clip.get("source_in", 0))
            volume = float(clip.get("volume", 1.0))
            if start < 0 or source_in < 0:
                raise ContractError(
                    f"Timeline: clip '{clip.get('scene_id')}' tem start/source_in negativo"
                )
            if duration <= 0:
                raise ContractError(
                    f"Timeline: clip '{clip.get('scene_id')}' exige duration > 0"
                )
            if not (0 < volume <= 1):
                raise ContractError(
                    f"Timeline: clip '{clip.get('scene_id')}' exige 0 < volume <= 1"
                )
            if last_end is not None and start < last_end - 1e-9:
                raise ContractError(
                    f"Timeline: sobreposição na trilha '{track['id']}' — "
                    f"'{clip.get('scene_id')}' começa em {start}s, mas a anterior "
                    f"termina em {last_end:.3f}s"
                )
            last_end = max(last_end or 0.0, start + duration)
            total = max(total, start + duration)
            clip_count += 1

    if check_assets and resolver is not None:
        missing = find_missing_assets(timeline, resolver)
        if missing:
            raise ContractError(
                "Timeline: assets não encontrados no disco -> " + ", ".join(missing[:10])
            )

    return {
        "total_duration": round(total, 3),
        "tracks": len(timeline["tracks"]),
        "clips": clip_count,
    }