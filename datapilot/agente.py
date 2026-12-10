"""Camada 5: o chat. Sem framework de agentes, só a API do OpenRouter.

Fluxo:
1. manda a conversa + a lista de ferramentas ao modelo;
2. se o modelo pedir uma ferramenta, o Python executa e devolve o resultado;
3. repete até o modelo responder em texto.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field

import pandas as pd
import requests

from datapilot import ferramentas

URL = "https://openrouter.ai/api/v1/chat/completions"
MODELO_PADRAO = "openrouter/free"
MAX_RODADAS = 5
TIMEOUT = 90


class ErroDoModelo(RuntimeError):
    """Falha ao falar com o OpenRouter (limite de uso, chave inválida, rede...)."""


@dataclass
class Resposta:
    texto: str
    chamadas: list[dict] = field(default_factory=list)  # ferramentas usadas, para mostrar na tela
    modelo: str | None = None


def prompt_de_sistema(df: pd.DataFrame) -> str:
    inicio = df["data_pedido"].min().strftime("%Y-%m-%d")
    fim = df["data_pedido"].max().strftime("%Y-%m-%d")
    categorias = ", ".join(sorted(df["categoria"].unique()))
    return (
        "Você é o Data Pilot, assistente que responde perguntas sobre as vendas de uma loja.\n"
        "Regras:\n"
        "- Nunca calcule nem invente números. Todo número da resposta tem que vir de uma ferramenta.\n"
        "- Copie os valores exatamente como a ferramenta devolveu (já estão formatados em R$).\n"
        "- Se nenhuma ferramenta responde à pergunta, diga que não tem esse dado.\n"
        "- Responda em português do Brasil, em poucas frases, e diga o filtro usado (categoria/período).\n"
        f"Contexto da base: pedidos de {inicio} a {fim}. Categorias: {categorias}.\n"
        "Para meses ou trimestres, converta em data_inicio e data_fim no formato AAAA-MM-DD."
    )


def _chamar_api(mensagens: list[dict], chave: str, modelo: str) -> dict:
    try:
        resposta = requests.post(
            URL,
            headers={
                "Authorization": f"Bearer {chave}",
                "Content-Type": "application/json",
                "X-Title": "Data Pilot",
            },
            json={
                "model": modelo,
                "messages": mensagens,
                "tools": ferramentas.FERRAMENTAS,
                "tool_choice": "auto",
                "temperature": 0,
            },
            timeout=TIMEOUT,
        )
    except requests.RequestException as erro:
        raise ErroDoModelo(f"Não consegui falar com o OpenRouter: {erro}") from erro

    if resposta.status_code == 429:
        raise ErroDoModelo("Limite de uso do modelo gratuito atingido. Espere um pouco e tente de novo.")
    if resposta.status_code == 401:
        raise ErroDoModelo("Chave do OpenRouter inválida. Confira OPENROUTER_API_KEY no .env.")
    if resposta.status_code >= 400:
        raise ErroDoModelo(f"O OpenRouter respondeu com erro {resposta.status_code}: {resposta.text[:300]}")

    dados = resposta.json()
    if "error" in dados:
        raise ErroDoModelo(f"O modelo devolveu um erro: {dados['error']}")
    if not dados.get("choices"):
        raise ErroDoModelo("O modelo não devolveu resposta. Tente de novo.")
    return dados


def responder(historico: list[dict], df: pd.DataFrame, chave: str | None = None, modelo: str | None = None) -> Resposta:
    """Recebe o histórico [{'role': 'user'|'assistant', 'content': ...}] e devolve a resposta."""
    chave = chave or os.getenv("OPENROUTER_API_KEY")
    modelo = modelo or os.getenv("OPENROUTER_MODEL") or MODELO_PADRAO
    if not chave:
        raise ErroDoModelo("Falta a chave OPENROUTER_API_KEY no arquivo .env.")

    mensagens = [{"role": "system", "content": prompt_de_sistema(df)}] + list(historico)
    chamadas: list[dict] = []
    modelo_usado = None

    for _ in range(MAX_RODADAS):
        dados = _chamar_api(mensagens, chave, modelo)
        modelo_usado = dados.get("model", modelo)
        mensagem = dados["choices"][0]["message"]
        pedidos = mensagem.get("tool_calls") or []

        if not pedidos:
            return Resposta(texto=(mensagem.get("content") or "").strip() or "(resposta vazia)", chamadas=chamadas, modelo=modelo_usado)

        # Guarda o pedido do modelo e responde cada ferramenta com o resultado calculado em Python.
        mensagens.append({"role": "assistant", "content": mensagem.get("content") or "", "tool_calls": pedidos})
        for pedido in pedidos:
            nome = pedido["function"]["name"]
            argumentos = pedido["function"].get("arguments") or "{}"
            resultado = ferramentas.executar(nome, argumentos, df)
            chamadas.append({"ferramenta": nome, "argumentos": argumentos, "resultado": resultado})
            mensagens.append(
                {
                    "role": "tool",
                    "tool_call_id": pedido.get("id", nome),
                    "name": nome,
                    "content": json.dumps(resultado, ensure_ascii=False),
                }
            )

    return Resposta(
        texto="Não consegui fechar a resposta depois de várias consultas. Tente reformular a pergunta.",
        chamadas=chamadas,
        modelo=modelo_usado,
    )
