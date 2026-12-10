"""Camada 4: as ferramentas que o modelo pode chamar.

Cada ferramenta tem nome, descrição e parâmetros no formato de "tools" da API
de chat (o mesmo que o OpenRouter aceita). O modelo escolhe pelo nome, e
`executar` roda a função de métricas correspondente.
"""

from __future__ import annotations

import json
from typing import Callable

import pandas as pd

from datapilot import metricas as m

# Parâmetros de filtro que quase toda ferramenta aceita.
FILTROS = {
    "categoria": {
        "type": "string",
        "description": "Categoria de produto para filtrar, exatamente como em listar_categorias. Omita para todas.",
    },
    "data_inicio": {
        "type": "string",
        "description": "Início do período, no formato AAAA-MM-DD. Omita para desde o primeiro pedido.",
    },
    "data_fim": {
        "type": "string",
        "description": "Fim do período (inclusivo), no formato AAAA-MM-DD. Omita para até o último pedido.",
    },
}


def _ferramenta(nome: str, descricao: str, extras: dict | None = None, filtros: bool = True) -> dict:
    propriedades = dict(FILTROS) if filtros else {}
    propriedades.update(extras or {})
    return {
        "type": "function",
        "function": {
            "name": nome,
            "description": descricao,
            "parameters": {"type": "object", "properties": propriedades, "required": []},
        },
    }


FERRAMENTAS = [
    _ferramenta(
        "resumo_vendas",
        "Visão geral das vendas: receita total, pedidos, ticket médio, clientes únicos, taxa de "
        "cancelamento e receita média por cliente. Use para perguntas amplas como 'como estão as vendas?'.",
    ),
    _ferramenta(
        "receita_total",
        "Receita total (faturamento) dos pedidos concluídos. Use para 'quanto vendemos/faturamos'.",
    ),
    _ferramenta(
        "total_pedidos",
        "Quantidade de pedidos concluídos. Use para 'quantos pedidos/vendas tivemos'.",
    ),
    _ferramenta(
        "ticket_medio",
        "Ticket médio: receita dividida pelo número de pedidos concluídos. Use para 'valor médio por pedido'.",
    ),
    _ferramenta(
        "clientes_unicos",
        "Número de clientes diferentes que tiveram ao menos um pedido concluído.",
    ),
    _ferramenta(
        "taxa_cancelamento",
        "Percentual de pedidos cancelados sobre todos os pedidos. Use para perguntas sobre cancelamentos.",
    ),
    _ferramenta(
        "receita_media_por_cliente",
        "Receita média por cliente: receita total dividida pelos clientes únicos. Use para "
        "'quanto cada cliente gasta em média'. Diferente do ticket médio, que é por pedido.",
    ),
    _ferramenta(
        "receita_por_mes",
        "Receita mês a mês dos pedidos concluídos. Use para evolução, sazonalidade, melhor ou pior mês.",
    ),
    _ferramenta(
        "top_cidades",
        "Ranking das cidades com maior receita. Use para 'onde mais vendemos' ou 'melhores cidades'.",
        extras={"n": {"type": "integer", "description": "Quantas cidades no ranking. Padrão 5."}},
    ),
    _ferramenta(
        "listar_categorias",
        "Lista as categorias de produto existentes na base. Use antes de filtrar por categoria se não souber o nome exato.",
        filtros=False,
    ),
]


def _filtrar(df: pd.DataFrame, args: dict) -> pd.DataFrame:
    categoria = args.get("categoria")
    if categoria:
        existentes = {c.lower() for c in df["categoria"].unique()}
        if categoria.lower() not in existentes:
            raise ValueError(
                f"Categoria '{categoria}' não existe. Categorias disponíveis: "
                + ", ".join(sorted(df["categoria"].unique()))
            )
    for chave in ("data_inicio", "data_fim"):
        if args.get(chave):
            try:
                pd.Timestamp(args[chave])
            except ValueError as erro:
                raise ValueError(f"Data inválida em {chave}: '{args[chave]}'. Use AAAA-MM-DD.") from erro
    return m.filtrar(df, categoria, args.get("data_inicio"), args.get("data_fim"))


def _com_filtros(args: dict, resultado: dict) -> dict:
    filtros = {k: args[k] for k in FILTROS if args.get(k)}
    resultado["filtros_aplicados"] = filtros or "nenhum (base inteira)"
    return resultado


def _resumo(df, args):
    r = m.resumo(_filtrar(df, args))
    return {
        "receita_total": m.formatar_brl(r["receita_total"]),
        "pedidos": m.formatar_numero(r["pedidos"]),
        "ticket_medio": m.formatar_brl(r["ticket_medio"]),
        "clientes_unicos": m.formatar_numero(r["clientes_unicos"]),
        "taxa_cancelamento": f"{r['taxa_cancelamento_pct']:.2f}%".replace(".", ","),
        "receita_media_por_cliente": m.formatar_brl(r["receita_media_por_cliente"]),
    }


def _receita_total(df, args):
    return {"receita_total": m.formatar_brl(m.receita_total(_filtrar(df, args)))}


def _total_pedidos(df, args):
    return {"pedidos_concluidos": m.formatar_numero(m.total_pedidos(_filtrar(df, args)))}


def _ticket_medio(df, args):
    return {"ticket_medio": m.formatar_brl(m.ticket_medio(_filtrar(df, args)))}


def _clientes_unicos(df, args):
    return {"clientes_unicos": m.formatar_numero(m.clientes_unicos(_filtrar(df, args)))}


def _taxa_cancelamento(df, args):
    taxa = m.taxa_cancelamento(_filtrar(df, args))
    return {"taxa_cancelamento": f"{taxa:.2f}%".replace(".", ",")}


def _receita_media_por_cliente(df, args):
    return {"receita_media_por_cliente": m.formatar_brl(m.receita_media_por_cliente(_filtrar(df, args)))}


def _receita_por_mes(df, args):
    mensal = m.receita_por_mes(_filtrar(df, args))
    return {"receita_por_mes": {linha.mes: m.formatar_brl(linha.receita) for linha in mensal.itertuples()}}


def _top_cidades(df, args):
    n = int(args.get("n") or 5)
    ranking = m.top_cidades(_filtrar(df, args), max(1, min(n, 20)))
    return {
        "top_cidades": [
            {"posicao": i, "cidade": linha.cidade, "receita": m.formatar_brl(linha.receita)}
            for i, linha in enumerate(ranking.itertuples(), start=1)
        ]
    }


def _listar_categorias(df, args):
    return {"categorias": sorted(df["categoria"].unique().tolist())}


EXECUTORES: dict[str, Callable[[pd.DataFrame, dict], dict]] = {
    "resumo_vendas": _resumo,
    "receita_total": _receita_total,
    "total_pedidos": _total_pedidos,
    "ticket_medio": _ticket_medio,
    "clientes_unicos": _clientes_unicos,
    "taxa_cancelamento": _taxa_cancelamento,
    "receita_media_por_cliente": _receita_media_por_cliente,
    "receita_por_mes": _receita_por_mes,
    "top_cidades": _top_cidades,
    "listar_categorias": _listar_categorias,
}


def executar(nome: str, argumentos: str | dict | None, df: pd.DataFrame) -> dict:
    """Roda a ferramenta pedida pelo modelo. Erros voltam como texto para o modelo corrigir."""
    if nome not in EXECUTORES:
        return {"erro": f"Ferramenta '{nome}' não existe."}
    try:
        args = json.loads(argumentos) if isinstance(argumentos, str) and argumentos.strip() else (argumentos or {})
    except json.JSONDecodeError:
        return {"erro": f"Argumentos em JSON inválido: {argumentos}"}
    try:
        resultado = EXECUTORES[nome](df, args)
    except ValueError as erro:
        return {"erro": str(erro)}
    if nome == "listar_categorias":
        return resultado
    return _com_filtros(args, resultado)
