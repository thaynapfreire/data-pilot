"""Gera uma base de vendas fictícia para testar o Data Pilot.

A base sai "suja" de propósito, como uma planilha real:
- status escrito de vários jeitos ("Concluído", " concluido ", "ENTREGUE"...);
- datas em dois formatos (2025-03-14 e 14/03/2025);
- linhas duplicadas.

Assim a etapa de limpeza tem trabalho de verdade.

Uso:
    python scripts/gerar_base_exemplo.py
"""

from pathlib import Path

import numpy as np
import pandas as pd

SEMENTE = 42
TOTAL_PEDIDOS = 2400
TOTAL_CLIENTES = 380
DUPLICADAS = 60
SAIDA = Path(__file__).resolve().parents[1] / "dados_exemplo" / "sales.csv"

CIDADES = [
    ("São Paulo", "SP", 0.22),
    ("Rio de Janeiro", "RJ", 0.14),
    ("Belo Horizonte", "MG", 0.10),
    ("Curitiba", "PR", 0.08),
    ("Porto Alegre", "RS", 0.08),
    ("Salvador", "BA", 0.07),
    ("Recife", "PE", 0.06),
    ("Fortaleza", "CE", 0.06),
    ("Brasília", "DF", 0.06),
    ("Goiânia", "GO", 0.05),
    ("Florianópolis", "SC", 0.04),
    ("Manaus", "AM", 0.04),
]

PRODUTOS = {
    "Eletrônicos": [
        ("Fone Bluetooth", 199.90),
        ("Smartwatch", 599.00),
        ("Caixa de Som Portátil", 349.00),
        ("Carregador Turbo", 89.90),
        ("Teclado Mecânico", 429.00),
    ],
    "Casa": [
        ("Jogo de Panelas", 459.00),
        ("Luminária de Mesa", 149.90),
        ("Organizador de Gaveta", 59.90),
        ("Jogo de Cama Casal", 229.00),
    ],
    "Moda": [
        ("Camiseta Básica", 79.90),
        ("Tênis Casual", 349.90),
        ("Mochila Urbana", 189.90),
        ("Jaqueta Corta-Vento", 299.00),
    ],
    "Beleza": [
        ("Perfume 100ml", 259.00),
        ("Kit Skincare", 179.90),
        ("Secador de Cabelo", 219.00),
    ],
    "Esportes": [
        ("Garrafa Térmica", 89.90),
        ("Tapete de Yoga", 129.90),
        ("Par de Halteres", 199.00),
        ("Bicicleta Ergométrica", 1299.00),
    ],
}
PESO_CATEGORIA = {"Eletrônicos": 0.30, "Casa": 0.20, "Moda": 0.25, "Beleza": 0.13, "Esportes": 0.12}

# Mais vendas no fim do ano (Black Friday e Natal) e menos no meio do ano.
PESO_MES = [0.07, 0.06, 0.08, 0.07, 0.08, 0.07, 0.07, 0.08, 0.08, 0.09, 0.12, 0.13]

STATUS_ESCRITAS = {
    "concluido": ["Concluído", "concluido", " CONCLUIDO ", "Concluido ", "Entregue", "entregue"],
    "cancelado": ["Cancelado", "cancelado", "CANCELADO ", "Cancelado pelo cliente"],
    "pendente": ["Pendente", "pendente", "Em processamento"],
}
PESO_STATUS = {"concluido": 0.85, "cancelado": 0.09, "pendente": 0.06}


def gerar() -> pd.DataFrame:
    rng = np.random.default_rng(SEMENTE)

    # Cada cliente mora numa cidade fixa.
    pesos_cidade = np.array([c[2] for c in CIDADES])
    idx_cidade_cliente = rng.choice(len(CIDADES), size=TOTAL_CLIENTES, p=pesos_cidade / pesos_cidade.sum())
    clientes = [f"C{n:04d}" for n in range(1, TOTAL_CLIENTES + 1)]

    categorias = list(PRODUTOS)
    pesos_cat = np.array([PESO_CATEGORIA[c] for c in categorias])
    status_base = list(PESO_STATUS)
    pesos_status = np.array([PESO_STATUS[s] for s in status_base])

    linhas = []
    for n in range(1, TOTAL_PEDIDOS + 1):
        mes = rng.choice(12, p=np.array(PESO_MES) / sum(PESO_MES)) + 1
        dias_no_mes = pd.Period(f"2025-{mes:02d}").days_in_month
        data = pd.Timestamp(2025, mes, int(rng.integers(1, dias_no_mes + 1)))
        # 70% no formato ISO, 30% no formato brasileiro.
        data_txt = data.strftime("%Y-%m-%d") if rng.random() < 0.7 else data.strftime("%d/%m/%Y")

        i_cliente = int(rng.integers(TOTAL_CLIENTES))
        cidade, uf, _ = CIDADES[idx_cidade_cliente[i_cliente]]

        categoria = categorias[rng.choice(len(categorias), p=pesos_cat / pesos_cat.sum())]
        produto, preco = PRODUTOS[categoria][int(rng.integers(len(PRODUTOS[categoria])))]
        quantidade = int(rng.choice([1, 2, 3, 4], p=[0.62, 0.24, 0.10, 0.04]))

        status = status_base[rng.choice(len(status_base), p=pesos_status)]
        status_txt = rng.choice(STATUS_ESCRITAS[status])

        linhas.append(
            {
                "id_pedido": f"P{n:05d}",
                "data_pedido": data_txt,
                "id_cliente": clientes[i_cliente],
                "cidade": cidade,
                "estado": uf,
                "categoria": categoria,
                "produto": produto,
                "quantidade": quantidade,
                "preco_unitario": preco,
                "status": status_txt,
            }
        )

    df = pd.DataFrame(linhas)

    # Duplica algumas linhas inteiras, como acontece em exportações repetidas.
    duplicadas = df.sample(n=DUPLICADAS, random_state=SEMENTE)
    df = pd.concat([df, duplicadas], ignore_index=True)
    return df.sample(frac=1, random_state=SEMENTE).reset_index(drop=True)


if __name__ == "__main__":
    base = gerar()
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    base.to_csv(SAIDA, index=False, encoding="utf-8")
    print(f"Base gerada em {SAIDA} ({len(base)} linhas, {DUPLICADAS} duplicadas).")
