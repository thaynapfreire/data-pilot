"""Baixa os autos de infração da camada pública de dados abertos do IBAMA.

Rode com: python dados_publicos/baixar_base.py
Sem dizer o ano, baixa 2025 e 2026.

Nome, CPF/CNPJ, descrição e coordenadas existem na fonte, mas não são pedidos aqui:
as perguntas do app não precisam deles. O número do auto só serve para tirar
repetidos e não vai para o arquivo, porque com ele dá para chegar à pessoa autuada.
"""

import csv
import datetime as dt
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

FONTE = (
    "https://pamgia.ibama.gov.br/server/rest/services/"
    "app_dadosabertos/adm_auto_infracao_p/MapServer/0/query"
)
COLUNAS = [
    "num_auto_infracao", "seq_auto_infracao", "dat_hora_auto_infracao",
    "tipo_infracao", "municipio", "uf", "val_auto_infracao", "sit_cancelado",
]
PAGINA = 2000


def baixar(ano):
    linhas = []
    while True:
        parametros = urllib.parse.urlencode({
            "where": f"dat_hora_auto_infracao >= DATE '{ano}-01-01' AND dat_hora_auto_infracao < DATE '{ano + 1}-01-01'",
            "outFields": ",".join(COLUNAS),
            "returnGeometry": "false",
            "orderByFields": "objectid",
            "resultOffset": len(linhas),
            "resultRecordCount": PAGINA,
            "f": "json",
        })
        pedido = urllib.request.Request(f"{FONTE}?{parametros}", headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(pedido, timeout=120) as resposta:
            pagina = [item["attributes"] for item in json.load(resposta)["features"]]
        linhas += pagina
        if len(pagina) < PAGINA:
            return linhas
        time.sleep(0.5)


def tirar_repetidos(linhas):
    """Fica com uma linha por auto: a não cancelada e, se empatar, a de registro mais novo."""
    escolhidas = {}
    for linha in linhas:
        chave = linha["num_auto_infracao"]
        ordem = (linha["sit_cancelado"] != "S", linha["seq_auto_infracao"] or 0)
        if chave not in escolhidas or ordem > escolhidas[chave][0]:
            escolhidas[chave] = (ordem, linha)
    return [linha for _, linha in escolhidas.values()]


def salvar(linhas, destino):
    linhas = sorted(linhas, key=lambda linha: linha["dat_hora_auto_infracao"])
    with open(destino, "w", newline="", encoding="utf-8") as arquivo:
        tabela = csv.writer(arquivo, delimiter=";")
        tabela.writerow(["id", "data", "tipo", "municipio", "uf", "valor", "cancelado"])
        for i, linha in enumerate(linhas, 1):
            data = dt.datetime.fromtimestamp(linha["dat_hora_auto_infracao"] / 1000, dt.timezone.utc)
            valor = linha["val_auto_infracao"]
            tabela.writerow([
                i, f"{data:%Y-%m-%d}", linha["tipo_infracao"], linha["municipio"], linha["uf"],
                "" if valor is None else f"{valor:.2f}".replace(".", ","),
                "sim" if linha["sit_cancelado"] == "S" else "não",
            ])


if __name__ == "__main__":
    for ano in [int(ano) for ano in sys.argv[1:]] or [2025, 2026]:
        recebidas = baixar(ano)
        unicas = tirar_repetidos(recebidas)
        destino = Path(__file__).parent / f"autos_{ano}.csv"
        salvar(unicas, destino)
        print(f"Recebidas: {len(recebidas)}. Repetidas retiradas: {len(recebidas) - len(unicas)}. Salvas em {destino.name}: {len(unicas)}.")
