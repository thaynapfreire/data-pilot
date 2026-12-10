"""Testes: limpeza, métricas e ferramentas devolvem os mesmos números.

Rode com:  python -m pytest
"""

from pathlib import Path

import pandas as pd
import pytest

from datapilot import ferramentas
from datapilot import limpeza as lp
from datapilot import metricas as m

EXEMPLO = Path(__file__).resolve().parents[1] / "dados_exemplo" / "sales.csv"


@pytest.fixture(scope="module")
def df(tmp_path_factory):
    bruto = lp.ler_arquivo(EXEMPLO.read_bytes(), EXEMPLO.name)
    padronizado = lp.aplicar_mapeamento(bruto, lp.sugerir_mapeamento(list(bruto.columns)))
    limpo, _ = lp.limpar(padronizado)
    caminho = tmp_path_factory.mktemp("dados") / "limpo.csv"
    lp.salvar_limpo(limpo, caminho)
    return lp.ler_limpo(caminho)


@pytest.fixture
def mini():
    """Base pequena, com resultado conhecido de cabeça."""
    bruto = pd.DataFrame(
        {
            "Pedido": ["1", "2", "2", "3", "4"],
            "Data": ["2025-01-10", "15/01/2025", "2025-01-15", "2025-02-01", "2025-02-20"],
            "Cliente": ["A", "B", "B", "A", "C"],
            "Situação": ["Concluído", " concluido ", "CONCLUIDO", "Cancelado", "Pendente"],
            "Preço": ["100,00", "R$ 1.000,50", "1000.50", "50", "70"],
            "Qtd": ["2", "1", "1", "1", "1"],
            "Categoria": ["Casa", "Moda", "Moda", "Casa", "Casa"],
            "Cidade": ["Recife", "Salvador", "Salvador", "Recife", "Natal"],
        }
    )
    limpo, relatorio = lp.limpar(lp.aplicar_mapeamento(bruto, lp.sugerir_mapeamento(list(bruto.columns))))
    return limpo, relatorio


def test_mapeamento_reconhece_sinonimos(mini):
    bruto_cols = ["Pedido", "Data", "Cliente", "Situação", "Preço", "Qtd", "Categoria", "Cidade"]
    sugestao = lp.sugerir_mapeamento(bruto_cols)
    assert sugestao["status"] == "Situação"
    assert sugestao["preco_unitario"] == "Preço"
    assert sugestao["quantidade"] == "Qtd"


def test_limpeza_mini(mini):
    limpo, relatorio = mini
    # A linha 2 aparece em dois formatos de data e de status: depois de padronizar, é duplicada.
    assert relatorio["duplicadas_removidas"] == 1
    assert len(limpo) == 4
    assert set(limpo["status"]) == {"concluido", "cancelado", "pendente"}
    assert limpo.loc[limpo["id_pedido"] == "2", "receita"].item() == 1000.50


def test_metricas_mini(mini):
    limpo, _ = mini
    assert m.receita_total(limpo) == 1200.50  # 2 x 100 + 1000,50
    assert m.total_pedidos(limpo) == 2
    assert m.ticket_medio(limpo) == 600.25
    assert m.clientes_unicos(limpo) == 2
    assert m.taxa_cancelamento(limpo) == 25.0  # 1 cancelado em 4 pedidos
    assert m.receita_media_por_cliente(limpo) == 600.25
    assert m.receita_por_mes(limpo).to_dict("records") == [{"mes": "2025-01", "receita": 1200.50}]


def test_formatacao():
    assert m.formatar_brl(1234567.8) == "R$ 1.234.567,80"
    assert m.formatar_numero(2345) == "2.345"


def test_salvar_e_ler_preservam_os_numeros(df):
    assert df["data_pedido"].dtype.kind == "M"
    assert df["receita"].dtype.kind == "f"
    assert df.duplicated().sum() == 0


def test_metricas_batem_com_calculo_direto(df):
    conc = df[df["status"] == "concluido"]
    assert m.receita_total(df) == round(conc["receita"].sum(), 2)
    assert m.total_pedidos(df) == conc["id_pedido"].nunique()
    assert m.clientes_unicos(df) == conc["id_cliente"].nunique()


def test_ferramenta_igual_ao_painel(df):
    """O número do chat é o mesmo do card do painel."""
    resultado = ferramentas.executar("receita_total", '{"categoria": "Moda"}', df)
    assert resultado["receita_total"] == m.formatar_brl(m.receita_total(m.filtrar(df, "Moda")))
    resumo = ferramentas.executar("resumo_vendas", "{}", df)
    assert resumo["ticket_medio"] == m.formatar_brl(m.ticket_medio(df))


def test_ferramenta_com_periodo(df):
    q4 = ferramentas.executar("receita_total", {"data_inicio": "2025-10-01", "data_fim": "2025-12-31"}, df)
    esperado = m.receita_total(df[(df["data_pedido"] >= "2025-10-01") & (df["data_pedido"] <= "2025-12-31")])
    assert q4["receita_total"] == m.formatar_brl(esperado)


def test_ferramenta_erros_voltam_como_texto(df):
    assert "erro" in ferramentas.executar("receita_total", '{"categoria": "Brinquedos"}', df)
    assert "erro" in ferramentas.executar("receita_total", '{"data_inicio": "ontem"}', df)
    assert "erro" in ferramentas.executar("nao_existe", "{}", df)


def test_toda_ferramenta_descrita_tem_executor():
    nomes = {f["function"]["name"] for f in ferramentas.FERRAMENTAS}
    assert nomes == set(ferramentas.EXECUTORES)


class _RespostaFalsa:
    def __init__(self, dados):
        self.status_code = 200
        self._dados = dados
        self.text = ""

    def json(self):
        return self._dados


def test_agente_executa_a_ferramenta_pedida(df, monkeypatch):
    """Simula o OpenRouter: 1ª resposta pede uma ferramenta, 2ª responde em texto."""
    from datapilot import agente

    enviados = []
    respostas = [
        {"model": "falso", "choices": [{"message": {"content": "", "tool_calls": [
            {"id": "c1", "type": "function", "function": {"name": "ticket_medio", "arguments": '{"categoria": "Casa"}'}}
        ]}}]},
        {"model": "falso", "choices": [{"message": {"content": "O ticket médio de Casa é ..."}}]},
    ]

    def post_falso(url, headers, json, timeout):
        enviados.append(json)
        return _RespostaFalsa(respostas[len(enviados) - 1])

    monkeypatch.setattr(agente.requests, "post", post_falso)
    resposta = agente.responder([{"role": "user", "content": "ticket médio de casa?"}], df, chave="teste")

    assert resposta.chamadas[0]["ferramenta"] == "ticket_medio"
    esperado = m.formatar_brl(m.ticket_medio(m.filtrar(df, "Casa")))
    assert resposta.chamadas[0]["resultado"]["ticket_medio"] == esperado
    # O resultado calculado em Python foi devolvido ao modelo na 2ª chamada.
    ultima = enviados[1]["messages"][-1]
    assert ultima["role"] == "tool" and esperado in ultima["content"]
    assert len(enviados[0]["tools"]) == len(ferramentas.FERRAMENTAS)
