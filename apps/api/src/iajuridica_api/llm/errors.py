class LLMConfigError(Exception):
    """Erro de configuração de um provider de LLM (ex.: variável de ambiente ausente)."""


class LLMJsonError(Exception):
    """Erro ao extrair um bloco JSON válido de uma resposta de LLM."""


class PromptRenderError(ValueError):
    """Erro ao renderizar um template de prompt: token desconhecido ou não resolvido."""
