# 08 — Pipeline de Análise de Mídia

Antes de editar, o sistema compreende o material recebido sem exigir que alguém assista tudo.

## Pipeline
| Operação | Tecnologia candidata | Resultado |
|---|---|---|
| Inspeção técnica | FFprobe | Duração, FPS, resolução, codecs |
| Extração de áudio | FFmpeg | Faixa para análise |
| Transcrição | Whisper.cpp | Texto + marcações temporais |
| Extração de quadros | FFmpeg | Amostras visuais |
| Reconhecimento de cenas | OpenCV | Mudanças de plano |
| Análise visual | Modelo multimodal | Descrição do conteúdo |
| Detecção de silêncio | FFmpeg/Python | Trechos sem fala |
| Organização | Python | Índice pesquisável |

> Tecnologias **candidatas**, não componentes instalados/testados neste projeto.

## Índice semântico de vídeos
Busca por significado (descrições de quadros + transcrições + metadados), não por nome de arquivo. Cada vídeo é dividido em segmentos pesquisáveis:
```json
{
  "asset_id": "VIDEO_001",
  "segments": [
    {"segment_id": "SEG_001", "start": 0, "end": 8.5,
     "description": "Funcionário operando máquina industrial",
     "visual_tags": ["fabrica", "producao", "maquinas"],
     "quality": {"sharpness": 0.91, "stability": 0.86}}
  ]
}
```
> Métricas numéricas são ilustrativas; exigem método de cálculo e calibração definidos.

## Biblioteca de assets
Cada asset tem metadados: `asset_id`, `project_id`, `type`, `category`, `file`, `source` (provider/model/generation_id), `rights` (commercial_use, license, restrictions), `technical` (width, height, fps, duration), `references`, `status`.

Organização física: `ORIGINAL/ GENERATED/ STOCK/ VOICE/ MUSIC/ SOUND_EFFECTS/ REFERENCES/ APPROVED/ METADATA/`.
