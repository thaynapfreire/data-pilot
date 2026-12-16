"""Leitura dos autos de infração e cálculo das métricas. Aqui só tem pandas."""

import json
import re
import unicodedata

import pandas as pd


UFS = {
    "AC": "Acre", "AL": "Alagoas", "AP": "Amapá", "AM": "Amazonas", "BA": "Bahia", "CE": "Ceará",
    "DF": "Distrito Federal", "ES": "Espírito Santo", "GO": "Goiás", "MA": "Maranhão", "MT": "Mato Grosso",
    "MS": "Mato Grosso do Sul", "MG": "Minas Gerais", "PA": "Pará", "PB": "Paraíba", "PR": "Paraná",
    "PE": "Pernambuco", "PI": "Piauí", "RJ": "Rio de Janeiro", "RN": "Rio Grande do Norte",
    "RS": "Rio Grande do Sul", "RO": "Rondônia", "RR": "Roraima", "SC": "Santa Catarina", "SP": "São Paulo",
    "SE": "Sergipe", "TO": "Tocantins",
}
MESES = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]


# ------------------------------------------------------------------ leitura
def sem_acento(texto):
    """' Pará ' -> 'para'"""
    texto = unicodedata.normalize("NFKD", str(texto))
    return "".join(letra for letra in texto if not unicodedata.combining(letra)).strip().lower()


# Nomes antigos ou variantes que aparecem na base -> nome na lista do IBGE.
NOMES_ANTIGOS = {
    ("RR", "São Luiz"): "São Luiz do Anauá", ("MT", "Santo Antônio do Leverger"): "Santo Antônio de Leverger",
    ("TO", "Couto de Magalhães"): "Couto Magalhães", ("SE", "Amparo de São Francisco"): "Amparo do São Francisco",
    ("PE", "Belém de São Francisco"): "Belém do São Francisco", ("PB", "São Domingos de Pombal"): "São Domingos",
    ("BA", "Muquém de São Francisco"): "Muquém do São Francisco", ("SE", "Gracho Cardoso"): "Graccho Cardoso",
    ("RN", "Ares"): "Arez", ("BA", "Santa Teresinha"): "Santa Terezinha",
    ("PA", "Eldorado dos Carajás"): "Eldorado do Carajás", ("PE", "Lagoa do Itaenga"): "Lagoa de Itaenga",
}


def so_letras(nome):
    """'TRAIRAO' e 'Trairão' -> 'trairao'"""
    return re.sub(r"[^a-z]", "", sem_acento(nome))


def padronizar_municipios(autos, oficiais):
    """Troca cada grafia pelo nome oficial do IBGE. oficiais é uma lista de [uf, nome]."""
    nomes = {(uf, so_letras(nome)): nome for uf, nome in oficiais}
    nomes |= {(uf, so_letras(antigo)): nome for (uf, antigo), nome in NOMES_ANTIGOS.items()}
    trocas = {
        (uf, nome): nomes.get((uf, so_letras(nome)), nome)
        for uf, nome in autos[["uf", "municipio"]].drop_duplicates().itertuples(index=False)
    }
    return autos.assign(municipio=[trocas[par] for par in zip(autos["uf"], autos["municipio"])])


def ler(pasta):
    """Junta os arquivos de cada ano. O último dia sai, porque ainda estava pela metade quando a base foi baixada."""
    arquivos = sorted(pasta.glob("autos_*.csv"))
    autos = pd.concat([pd.read_csv(arquivo, sep=";", decimal=",", parse_dates=["data"]) for arquivo in arquivos])
    autos = autos[autos["data"] < autos["data"].max()].reset_index(drop=True)
    referencia = pasta / "municipios.json"
    return padronizar_municipios(autos, json.loads(referencia.read_text(encoding="utf-8"))) if referencia.exists() else autos


def anos(autos):
    """Os dois anos da comparação: (anterior, atual)."""
    atual = int(autos["data"].max().year)
    return atual - 1, atual


def mesmo_periodo(autos, ultimo_dia):
    """Corta todos os anos no mesmo dia e mês. Sem isso, um ano inteiro seria comparado com um incompleto."""
    dia = autos["data"].dt.month * 100 + autos["data"].dt.day
    return autos[dia <= ultimo_dia.month * 100 + ultimo_dia.day]


def filtrar(autos, tipo=None, uf=None, ano=None, mes_inicio=None, mes_fim=None):
    """tipo e uf aceitam um valor ou uma lista. Os meses vão de 1 a 12."""
    if tipo:
        autos = autos[autos["tipo"].isin([tipo] if isinstance(tipo, str) else tipo)]
    if uf:
        autos = autos[autos["uf"].isin([uf] if isinstance(uf, str) else uf)]
    if ano:
        autos = autos[autos["data"].dt.year == int(ano)]
    if mes_inicio or mes_fim:
        autos = autos[autos["data"].dt.month.between(int(mes_inicio or 1), int(mes_fim or 12))]
    return autos


# ----------------------------------------------------------------- métricas
# Uma função por pergunta. Tirando a taxa de cancelamento, todas contam só autos não cancelados.
def validos(autos):
    return autos[autos["cancelado"] == "não"]


def total_autos(autos):
    return len(validos(autos))


def valor_total(autos):
    return validos(autos)["valor"].sum()


def valor_medio(autos):
    valores = validos(autos)["valor"].dropna()
    return valores.mean() if len(valores) else None


def valor_mediano(autos):
    """O valor do meio: metade das multas fica abaixo dele."""
    valores = validos(autos)["valor"].dropna()
    return valores.median() if len(valores) else None


def valor_maximo(autos):
    valores = validos(autos)["valor"].dropna()
    return valores.max() if len(valores) else None


def taxa_cancelamento(autos):
    """Autos cancelados / todos os autos, em %."""
    return 100 * (autos["cancelado"] == "sim").mean() if len(autos) else None


def agrupar(autos, por, medida):
    """Aplica uma métrica em cada grupo. por: "uf", "tipo", "municipio" ou "mes"."""
    if por == "mes":
        chaves = autos["data"].dt.to_period("M")
    elif por == "municipio":  # há municípios com o mesmo nome em estados diferentes
        chaves = autos["municipio"] + " (" + autos["uf"] + ")"
    else:
        chaves = autos[por]
    grupos = pd.Series({chave: medida(grupo) for chave, grupo in autos.groupby(chaves)}, dtype=float).dropna()
    if por == "mes":
        grupos.index = [f"{MESES[mes.month - 1]}/{mes:%y}" for mes in grupos.index]
    return grupos


# --------------------------------------------------------------- formatação
def variacao(anterior, atual, em_pontos=False):
    """Quanto mudou de um ano para o outro. Porcentagens mudam em pontos percentuais (p.p.)."""
    if anterior is None or atual is None or (not anterior and not em_pontos):
        return "sem comparação"
    if em_pontos:
        return trocar_separadores(f"{atual - anterior:+.2f}") + " p.p."
    return trocar_separadores(f"{100 * (atual / anterior - 1):+,.1f}") + "%"


def trocar_separadores(texto):
    """1,234.50 -> 1.234,50"""
    return texto.replace(",", "X").replace(".", ",").replace("X", ".")


def em_reais(valor):
    return "não disponível" if valor is None else "R$ " + trocar_separadores(f"{valor:,.2f}")


def em_reais_curto(valor):
    """Para os cards, onde o número inteiro não cabe."""
    if valor is None:
        return em_reais(valor)
    if valor >= 1_000_000_000:
        return "R$ " + trocar_separadores(f"{valor / 1_000_000_000:,.2f}") + " bi"
    if valor >= 1_000_000:
        return "R$ " + trocar_separadores(f"{valor / 1_000_000:,.1f}") + " mi"
    return em_reais(valor).split(",")[0]


def em_numero(valor):
    return "não disponível" if valor is None else trocar_separadores(f"{valor:,.0f}")


def em_porcentagem(valor):
    return "não disponível" if valor is None else trocar_separadores(f"{valor:.2f}") + "%"
