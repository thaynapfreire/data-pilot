"""Baixa o contorno dos estados na API de malhas do IBGE. Rode com: python dados_publicos/baixar_mapa.py"""

import gzip
import json
import urllib.request
from pathlib import Path

FONTE = (
    "https://servicodados.ibge.gov.br/api/v3/malhas/paises/BR"
    "?formato=application/vnd.geo%2Bjson&intrarregiao=UF&qualidade=minima"
)
# Código do IBGE -> (sigla, nome)
ESTADOS = {
    "11": ("RO", "Rondônia"), "12": ("AC", "Acre"), "13": ("AM", "Amazonas"), "14": ("RR", "Roraima"),
    "15": ("PA", "Pará"), "16": ("AP", "Amapá"), "17": ("TO", "Tocantins"), "21": ("MA", "Maranhão"),
    "22": ("PI", "Piauí"), "23": ("CE", "Ceará"), "24": ("RN", "Rio Grande do Norte"), "25": ("PB", "Paraíba"),
    "26": ("PE", "Pernambuco"), "27": ("AL", "Alagoas"), "28": ("SE", "Sergipe"), "29": ("BA", "Bahia"),
    "31": ("MG", "Minas Gerais"), "32": ("ES", "Espírito Santo"), "33": ("RJ", "Rio de Janeiro"),
    "35": ("SP", "São Paulo"), "41": ("PR", "Paraná"), "42": ("SC", "Santa Catarina"),
    "43": ("RS", "Rio Grande do Sul"), "50": ("MS", "Mato Grosso do Sul"), "51": ("MT", "Mato Grosso"),
    "52": ("GO", "Goiás"), "53": ("DF", "Distrito Federal"),
}


def sentido_horario(anel):
    """O Plotly pinta o lado de fora do estado se o contorno vier no sentido anti-horário."""
    area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(anel, anel[1:] + anel[:1]))
    return anel[::-1] if area > 0 else anel


if __name__ == "__main__":
    with urllib.request.urlopen(urllib.request.Request(FONTE, headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as resposta:
        corpo = resposta.read()
    mapa = json.loads(gzip.decompress(corpo) if corpo[:2] == b"\x1f\x8b" else corpo)
    for estado in mapa["features"]:
        sigla, nome = ESTADOS[estado["properties"]["codarea"]]
        estado["id"] = sigla
        estado["properties"] = {"nome": nome}
        forma = estado["geometry"]
        if forma["type"] == "Polygon":
            forma["coordinates"] = [sentido_horario(anel) for anel in forma["coordinates"]]
        else:
            forma["coordinates"] = [[sentido_horario(anel) for anel in parte] for parte in forma["coordinates"]]
    destino = Path(__file__).parent / "estados.json"
    destino.write_text(json.dumps(mapa, ensure_ascii=False), encoding="utf-8")
    print(f"{len(mapa['features'])} estados salvos em {destino.name}.")
