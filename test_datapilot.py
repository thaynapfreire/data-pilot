"""Confere os números numa planilha pequena. Rode com: python -m pytest"""

import pandas as pd
import pytest

import chat
import dados


@pytest.fixture
def vendas():
    # O pedido 2 está repetido, com data, status e preço escritos de outro jeito.
    planilha = pd.DataFrame({
        "Pedido": [1, 2, 2, 3, 4],
        "Data": ["2025-01-10", "15/01/2025", "2025-01-15", "2025-02-01", "2025-02-20"],
        "Cliente": ["A", "B", "B", "A", "C"],
        "Situação": ["Concluído", " concluido ", "CONCLUIDO", "Cancelado", "Pendente"],
        "Preço": ["100,00", "R$ 1.000,50", "1000.50", "50", "70"],
        "Qtd": [2, 1, 1, 1, 1],
        "Categoria": ["Casa", "Moda", "Moda", "Casa", "Casa"],
    })
    return dados.limpar(planilha)


def test_limpeza(vendas):
    assert len(vendas) == 4
    assert vendas["data"].dt.month.tolist() == [1, 1, 2, 2]


def test_metricas(vendas):
    assert dados.receita_total(vendas) == 1200.50
    assert dados.total_pedidos(vendas) == 2
    assert dados.ticket_medio(vendas) == 600.25
    assert dados.clientes_unicos(vendas) == 2
    assert dados.taxa_cancelamento(vendas) == 25
    assert dados.receita_por_cliente(vendas) == 600.25


def test_planilha_sem_cliente_e_sem_status():
    vendas = dados.limpar(pd.DataFrame({"data_compra": ["2020-03-01"], "valor_compra": [10.0]}))
    assert dados.receita_total(vendas) == 10
    assert dados.em_numero(dados.clientes_unicos(vendas)) == "não disponível"
    assert dados.em_porcentagem(dados.taxa_cancelamento(vendas)) == "não disponível"


@pytest.mark.parametrize("pergunta, ferramenta", [
    ("Qual foi a receita total?", "receita_total"),
    ("Qual a receita do quarto trimestre?", "receita_total"),
    ("Qual o ticket médio de Moda?", "ticket_medio"),
    ("Quais cidades mais vendem?", "top_locais"),
    ("Quanto cada cliente gasta em média?", "receita_por_cliente"),
    ("Quantos clientes temos?", "clientes_unicos"),
    ("Qual a taxa de cancelamento?", "taxa_cancelamento"),
    ("Qual o melhor mês?", "receita_por_mes"),
    ("Quantos pedidos tivemos?", "total_pedidos"),
])
def test_modo_local_escolhe_a_ferramenta(vendas, pergunta, ferramenta):
    assert chat.responder_local(pergunta, vendas)[1][0]["ferramenta"] == ferramenta


def test_modo_local_aplica_filtro(vendas):
    texto, _ = chat.responder_local("Qual a receita de Casa em janeiro?", vendas)
    assert "R$ 200,00" in texto


@pytest.mark.parametrize("pergunta", [
    "E quanto vendemos em Brinquedos?",
    "Qual o ticket médio da categoria Brinquedos?",
    "Qual a receita de 2024?",
])
def test_filtro_que_nao_existe_avisa_em_vez_de_mostrar_o_total(vendas, pergunta):
    texto, consultas = chat.responder_local(pergunta, vendas)
    assert "Não encontrei" in texto and "R$" not in texto
    assert consultas == []


def test_pergunta_desconhecida_nao_inventa(vendas):
    assert chat.responder_local("Vai chover amanhã?", vendas)[1] == []


def simular_modelo(monkeypatch, respostas):
    """Troca a internet por respostas prontas e guarda o que foi enviado."""
    enviados = []

    class Resposta:
        def raise_for_status(self):
            pass

        def json(self):
            return {"choices": [{"message": respostas[len(enviados) - 1]}]}

    def post(url, headers, json, timeout):
        enviados.append([dict(m) for m in json["messages"]])
        return Resposta()

    monkeypatch.setenv("OPENROUTER_API_KEY", "teste")
    monkeypatch.setattr(chat.requests, "post", post)
    return enviados


def test_modo_ia_usa_o_numero_do_python(vendas, monkeypatch):
    pedido = {"id": "1", "type": "function", "function": {"name": "ticket_medio", "arguments": '{"categoria": "Moda"}'}}
    enviados = simular_modelo(monkeypatch, [
        {"role": "assistant", "content": None, "tool_calls": [pedido]},
        {"role": "assistant", "content": "O ticket médio é R$ 1.000,50."},
    ])
    texto, consultas, modo = chat.responder([{"role": "user", "content": "ticket médio de Moda?"}], vendas)
    assert modo == "IA"
    assert consultas[0]["resultado"] == "R$ 1.000,50"
    assert "R$ 1.000,50" in enviados[1][-1]["content"]


def test_se_a_ia_falha_o_modo_local_responde(vendas, monkeypatch):
    simular_modelo(monkeypatch, [{"role": "assistant", "content": None}])
    texto, _, modo = chat.responder([{"role": "user", "content": "receita total?"}], vendas)
    assert "R$ 1.200,50" in texto and modo.startswith("local")
