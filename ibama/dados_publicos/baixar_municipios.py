"""Baixa a lista oficial de municípios do IBGE. Rode com: python dados_publicos/baixar_municipios.py

Na base do IBAMA, o mesmo município aparece escrito de jeitos diferentes ("Trairão" e "TRAIRAO").
Esta lista é a referência para juntar tudo com o nome certo.
"""

import gzip
import json
import urllib.request
from pathlib import Path

FONTE = "https://servicodados.ibge.gov.br/api/v1/localidades/municipios?view=nivelado"

if __name__ == "__main__":
    pedido = urllib.request.Request(FONTE, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(pedido, timeout=60) as resposta:
        corpo = resposta.read()
    lista = json.loads(gzip.decompress(corpo) if corpo[:2] == b"\x1f\x8b" else corpo)
    nomes = sorted([linha["UF-sigla"], linha["municipio-nome"]] for linha in lista)
    destino = Path(__file__).parent / "municipios.json"
    destino.write_text(json.dumps(nomes, ensure_ascii=False), encoding="utf-8")
    print(f"{len(nomes)} municípios salvos em {destino.name}.")
