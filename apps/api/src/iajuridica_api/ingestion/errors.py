class IngestionError(Exception):
    """
    Erro do pipeline de ingestão (classificação de tipo de peça, segmentação,
    extração de teses e de jurisprudência).

    Cobre tanto falhas de configuração (ex.: prompt obrigatório ausente na
    área) quanto falhas de contrato na resposta do LLM (JSON malformado ou
    id de tipo de peça desconhecido).
    """
