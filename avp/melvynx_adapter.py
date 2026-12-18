"""Adaptador Melvynx — reservado, por contrato, para o motor de edição.

O pacote Melvynx (melvynx/video-agent-skills) usa Node.js + Chromium +
FFmpeg + Whisper.cpp e tinha um roteador que dependia do Claude. O plano é
adaptar como motor alternativo, mas NÃO há CLI pública verificada neste
ambiente para receber uma timeline pronta.

Por isso este adaptador implementa o contrato (`render`) e falha com
mensagem explícita quando não pode executar. O FFmpeg assume o render
agora; nada silenciosamente é apresentado como Melvynx.
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any, Mapping

from .errors import AdapterUnavailable


class MelvynxAdapter:
    def __init__(self, binary: str = "melvynx") -> None:
        self.binary = binary

    def available(self) -> bool:
        return shutil.which(self.binary) is not None

    def capabilities(self) -> dict[str, Any]:
        return {
            "adapter": "melvynx",
            "binary": self.binary,
            "installed": self.available(),
            "render": self.available(),
            "reason": (
                "motor Melvynx disponível, mas sem contrato de CLI verificado "
                "para timeline própria"
                if self.available()
                else "Melvynx não instalado; usar adaptador FFmpeg"
            ),
        }

    def describe(self) -> str:
        caps = self.capabilities()
        return (
            f"Melvynx: {'instalado' if caps['installed'] else 'não instalado'} "
            f"({self.binary}); render executável: {caps['render']}."
        )

    def render(
        self,
        timeline: Mapping[str, Any],
        output: str | Path,
        *,
        preset: str = "final",
        **_: Any,
    ) -> dict[str, Any]:
        if not self.available():
            raise AdapterUnavailable(
                "Adaptador Melvynx não disponível "
                f"('{self.binary}' não encontrado). Use FFmpegAdapter para renderizar."
            )
        raise AdapterUnavailable(
            "Contrato de CLI do Melvynx não documentado/verificado. "
            "Integre quando houver comando oficial que aceite a timeline; "
            "até lá, o FFmpeg é o executor."
        )