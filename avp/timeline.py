"""Timeline própria — contrato central, independente do motor (FFmpeg/Melvynx).

Conceitos do documento 03:
- Asset: arquivo (original, gerado, stock, voz, música).
- Clip: uso de um asset em uma trilha, com janela temporal.
- Cena: unidade narrativa (identificador, não arquivo).

A timeline é a fonte de verdade da edição. O motor apenas executa o que
está aqui. Alterar a timeline aprovada exige nova versão — nunca edição
silenciosa.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping

from .contracts import validate_timeline_semantics
from .errors import ContractError

VALID_TRACK_TYPES = ("video", "audio", "subtitle")


@dataclass
class Clip:
    scene_id: str
    asset: str
    start: float
    duration: float
    source_in: float = 0.0
    volume: float = 1.0
    effects: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "scene_id": self.scene_id,
            "asset": self.asset,
            "start": round(float(self.start), 3),
            "duration": round(float(self.duration), 3),
            "source_in": round(float(self.source_in), 3),
            "volume": round(float(self.volume), 3),
            "effects": list(self.effects),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Clip":
        return cls(
            scene_id=str(data["scene_id"]),
            asset=str(data["asset"]),
            start=float(data.get("start", 0)),
            duration=float(data["duration"]),
            source_in=float(data.get("source_in", 0)),
            volume=float(data.get("volume", 1.0)),
            effects=list(data.get("effects") or []),
        )


@dataclass
class Track:
    id: str
    type: str
    clips: list[Clip] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "type": self.type, "clips": [c.to_dict() for c in self.clips]}


@dataclass
class Timeline:
    project_id: str
    profile: dict[str, Any]
    tracks: list[Track]
    id: str = ""
    version: int = 1

    def to_dict(self) -> dict[str, Any]:
        return {
            "project_id": self.project_id,
            "profile": dict(self.profile),
            "tracks": [t.to_dict() for t in self.tracks],
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any], *, validate: bool = True) -> "Timeline":
        if validate:
            validate_timeline_semantics(data)
        tracks = [
            Track(
                id=str(t["id"]),
                type=str(t["type"]),
                clips=[Clip.from_dict(c) for c in (t.get("clips") or [])],
            )
            for t in data["tracks"]
        ]
        for track in tracks:
            if track.type not in VALID_TRACK_TYPES:
                raise ContractError(f"Trilha '{track.id}': tipo inválido '{track.type}'")
        return cls(
            project_id=str(data["project_id"]),
            profile=dict(data["profile"]),
            tracks=tracks,
            id=str(data.get("id") or ""),
            version=int(data.get("version") or 1),
        )

    def duration(self) -> float:
        return max(
            (c.start + c.duration for t in self.tracks for c in t.clips),
            default=0.0,
        )

    def clips(self) -> list[Clip]:
        return [c for t in self.tracks for c in t.clips]

    def assets(self) -> list[str]:
        return list(dict.fromkeys(c.asset for c in self.clips()))

    def add_clip(
        self,
        track_id: str,
        *,
        scene_id: str,
        asset: str,
        start: float,
        duration: float,
        source_in: float = 0.0,
        volume: float = 1.0,
        effects: Iterable[str] | None = None,
    ) -> Clip:
        track = next((t for t in self.tracks if t.id == track_id), None)
        if track is None:
            raise ContractError(f"Trilha não encontrada: '{track_id}'")
        clip = Clip(
            scene_id=scene_id,
            asset=asset,
            start=float(start),
            duration=float(duration),
            source_in=float(source_in),
            volume=float(volume),
            effects=list(effects or []),
        )
        if clip.duration <= 0:
            raise ContractError("duration deve ser > 0")
        if not (0 < clip.volume <= 1):
            raise ContractError("volume deve estar entre 0 e 1")
        last_end = max((c.start + c.duration for c in track.clips), default=None)
        if last_end is not None and clip.start < last_end - 1e-9:
            raise ContractError(
                f"Sobreposição na trilha '{track_id}': anterior termina em {last_end:.3f}s"
            )
        track.clips.append(clip)
        return clip


def build_timeline(
    project_id: str,
    profile: Mapping[str, Any],
    tracks: Iterable[Any],
) -> Timeline:
    """Auxiliar de teste/uso programático.

    `tracks` aceita dicionários no formato do schema (id/type/clips) ou
    objetos Track.
    """
    normalized: list[Track] = []
    for item in tracks:
        if isinstance(item, Track):
            normalized.append(item)
        else:
            normalized.append(
                Track(
                    id=str(item["id"]),
                    type=str(item["type"]),
                    clips=[Clip.from_dict(c) for c in (item.get("clips") or [])],
                )
            )
    data = {
        "project_id": project_id,
        "profile": dict(profile),
        "tracks": [t.to_dict() for t in normalized],
    }
    validate_timeline_semantics(data)
    return Timeline.from_dict(data)