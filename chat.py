"""A conversa. Com chave, a IA escolhe a ferramenta. Sem chave, palavras-chave escolhem.

Nos dois casos quem calcula é o Python, com as funções de dados.py.
"""

import json
import os
import re

import pandas as pd
import requests

import dados

URL = "https://openrouter.ai/api/v1/chat/completions"

# nome: (função que calcula, função que formata, descrição para a IA, palavras do modo local)
FERRAMENTAS = {
    "receita_por_cliente": (
        dados.receita_por_cliente, dados.em_reais,
        "Receita média por cliente: quanto cada cliente gasta em média. Não confundir com ticket médio, que é por pedido.",
        ["por cliente", "cada cliente", "cliente gasta"],
    ),
    "receita_por_mes": (
        dados.receita_por_mes, dados.em_tabela,
        "Receita de cada mês. Use para evolução no tempo, melhor mês ou pior mês.",
        ["por mes", "cada mes", "melhor mes", "pior mes", "mensal", "evolucao"],
    ),
    "top_locais": (
        dados.top_locais, dados.em_tabela,
        "Os 5 locais (cidades ou países) com maior receita. Use para 'onde mais vendemos'.",
        ["cidade", "pais", "local", "locais", "onde"],
    ),
    "taxa_cancelamento": (
        dados.taxa_cancelamento, dados.em_porcentagem,
        "Percentual de pedidos cancelados sobre todos os pedidos.",
        ["cancel"],
    ),
    "ticket_medio": (
        dados.ticket_medio, dados.em_reais,
        "Ticket médio: valor médio de cada pedido concluído.",
        ["ticket", "valor medio", "por pedido"],
    ),
    "clientes_unicos": (
        dados.clientes_unicos, dados.em_numero,
        "Quantos clientes diferentes compraram.",
        ["cliente"],
    ),
    "total_pedidos": (
        dados.total_pedidos, dados.em_numero,
        "Quantos pedidos foram concluídos.",
        ["quantos pedidos", "quantas vendas", "quantas compras", "numero de pedidos", "pedidos"],
    ),
    "receita_total": (
        dados.receita_total, dados.em_reais,
        "Receita total (faturamento) dos pedidos concluídos.",
        ["receita", "faturamento", "faturou", "faturamos", "vendemos", "vendeu"],
    ),
}

MESES = ["janeiro", "fevereiro", "marco", "abril", "maio", "junho",
         "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"]
TRIMESTRES = ["primeiro trimestre", "segundo trimestre", "terceiro trimestre", "quarto trimestre"]

# Palavras que podem vir depois de "em", "de", "na"... sem ser um filtro.
COMUNS = """a o as os um uma cada todo todos toda todas meu meus minha minhas nosso nossa
ano mes meses trimestre periodo categoria categorias media total valor dinheiro
venda vendas compra compras pedido pedidos cliente clientes produto produtos loja planilha base dados""".split()


def executar(nome, filtros, vendas):
    """Roda a ferramenta pelo nome e devolve o resultado já formatado."""
    if nome not in FERRAMENTAS:
        return {"erro": f"A ferramenta {nome} não existe."}
    if filtros.get("categoria") and filtros["categoria"] not in set(vendas["categoria"]):
        return {"erro": f"A categoria {filtros['categoria']} não existe."}

    calcular, formatar = FERRAMENTAS[nome][:2]
    filtros = {k: v for k, v in filtros.items() if k in ("categoria", "data_inicio", "data_fim") and v}
    try:
        return {"resultado": formatar(calcular(dados.filtrar(vendas, **filtros))), "filtros": filtros}
    except ValueError:
        return {"erro": "Data inválida. Use o formato AAAA-MM-DD."}


# --------------------------------------------------- modo IA (com a chave)
def descrever_ferramentas():
    """Monta a lista de ferramentas no formato que o modelo entende."""
    parametros = {
        "type": "object",
        "properties": {
            "categoria": {"type": "string", "description": "Filtra por uma categoria. Omita para todas."},
            "data_inicio": {"type": "string", "description": "Início do período, AAAA-MM-DD."},
            "data_fim": {"type": "string", "description": "Fim do período, AAAA-MM-DD."},
        },
    }
    return [
        {"type": "function", "function": {"name": nome, "description": item[2], "parameters": parametros}}
        for nome, item in FERRAMENTAS.items()
    ]


def responder_com_ia(historico, vendas, chave):
    categorias = list(vendas["categoria"].unique()[:30])
    instrucoes = (
        "Você responde perguntas sobre vendas, em português e em poucas frases. "
        "Nunca calcule nem invente números: use sempre as ferramentas e copie os valores como vieram. "
        "Se nenhuma ferramenta responder, diga que não tem esse dado. "
        f"Os dados vão de {vendas['data'].min():%Y-%m-%d} a {vendas['data'].max():%Y-%m-%d}. "
        f"Categorias: {', '.join(categorias)}."
    )
    mensagens = [{"role": "system", "content": instrucoes}] + historico
    consultas = []

    for _ in range(5):  # no máximo 5 idas e voltas com o modelo
        resposta = requests.post(
            URL,
            headers={"Authorization": f"Bearer {chave}"},
            json={
                "model": os.getenv("OPENROUTER_MODEL", "openrouter/free"),
                "messages": mensagens,
                "tools": descrever_ferramentas(),
            },
            timeout=60,
        )
        resposta.raise_for_status()
        mensagem = resposta.json()["choices"][0]["message"]

        # Sem pedido de ferramenta, a resposta está pronta.
        if not mensagem.get("tool_calls"):
            if not mensagem.get("content"):
                break
            return mensagem["content"], consultas

        # A IA pediu ferramentas: o Python calcula e devolve o resultado para ela.
        mensagens.append(mensagem)
        for pedido in mensagem["tool_calls"]:
            nome = pedido["function"]["name"]
            filtros = json.loads(pedido["function"].get("arguments") or "{}")
            resultado = executar(nome, filtros, vendas)
            consultas.append({"ferramenta": nome, **resultado})
            mensagens.append({
                "role": "tool",
                "tool_call_id": pedido["id"],
                "content": json.dumps(resultado, ensure_ascii=False),
            })

    raise ValueError("O modelo não chegou a uma resposta.")


# -------------------------------------------------- modo local (sem chave)
def achar_filtros(pergunta, vendas):
    """Procura categoria, mês ou trimestre no texto da pergunta."""
    filtros = {}
    for categoria in vendas["categoria"].unique():
        if dados.sem_acento(categoria) in pergunta:
            filtros["categoria"] = categoria

    ano = vendas["data"].max().year
    for i, trimestre in enumerate(TRIMESTRES):
        if trimestre in pergunta:
            periodo = pd.Period(f"{ano}Q{i + 1}")
            filtros["data_inicio"], filtros["data_fim"] = f"{periodo.start_time:%Y-%m-%d}", f"{periodo.end_time:%Y-%m-%d}"
    for i, mes in enumerate(MESES):
        if mes in pergunta.split():
            periodo = pd.Period(f"{ano}-{i + 1:02d}")
            filtros["data_inicio"], filtros["data_fim"] = f"{periodo.start_time:%Y-%m-%d}", f"{periodo.end_time:%Y-%m-%d}"
    return filtros


def achar_desconhecida(pergunta, vendas):
    """Devolve a palavra que parece um filtro, mas não é categoria, mês nem trimestre da base."""
    conhecidas = " ".join([*COMUNS, *MESES, *TRIMESTRES, *map(dados.sem_acento, vendas["categoria"].unique())]).split()
    anos = vendas["data"].dt.year.unique()
    if len(anos) == 1:
        conhecidas.append(str(anos[0]))
    das_ferramentas = [palavra for item in FERRAMENTAS.values() for palavra in item[3]]

    for palavra in re.findall(r"\b(?:em|de|da|do|das|dos|na|no|nas|nos|categoria)\s+(?=(\w+))", pergunta):
        if palavra not in conhecidas and not any(trecho in palavra for trecho in das_ferramentas):
            return palavra
    return None


def responder_local(pergunta, vendas):
    pergunta = dados.sem_acento(pergunta).replace("?", " ").replace(",", " ")
    for nome, (_, _, descricao, palavras) in FERRAMENTAS.items():
        if any(palavra in pergunta for palavra in palavras):
            # Melhor avisar do que mostrar o total como se fosse a resposta.
            desconhecida = achar_desconhecida(pergunta, vendas)
            if desconhecida:
                categorias = ", ".join(sorted(vendas["categoria"].unique())[:30])
                return (
                    f"Não encontrei **{desconhecida}** nos filtros desta base, então não calculei. "
                    f"Posso filtrar por mês, trimestre ou categoria: {categorias}.",
                    [],
                )
            saida = executar(nome, achar_filtros(pergunta, vendas), vendas)
            resultado, filtros = saida["resultado"], saida["filtros"]
            if isinstance(resultado, dict):
                resultado = "\n".join(f"- {chave}: **{valor}**" for chave, valor in resultado.items())
            else:
                resultado = f"**{resultado}**"
            partes = [filtros["categoria"]] if "categoria" in filtros else []
            if "data_inicio" in filtros:
                partes.append(f"{filtros['data_inicio']} a {filtros['data_fim']}")
            usado = ", ".join(partes) or "todos os dados"
            texto = f"{resultado}\n\n{descricao.split('.')[0]}. Filtro: {usado}."
            return texto, [{"ferramenta": nome, **saida}]
    return (
        "Não entendi a pergunta. Sei responder sobre receita, pedidos, ticket médio, clientes, "
        "cancelamento, receita por mês e locais que mais vendem.",
        [],
    )


# ----------------------------------------------------------------- entrada
def chave_openrouter():
    chave = os.getenv("OPENROUTER_API_KEY", "").strip()
    return "" if chave == "coloque-sua-chave-aqui" else chave


def responder(historico, vendas):
    """Devolve (texto, consultas feitas, modo usado)."""
    if chave_openrouter():
        try:
            return *responder_com_ia(historico, vendas, chave_openrouter()), "IA"
        except (requests.RequestException, ValueError, KeyError, IndexError, TypeError, AttributeError):
            # O modelo gratuito falha às vezes: o modo local assume a pergunta.
            return *responder_local(historico[-1]["content"], vendas), "local (a IA não respondeu)"
    return *responder_local(historico[-1]["content"], vendas), "local"
