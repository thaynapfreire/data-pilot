"""Camada 2: as métricas. O Python calcula; a IA só explica.

Toda função recebe a tabela limpa e filtros opcionais (categoria e período).
Receita, pedidos, ticket e clientes contam só pedidos concluídos.
"""

from __future__ import annotations

import pandas as pd

from datapilot.limpeza import STATUS_CANCELADO, STATUS_CONCLUIDO


def filtrar(
    df: pd.DataFrame,
    categoria: str | None = None,
    data_inicio: str | pd.Timestamp | None = None,
    data_fim: str | pd.Timestamp | None = None,
) -> pd.DataFrame:
    """Aplica os filtros. Datas incluem o dia inteiro de data_fim."""
    if categoria and categoria.lower() not in ("todas", "todos"):
        df = df[df["categoria"].str.lower() == categoria.lower()]
    if data_inicio:
        df = df[df["data_pedido"] >= pd.Timestamp(data_inicio)]
    if data_fim:
        df = df[df["data_pedido"] < pd.Timestamp(data_fim) + pd.Timedelta(days=1)]
    return df


def concluidos(df: pd.DataFrame) -> pd.DataFrame:
    return df[df["status"] == STATUS_CONCLUIDO]


def receita_total(df: pd.DataFrame) -> float:
    return round(float(concluidos(df)["receita"].sum()), 2)


def total_pedidos(df: pd.DataFrame) -> int:
    return int(concluidos(df)["id_pedido"].nunique())


def ticket_medio(df: pd.DataFrame) -> float:
    pedidos = total_pedidos(df)
    return round(receita_total(df) / pedidos, 2) if pedidos else 0.0


def clientes_unicos(df: pd.DataFrame) -> int:
    return int(concluidos(df)["id_cliente"].nunique())


def taxa_cancelamento(df: pd.DataFrame) -> float:
    """Pedidos cancelados sobre todos os pedidos (de qualquer status), em %."""
    todos = df["id_pedido"].nunique()
    cancelados = df.loc[df["status"] == STATUS_CANCELADO, "id_pedido"].nunique()
    return round(100 * cancelados / todos, 2) if todos else 0.0


def receita_media_por_cliente(df: pd.DataFrame) -> float:
    """Melhoria: quanto cada cliente gastou, em média, no período."""
    clientes = clientes_unicos(df)
    return round(receita_total(df) / clientes, 2) if clientes else 0.0


def receita_por_mes(df: pd.DataFrame) -> pd.DataFrame:
    base = concluidos(df)
    mensal = (
        base.groupby(base["data_pedido"].dt.to_period("M"))["receita"]
        .sum()
        .round(2)
        .reset_index()
        .rename(columns={"data_pedido": "mes"})
    )
    mensal["mes"] = mensal["mes"].astype(str)
    return mensal


def top_cidades(df: pd.DataFrame, n: int = 5) -> pd.DataFrame:
    """Melhoria: as n cidades com maior receita."""
    return (
        concluidos(df)
        .groupby("cidade")["receita"]
        .sum()
        .round(2)
        .sort_values(ascending=False)
        .head(n)
        .reset_index()
    )


def resumo(df: pd.DataFrame) -> dict:
    """Os números dos cards do painel, juntos."""
    return {
        "receita_total": receita_total(df),
        "pedidos": total_pedidos(df),
        "ticket_medio": ticket_medio(df),
        "clientes_unicos": clientes_unicos(df),
        "taxa_cancelamento_pct": taxa_cancelamento(df),
        "receita_media_por_cliente": receita_media_por_cliente(df),
    }


def formatar_brl(valor: float) -> str:
    """12345.6 -> 'R$ 12.345,60'."""
    texto = f"{valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {texto}"


def formatar_numero(valor: int) -> str:
    return f"{valor:,}".replace(",", ".")
