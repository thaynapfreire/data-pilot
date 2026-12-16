"""Confere os números numa base pequena. Rode com: python -m pytest"""

import pandas as pd
import pytest

import chat
import dados
from dados_publicos.baixar_base import tirar_repetidos


@pytest.fixture
def autos():
    return pd.DataFrame({
        "data": pd.to_datetime([
            "2025-01-10", "2025-02-05", "2025-10-01", "2025-11-20", "2025-12-31",
            "2026-01-10", "2026-02-05", "2026-02-06", "2026-11-20", "2026-11-30",
        ]),
        "tipo": ["Flora", "Pesca", "Flora", "Fauna", "Flora", "Flora", "Pesca", "Flora", "Fauna", "Flora"],
        "uf": ["PA", "SP", "MS", "MT", "PA", "PA", "SP", "PA", "MT", "PA"],
        "valor": [1000.0, 500.0, 9000.0, None, 300.0, 2000.0, 500.0, 4000.0, None, 100.0],  # sem valor: advertência
        "cancelado": ["não", "não", "não", "não", "não", "não", "não", "não", "não", "sim"],
        "municipio": ["ALTAMIRA", "SANTOS", "CORUMBA", "SINOP", "ALTAMIRA", "ALTAMIRA", "SANTOS", "ALTAMIRA", "SINOP", "ALTAMIRA"],
    })


def test_metricas(autos):
    ano = dados.filtrar(autos, ano=2026)
    assert dados.total_autos(ano) == 4
    assert dados.valor_total(ano) == 6500
    assert dados.valor_medio(ano) == pytest.approx(6500 / 3)
    assert dados.valor_mediano(ano) == 2000
    assert dados.taxa_cancelamento(ano) == 20
    assert dados.agrupar(dados.filtrar(autos, ano=2025), "mes", dados.total_autos).to_dict() == {
        "Jan/25": 1, "Fev/25": 1, "Out/25": 1, "Nov/25": 1, "Dez/25": 1}


def test_os_dois_anos_param_no_mesmo_dia(autos):
    periodo = dados.mesmo_periodo(autos, autos["data"].max())  # 30/11: o auto de 31/12/2025 fica de fora
    assert len(dados.filtrar(periodo, ano=2025)) == 4 and len(dados.filtrar(periodo, ano=2026)) == 5


def test_o_ultimo_dia_incompleto_sai(tmp_path, autos):
    autos.to_csv(tmp_path / "autos_2026.csv", sep=";", decimal=",", index=False)
    assert dados.ler(tmp_path)["data"].max() == pd.Timestamp("2026-11-20")


def test_municipio_escrito_de_dois_jeitos_vira_um_so():
    autos = pd.DataFrame({
        "uf": ["PA", "PA", "AC", "RN", "PB", "TO"],
        "municipio": ["TRAIRAO", "Trairão", "FEIJO", "ARES", "Nome Novo", "SAO LUIS"],
    })
    oficiais = [["PA", "Trairão"], ["AC", "Feijó"], ["RN", "Arez"], ["MA", "São Luís"]]
    # Sem par na lista, ou com par só em outro estado, o nome fica como veio.
    assert list(dados.padronizar_municipios(autos, oficiais)["municipio"]) == ["Trairão", "Trairão", "Feijó", "Arez", "Nome Novo", "SAO LUIS"]


def test_variacao():
    assert dados.variacao(100, 112.5) == "+12,5%"
    assert dados.variacao(2000, 1000) == "-50,0%"
    assert dados.variacao(4.26, 4.0, em_pontos=True) == "-0,26 p.p."
    assert dados.variacao(0, 5) == "sem comparação"


def test_filtro_vazio_nao_quebra(autos):
    vazio = dados.filtrar(autos, uf="AC")
    assert dados.em_reais_curto(dados.valor_medio(vazio)) == "não disponível"


@pytest.mark.parametrize("pergunta, filtros", [
    ("Quantos autos no Pará?", {"uf": ["PA"]}),
    ("Quantos autos no para?", {"uf": ["PA"]}),
    ("Quantos autos para Mato Grosso?", {"uf": ["MT"]}),
    ("Quantos autos em SP?", {"uf": ["SP"]}),
    ("Quantos autos em Mato Grosso do Sul?", {"uf": ["MS"]}),
    ("Quantos autos no estado de São Paulo?", {"uf": ["SP"]}),
    ("Quantos autos do tipo Flora?", {"tipo": ["Flora"]}),
    ("Quantos autos de Pesca no Pará no mês de fevereiro?", {"tipo": ["Pesca"], "uf": ["PA"], "mes_inicio": 2, "mes_fim": 2}),
    ("Quantos autos de outubro a dezembro?", {"mes_inicio": 10, "mes_fim": 12}),
    ("Quantos autos no quarto trimestre?", {"mes_inicio": 10, "mes_fim": 12}),
    ("Quantos autos em 2025?", {"ano": 2025}),
    ("Quantos autos no ano passado no Pará?", {"uf": ["PA"], "ano": 2025}),
    ("Quantos autos neste ano?", {"ano": 2026}),
])
def test_filtros_da_pergunta(autos, pergunta, filtros):
    consulta = chat.responder_local(pergunta, autos)[1][0]
    assert consulta["filtros"] == {"ano": 2026, **filtros} and "agrupado_por" not in consulta


@pytest.mark.parametrize("pergunta, ferramenta, grupo, ordem", [
    ("quais os estados com autos mais comuns em flora?", "total_autos", "estado", "maior"),
    ("Pesca por estado", "total_autos", "estado", "maior"),
    ("compare Pará e São Paulo", "total_autos", "estado", "maior"),
    ("autos de flora e pesca em fevereiro", "total_autos", "tipo de infração", "maior"),
    ("qual estado tem menos autos?", "total_autos", "estado", "menor"),
    ("quais as infrações mais comuns no Pará?", "total_autos", "tipo de infração", "maior"),
    ("valor das multas por tipo", "valor_total", "tipo de infração", "maior"),
    ("qual a maior multa de flora por estado?", "valor_maximo", "estado", "maior"),
    ("autos por mês de janeiro a março", "total_autos", "mês", "tempo"),
    ("qual mês teve mais autos?", "total_autos", "mês", "maior"),
    ("top 10 cidades com mais multas", "total_autos", "município", "maior"),
    ("taxa de cancelamento por estado", "taxa_cancelamento", "estado", "maior"),
])
def test_agrupamento_da_pergunta(autos, pergunta, ferramenta, grupo, ordem):
    consulta = chat.responder_local(pergunta, autos)[1][0]
    assert (consulta["ferramenta"], consulta["agrupado_por"], consulta["ordem"]) == (ferramenta, grupo, ordem)


def test_agrupamento_calcula_certo(autos):
    consulta = chat.responder_local("valor das multas por estado", autos)[1][0]
    assert consulta["resultado"] == {"Pará": "R$ 6.000,00", "São Paulo": "R$ 500,00", "Mato Grosso": "R$ 0,00"}


@pytest.mark.parametrize("pergunta", ["compare 2025 e 2026", "quanto variou a quantidade de autos?", "autos por ano"])
def test_comparacao_dos_anos(autos, pergunta):
    assert chat.responder_local(pergunta, autos)[1][0]["resultado"] == {"2025": "4", "2026": "4", "Variação": "+0,0%"}


@pytest.mark.parametrize("pergunta, trecho", [
    ("foi o mesmo tema nos dois anos?", "Sim, foi o mesmo: **Flora**"),
    ("o tema de autos mais reclamado foi o mesmo nos dois anos?", "Sim, foi o mesmo: **Flora**"),
    ("o mês com mais autos foi o mesmo em 2025 e 2026?", "Não. Em 2025 foi **Jan** e, em 2026, **Fev**"),
])
def test_foi_o_mesmo_nos_dois_anos(autos, pergunta, trecho):
    assert trecho in chat.responder_local(pergunta, autos)[0]


def test_comparacao_por_estado(autos):
    consulta = chat.responder_local("quais estados mais cresceram?", autos)[1][0]
    assert consulta["ordem"] == "cresceu"
    assert list(consulta["resultado"].items())[0] == ("Pará", "2 (2025: 1, +100,0%)")


@pytest.mark.parametrize("pergunta, trecho", [
    ("quanto foi aplicado em multas?", "R$ 6.500,00"),
    ("quanto foi arrecadado?", "não diz quais foram pagas"),
    ("quem foi multado no Pará?", "não tem nome nem CPF"),
    ("por que o Pará tem mais autos?", "Pará teve **2** autos em 2026 e ficou em **1º lugar**"),
    ("por que o Pará tem mais autos?", "1. Flora: **2 (100,0%)**"),
    ("por que o Pará tem mais autos?", "a base não diz"),
    ("por que o Pará tem mais autos de Flora?", "não o motivo"),
    ("por que os autos existem?", "não o motivo"),
    ("de onde vieram os dados?", "PAMGIA"),
    ("como você baixou a base?", "PAMGIA"),
    ("quantos autos de mineração?", "**Mineração** não é um filtro"),
    ("autos por estado e por tipo", "um critério de cada vez"),
    ("oi", "Não entendi"),
])
def test_respostas_com_cuidado(autos, pergunta, trecho):
    assert trecho in chat.responder_local(pergunta, autos)[0]


@pytest.mark.parametrize("pergunta", ["Quantos autos em Belém?", "Quantos autos em 2019?", "Qual o valor das multas da Petrobras?"])
def test_filtro_que_nao_existe_avisa_em_vez_de_mostrar_o_total(autos, pergunta):
    texto, consultas = chat.responder_local(pergunta, autos)
    assert ("não é um filtro" in texto or "só tem" in texto) and consultas == []


def test_repetidos_ficam_com_o_auto_valido():
    linhas = [
        {"num_auto_infracao": "A", "seq_auto_infracao": 1, "sit_cancelado": "N"},
        {"num_auto_infracao": "A", "seq_auto_infracao": 2, "sit_cancelado": "S"},
        {"num_auto_infracao": "B", "seq_auto_infracao": None, "sit_cancelado": "S"},
    ]
    assert [(x["num_auto_infracao"], x["sit_cancelado"]) for x in tirar_repetidos(linhas)] == [("A", "N"), ("B", "S")]
