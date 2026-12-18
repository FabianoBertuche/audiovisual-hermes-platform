"""Exceções do domínio. Cada uma mapeia para um motivo claro de bloqueio."""


class AVPError(Exception):
    """Base de todos os erros da plataforma."""


class ContractError(AVPError, ValueError):
    """Documento (tarefa, resultado, timeline ou projeto) viola contrato."""


class AdapterUnavailable(AVPError):
    """Adaptador exigido não está instalado ou não foi verificado."""


class ExternalDependencyMissing(AVPError):
    """Dependência opcional ausente (Whisper, Chromium, modelo, etc.)."""


class RenderError(AVPError):
    """Falha na execução do FFmpeg ou saída inválida."""


class ApprovalRequired(AVPError):
    """Operação exige gate de aprovação que não foi concedido."""


class ApprovalStateError(AVPError):
    """Transição de aprovação inválida (ex.: aprovar recusa, reabrir aprovado)."""


class PublishingBlocked(AVPError):
    """Publicação recusada por falta de aprovação, credenciais ou escopo."""


class AssetNotFound(AVPError):
    """Asset referenciado não existe no projeto ou no disco."""