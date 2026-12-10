"""Camada 1: ler o arquivo enviado, padronizar as colunas e limpar o dado."""

from __future__ import annotations

import io
import unicodedata
from pathlib import Path

import pandas as pd

# Campos que o Data Pilot usa. A chave é o nome padrão; a lista são nomes
# comuns que o arquivo enviado pode usar para a mesma informação.
CAMPOS = {
    "id_pedido": ["id_pedido", "pedido", "order_id", "order", "id_venda", "venda", "numero_pedido", "n_pedido"],
    "data_pedido": ["data_pedido", "data", "date", "order_date", "data_venda", "data_da_venda"],
    "id_cliente": ["id_cliente", "cliente", "customer_id", "customer", "cliente_id", "cod_cliente"],
    "status": ["status", "situacao", "order_status", "status_pedido"],
    "preco_unitario": ["preco_unitario", "preco", "price", "unit_price", "valor_unitario", "valor"],
    "quantidade": ["quantidade", "qtd", "qtde", "quantity", "qty"],
    "categoria": ["categoria", "category", "categoria_produto", "departamento"],
    "cidade": ["cidade", "city", "municipio"],
}
OBRIGATORIOS = ["id_pedido", "data_pedido", "id_cliente", "status", "preco_unitario"]
OPCIONAIS = {"quantidade": 1, "categoria": "Sem categoria", "cidade": "Não informada"}

ROTULOS = {
    "id_pedido": "ID do pedido",
    "data_pedido": "Data do pedido",
    "id_cliente": "ID do cliente",
    "status": "Status",
    "preco_unitario": "Preço unitário",
    "quantidade": "Quantidade",
    "categoria": "Categoria",
    "cidade": "Cidade",
}

STATUS_CONCLUIDO = "concluido"
STATUS_CANCELADO = "cancelado"
STATUS_PENDENTE = "pendente"


def _sem_acento(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))


def normalizar_nome(coluna: str) -> str:
    """'Data do Pedido' -> 'data_do_pedido'."""
    texto = _sem_acento(str(coluna)).strip().lower()
    for ch in " -./":
        texto = texto.replace(ch, "_")
    return "_".join(p for p in texto.split("_") if p)


def ler_arquivo(conteudo: bytes, nome_arquivo: str) -> pd.DataFrame:
    """Lê CSV (separador e codificação detectados) ou Excel."""
    if nome_arquivo.lower().endswith((".xlsx", ".xls")):
        return pd.read_excel(io.BytesIO(conteudo))
    for codificacao in ("utf-8-sig", "latin-1"):
        try:
            texto = conteudo.decode(codificacao)
            break
        except UnicodeDecodeError:
            continue
    # sep=None faz o pandas descobrir se o separador é vírgula, ponto e vírgula ou tab.
    return pd.read_csv(io.StringIO(texto), sep=None, engine="python", dtype=str)


def sugerir_mapeamento(colunas: list[str]) -> dict[str, str | None]:
    """Para cada campo padrão, sugere a coluna do arquivo com nome equivalente."""
    por_nome = {normalizar_nome(c): c for c in colunas}
    sugestao: dict[str, str | None] = {}
    for campo, sinonimos in CAMPOS.items():
        sugestao[campo] = next((por_nome[s] for s in sinonimos if s in por_nome), None)
    return sugestao


def aplicar_mapeamento(df: pd.DataFrame, mapeamento: dict[str, str | None]) -> pd.DataFrame:
    """Monta uma tabela só com os campos padrão, preenchendo os opcionais ausentes."""
    faltando = [ROTULOS[c] for c in OBRIGATORIOS if not mapeamento.get(c)]
    if faltando:
        raise ValueError("Faltam colunas obrigatórias: " + ", ".join(faltando))
    saida = pd.DataFrame(index=df.index)
    for campo in CAMPOS:
        coluna = mapeamento.get(campo)
        saida[campo] = df[coluna] if coluna else OPCIONAIS[campo]
    return saida


def normalizar_status(valor) -> str:
    """Agrupa as várias escritas de status em concluido / cancelado / pendente."""
    texto = _sem_acento(str(valor)).strip().lower()
    if any(p in texto for p in ("cancel", "devolv", "estorn", "refund", "reembols")):
        return STATUS_CANCELADO
    if any(p in texto for p in ("conclu", "entreg", "complet", "finaliz", "pago", "deliver", "done")):
        return STATUS_CONCLUIDO
    return STATUS_PENDENTE


def para_numero(serie: pd.Series) -> pd.Series:
    """Converte '1.234,56', 'R$ 99,90' ou '99.90' em número."""
    if pd.api.types.is_numeric_dtype(serie):
        return serie.astype(float)
    texto = serie.astype(str).str.replace("R$", "", regex=False).str.replace(" ", "", regex=False).str.strip()
    tem_virgula = texto.str.contains(",", regex=False)
    # Formato brasileiro: ponto separa milhar e vírgula separa decimal.
    texto = texto.where(~tem_virgula, texto.str.replace(".", "", regex=False).str.replace(",", ".", regex=False))
    return pd.to_numeric(texto, errors="coerce")


def converter_datas(serie: pd.Series) -> pd.Series:
    """Aceita 2025-03-14 (ISO) e 14/03/2025 (brasileiro) na mesma coluna.

    Cada formato é lido à parte: com dayfirst=True o pandas trocaria dia e mês
    também nas datas ISO (2025-01-10 viraria 1º de outubro).
    """
    if pd.api.types.is_datetime64_any_dtype(serie):
        return serie
    texto = serie.astype(str).str.strip()
    iso = texto.str.match(r"^\d{4}-\d{1,2}-\d{1,2}")
    datas = pd.Series(pd.NaT, index=serie.index, dtype="datetime64[ns]")
    datas[iso] = pd.to_datetime(texto[iso].str[:10], format="%Y-%m-%d", errors="coerce")
    datas[~iso] = pd.to_datetime(texto[~iso], format="mixed", dayfirst=True, errors="coerce")
    return datas


def limpar(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Converte datas, padroniza status, remove duplicados e cria a receita."""
    relatorio = {"linhas_recebidas": len(df)}
    df = df.copy()

    for coluna in ("id_pedido", "id_cliente", "categoria", "cidade"):
        df[coluna] = df[coluna].astype(str).str.strip()

    df["data_pedido"] = converter_datas(df["data_pedido"])
    df["status"] = df["status"].map(normalizar_status)
    df["quantidade"] = para_numero(df["quantidade"])
    df["preco_unitario"] = para_numero(df["preco_unitario"])

    antes = len(df)
    df = df.dropna(subset=["data_pedido", "quantidade", "preco_unitario"])
    relatorio["linhas_invalidas_removidas"] = antes - len(df)

    # Remove duplicados depois de padronizar, para que "14/03/2025" e "2025-03-14"
    # (ou "Concluído" e " concluido ") contem como a mesma linha.
    antes = len(df)
    df = df.drop_duplicates()
    relatorio["duplicadas_removidas"] = antes - len(df)

    df["receita"] = (df["quantidade"] * df["preco_unitario"]).round(2)
    df = df.sort_values("data_pedido").reset_index(drop=True)

    relatorio["linhas_finais"] = len(df)
    relatorio["status"] = df["status"].value_counts().to_dict()
    return df, relatorio


def salvar_limpo(df: pd.DataFrame, caminho: Path) -> None:
    """Salva no padrão brasileiro: ';' como separador e vírgula como decimal."""
    caminho.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(caminho, sep=";", decimal=",", index=False, date_format="%Y-%m-%d", encoding="utf-8")


def ler_limpo(caminho: Path) -> pd.DataFrame:
    """Lê o arquivo limpo do mesmo jeito que foi salvo."""
    return pd.read_csv(
        caminho,
        sep=";",
        decimal=",",
        parse_dates=["data_pedido"],
        dtype={"id_pedido": str, "id_cliente": str, "categoria": str, "cidade": str, "status": str},
        encoding="utf-8",
    )
