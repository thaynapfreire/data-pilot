"""Limpeza dos dados e cálculo das métricas. Aqui só tem pandas."""

import unicodedata
from pathlib import Path

import pandas as pd

ARQUIVO_LIMPO = Path(__file__).parent / "vendas_limpas.csv"

# Nome padrão de cada coluna -> nomes que ela pode ter na planilha.
NOMES = {
    "id_pedido": ["id_pedido", "pedido", "id_compra", "id_venda", "order_id"],
    "data": ["data_pedido", "data", "data_compra", "data_venda", "order_date", "date"],
    "preco": ["preco_unitario", "preco", "valor_compra", "valor", "unit_price", "price"],
    "quantidade": ["quantidade", "qtd", "quantity"],
    "cliente": ["id_cliente", "cliente", "customer_id"],
    "status": ["status", "situacao", "order_status"],
    "categoria": ["categoria", "categoria_produto", "category"],
    "local": ["cidade", "city", "estado", "pais", "country"],
    "produto": ["produto", "product"],
}


# ------------------------------------------------------------------ limpeza
def sem_acento(texto):
    """' Concluído ' -> 'concluido'"""
    texto = unicodedata.normalize("NFKD", str(texto))
    return "".join(letra for letra in texto if not unicodedata.combining(letra)).strip().lower()


def converter_data(coluna):
    """Aceita 2025-03-14 e 14/03/2025 na mesma coluna."""
    texto = coluna.astype(str).str.strip().str[:10]
    formato_iso = pd.to_datetime(texto, format="%Y-%m-%d", errors="coerce")
    formato_br = pd.to_datetime(texto, format="%d/%m/%Y", errors="coerce")
    return formato_iso.fillna(formato_br)


def converter_numero(coluna):
    """Aceita 99.90, 99,90 e R$ 1.234,56."""
    if pd.api.types.is_numeric_dtype(coluna):
        return coluna

    def converter(valor):
        texto = str(valor).replace("R$", "").strip()
        if "," in texto:
            texto = texto.replace(".", "").replace(",", ".")
        return texto

    return pd.to_numeric(coluna.map(converter), errors="coerce")


def padronizar_status(valor):
    texto = sem_acento(valor)
    if "cancel" in texto:
        return "cancelado"
    if "conclu" in texto or "entreg" in texto:
        return "concluido"
    return "pendente"


def limpar(planilha):
    """Recebe a planilha crua e devolve a tabela pronta para as métricas."""
    planilha = planilha.rename(columns=lambda nome: sem_acento(nome).replace(" ", "_"))

    # 1. Fica só com as colunas conhecidas, já com o nome padrão.
    vendas = pd.DataFrame(index=planilha.index)
    for nome_padrao, opcoes in NOMES.items():
        for opcao in opcoes:
            if opcao in planilha.columns:
                vendas[nome_padrao] = planilha[opcao]
                break

    if "data" not in vendas or "preco" not in vendas:
        raise ValueError("A planilha precisa ter pelo menos uma coluna de data e uma de preço (ou valor).")

    # 2. Converte os tipos e preenche o que não veio.
    vendas["data"] = converter_data(vendas["data"])
    vendas["preco"] = converter_numero(vendas["preco"])
    vendas["quantidade"] = converter_numero(vendas["quantidade"]) if "quantidade" in vendas else 1
    if "id_pedido" not in vendas:
        vendas["id_pedido"] = range(1, len(vendas) + 1)
    if "status" in vendas:
        vendas["status"] = vendas["status"].map(padronizar_status)
    for coluna in ["categoria", "local"]:
        if coluna not in vendas:
            vendas[coluna] = "Não informado"
        vendas[coluna] = vendas[coluna].fillna("Não informado").astype(str).str.strip()

    # 3. Remove linhas inválidas e duplicadas, e cria a receita.
    vendas = vendas.dropna(subset=["data", "preco", "quantidade"]).drop_duplicates()
    if vendas.empty:
        raise ValueError("Não sobrou nenhuma linha com data e preço válidos.")
    vendas["receita"] = vendas["quantidade"] * vendas["preco"]
    return vendas.sort_values("data").reset_index(drop=True)


def salvar_e_reler(vendas):
    """Salva no padrão brasileiro (; e vírgula) e lê de volta do mesmo jeito."""
    vendas.to_csv(ARQUIVO_LIMPO, sep=";", decimal=",", index=False)
    return pd.read_csv(ARQUIVO_LIMPO, sep=";", decimal=",", parse_dates=["data"])


# ----------------------------------------------------------------- métricas
# Uma função por pergunta de negócio, sempre sobre pedidos concluídos.
# Se a planilha não tem a coluna necessária, a métrica devolve None.
def filtrar(vendas, categoria=None, data_inicio=None, data_fim=None):
    if categoria:
        vendas = vendas[vendas["categoria"] == categoria]
    if data_inicio:
        vendas = vendas[vendas["data"] >= pd.Timestamp(data_inicio)]
    if data_fim:
        vendas = vendas[vendas["data"] < pd.Timestamp(data_fim) + pd.Timedelta(days=1)]
    return vendas


def concluidos(vendas):
    if "status" not in vendas:
        return vendas
    return vendas[vendas["status"] == "concluido"]


def receita_total(vendas):
    return concluidos(vendas)["receita"].sum()


def total_pedidos(vendas):
    return concluidos(vendas)["id_pedido"].nunique()


def ticket_medio(vendas):
    pedidos = total_pedidos(vendas)
    return receita_total(vendas) / pedidos if pedidos else 0


def clientes_unicos(vendas):
    if "cliente" not in vendas:
        return None
    return concluidos(vendas)["cliente"].nunique()


def taxa_cancelamento(vendas):
    """Pedidos cancelados / todos os pedidos, em %."""
    if "status" not in vendas:
        return None
    todos = vendas["id_pedido"].nunique()
    cancelados = vendas[vendas["status"] == "cancelado"]["id_pedido"].nunique()
    return 100 * cancelados / todos if todos else 0


def receita_por_cliente(vendas):
    """Melhoria: quanto cada cliente gasta, em média."""
    clientes = clientes_unicos(vendas)
    if clientes is None:
        return None
    return receita_total(vendas) / clientes if clientes else 0


def receita_por_mes(vendas):
    base = concluidos(vendas)
    return base.groupby(base["data"].dt.strftime("%Y-%m"))["receita"].sum()


def top_locais(vendas):
    """Melhoria: os 5 locais (cidade ou país) com maior receita."""
    return concluidos(vendas).groupby("local")["receita"].sum().nlargest(5)


# --------------------------------------------------------------- formatação
def trocar_separadores(texto):
    """1,234.50 -> 1.234,50"""
    return texto.replace(",", "X").replace(".", ",").replace("X", ".")


def em_reais(valor):
    return "não disponível" if valor is None else "R$ " + trocar_separadores(f"{valor:,.2f}")


def em_numero(valor):
    return "não disponível" if valor is None else trocar_separadores(f"{valor:,.0f}")


def em_porcentagem(valor):
    return "não disponível" if valor is None else trocar_separadores(f"{valor:.2f}") + "%"


def em_tabela(serie):
    return {indice: em_reais(valor) for indice, valor in serie.items()}
