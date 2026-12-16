"""Data Pilot com dados públicos do IBAMA. Rode com: streamlit run app.py"""

import datetime as dt
import json
from functools import partial
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st
from dotenv import load_dotenv

import chat
import dados

PASTA = Path(__file__).parent
BASE = PASTA / "dados_publicos"
MAPA = PASTA / "dados_publicos" / "estados.json"
PERGUNTAS = [
    "Compare 2025 e 2026",
    "Estados com mais autos de Flora",
    "Tipos mais comuns no Pará",
    "Estados onde mais cresceu",
    "Taxa de cancelamento por tipo",
    "De onde vêm os dados?",
]

# Onde escrever o nome de cada estado no mapa: (longitude, latitude).
NO_ESTADO = {
    "AM": (-64.5, -4.6), "RR": (-61.3, 2.0), "PA": (-53.0, -4.6),
    "MT": (-54.9, -12.8), "MS": (-54.8, -20.5), "TO": (-48.3, -10.2), "GO": (-49.8, -16.0), "MA": (-45.3, -5.2),
    "PI": (-42.8, -7.6), "BA": (-41.8, -12.4), "MG": (-44.8, -18.5), "PR": (-51.6, -24.6),
    "RS": (-53.4, -29.7),
}
# Estados onde o nome não cabe: ele vai para o lado, fora do mapa.
FORA = {
    "AC": (-74.0, -12.6), "RO": (-74.0, -14.8),
    "AP": (-49.6, 2.6), "CE": (-39.6, -1.9), "RN": (-34.8, -5.4), "PB": (-34.5, -7.0), "PE": (-34.6, -8.5),
    "AL": (-35.3, -10.0), "SE": (-36.5, -11.5), "ES": (-39.3, -19.8), "RJ": (-41.2, -23.1), "SP": (-45.6, -25.0), "SC": (-48.2, -27.3),
    "DF": (-38.0, -16.0),
}

load_dotenv(PASTA / ".env", override=True)
st.set_page_config(page_title="Data Pilot IBAMA", page_icon="🧭", layout="wide")


@st.cache_data(show_spinner="Lendo a base...")
def carregar(pasta):
    return dados.ler(pasta)


@st.cache_data
def carregar_mapa(arquivo):
    return json.loads(Path(arquivo).read_text(encoding="utf-8"))


def mapa_de_estados(serie, anterior, ano, escolhido=None, **opcoes):
    """Pinta todos os estados pelo ano atual: quanto mais autos, mais escuro."""
    contorno = carregar_mapa(MAPA)
    nomes = {estado["id"]: estado["properties"]["nome"] for estado in contorno["features"]}
    tabela = serie.reindex(nomes, fill_value=0).rename_axis("uf").reset_index(name="autos")
    tabela["nome"] = tabela["uf"].map(nomes)
    tabela["valor"] = tabela["autos"].map(dados.em_numero)
    tabela["antes"] = anterior.reindex(nomes, fill_value=0).to_numpy()
    tabela["valor_antes"] = tabela["antes"].map(dados.em_numero)
    tabela["variacao"] = [dados.variacao(linha.antes, linha.autos) for linha in tabela.itertuples()]

    figura = px.choropleth(
        tabela, geojson=contorno, locations="uf", color="autos", custom_data=["nome", "valor", "valor_antes", "variacao"],
        color_continuous_scale=["#e3eefb", "#8dbdf0", "#257de0", "#12498f", "#08244d"],
        range_color=[0, max(tabela["autos"].max(), 1)],
    )
    figura.update_traces(
        marker_line_color="#ffffff", marker_line_width=0.8,
        marker_opacity=[1 if escolhido in (None, uf) else 0.35 for uf in tabela["uf"]],
        hovertemplate=(
            f"<b>%{{customdata[0]}}</b><br>{ano}: %{{customdata[1]}}<br>{ano - 1}: %{{customdata[2]}}"
            "<br>Variação: %{customdata[3]}<extra></extra>"
        ),
    )
    # Ranking escrito no mapa, para ler sem passar o mouse: os 5 primeiros e o último.
    ranking = list(enumerate(tabela.sort_values("autos", ascending=False, kind="stable").itertuples(), 1))
    escritos = [(posicao, estado) for posicao, estado in ranking[:5] if estado.autos > 0]
    if ranking[-1][1].autos < ranking[-2][1].autos:  # com empate em último, não há um só para mostrar
        escritos.append(ranking[-1])
    if escolhido:
        escritos = [(posicao, estado) for posicao, estado in ranking if estado.uf == escolhido]
    for posicao, estado in escritos:
        fora = estado.uf in FORA
        longitude, latitude = FORA[estado.uf] if fora else NO_ESTADO[estado.uf]
        fonte = {"size": 13}
        nome = estado.nome.replace("Distrito ", "Distrito<br>")
        nome = nome if fora else nome.replace(" do ", "<br>do ")
        if not fora:  # letra branca no estado escuro, letra escura no estado claro
            escuro = estado.autos >= 0.4 * tabela["autos"].max()
            fonte["color"] = "#ffffff" if escuro else "#08244d"
            fonte["shadow"] = f"0 0 3px {'#08244d' if escuro else '#ffffff'}"
        figura.add_scattergeo(
            lon=[longitude], lat=[latitude], mode="text", hoverinfo="skip", showlegend=False,
            text=f"<b>{posicao}. {nome}</b>{' ' if fora else '<br>'}{estado.valor}",
            textposition="middle right" if fora else "middle center", textfont=fonte,
        )
    figura.update_geos(
        visible=False, projection_type="mercator", bgcolor="rgba(0,0,0,0)",
        lonaxis_range=[-74.5, -26], lataxis_range=[-34, 5.5],  # sobra espaço no mar para os nomes
    )
    figura.update_layout(
        height=520, margin=dict(l=0, r=0, t=10, b=0), separators=",.",
        coloraxis_colorbar=dict(title="Autos", thickness=12, len=0.35, x=0.02, y=0.22, tickformat=",.0f", nticks=4),
    )
    # Sem zoom na roda do mouse: rolar a página em cima do mapa mudava o zoom sem querer.
    st.plotly_chart(figura, width="stretch", config={"scrollZoom": False}, **opcoes)


def grafico(anterior, atual, ano, deitado=False, destaque=None, **opcoes):
    """Barras dos dois anos, lado a lado. anterior e atual têm os mesmos nomes, na mesma ordem."""
    tabela = pd.concat([
        pd.DataFrame({"nome": serie.index, "autos": serie.to_numpy(), "ano": str(rotulo)})
        for rotulo, serie in ((ano - 1, anterior), (ano, atual))
    ])
    tabela["valor"] = tabela["autos"].map(dados.em_numero)
    lado = {"x": "autos", "y": "nome", "orientation": "h"} if deitado else {"x": "nome", "y": "autos"}
    figura = px.bar(
        tabela, **lado, color="ano", text="valor", barmode="group",
        color_discrete_map={str(ano - 1): "#8dbdf0", str(ano): "#257de0"},
    )
    figura.for_each_trace(lambda barras: barras.update(
        marker_opacity=[1 if destaque in (None, nome) else 0.3 for nome in (barras.y if deitado else barras.x)],
        hovertemplate=f"{barras.name}: %{{text}} autos<extra></extra>",
        textposition="outside", textfont_size=11, textangle=0, cliponaxis=False,
    ))
    figura.update_layout(
        xaxis_title=None, yaxis_title=None, height=340, margin=dict(t=40, b=10), bargap=0.15,
        legend=dict(title=None, orientation="h", x=0, y=1.02, yanchor="bottom", traceorder="normal"),
    )
    # O número já está em cada barra: a escala sai, e sobra espaço para ele na ponta.
    maior = tabela["autos"].max() if len(tabela) else 0
    folga = 1.35 if deitado else 1.12
    escala, nomes = (figura.update_xaxes, figura.update_yaxes) if deitado else (figura.update_yaxes, figura.update_xaxes)
    escala(visible=False, range=[0, max(maior * folga, 1)])
    nomes(type="category", **({"autorange": "reversed"} if deitado else {}))
    st.plotly_chart(figura, width="stretch", **opcoes)


def clicar(grafico_clicado, campo, filtro):
    """Clicar em uma barra ou em um estado filtra o painel por ele. Clicar de novo no mesmo volta para todos."""
    estado = st.session_state
    pontos = [ponto[campo] for ponto in estado[f"{grafico_clicado}_{estado.cliques}"].selection.points if campo in ponto]
    if pontos:
        estado[filtro] = "Todos" if pontos[0] == estado[filtro] else pontos[0]
        estado.cliques += 1  # gráficos novos a cada clique, sem a seleção anterior


def tela_painel(autos):
    antes, ano = dados.anos(autos)
    ultimo_dia = autos["data"].max()
    st.title(":blue[:material/bar_chart:] Autos de infração do IBAMA")

    st.session_state.setdefault("cliques", 0)
    coluna1, coluna2, coluna3 = st.columns(3)
    tipo = coluna1.selectbox("Tipo de infração", ["Todos"] + sorted(autos["tipo"].unique()), key="tipo")
    uf = coluna2.selectbox("Estado", ["Todos"] + sorted(autos["uf"].unique()), format_func=lambda uf: dados.UFS.get(uf, uf), key="uf")
    inicio, fim = coluna3.select_slider("Meses", dados.MESES, value=("Jan", "Dez"))

    # Os dois anos até o mesmo dia. O gráfico de tipos mostra todos os tipos e o mapa mostra todos os estados,
    # mesmo com um escolhido, para dar para comparar e trocar.
    so_tipo, so_uf = None if tipo == "Todos" else tipo, None if uf == "Todos" else uf
    periodo = dados.filtrar(
        dados.mesmo_periodo(autos, ultimo_dia),
        mes_inicio=dados.MESES.index(inicio) + 1, mes_fim=dados.MESES.index(fim) + 1,
    )
    todos_os_tipos, todos_os_estados = dados.filtrar(periodo, uf=so_uf), dados.filtrar(periodo, tipo=so_tipo)
    filtro = dados.filtrar(periodo, tipo=so_tipo, uf=so_uf)
    onde = f": {dados.UFS[so_uf]}" if so_uf else ""
    filtro_antes, filtro_ano = dados.filtrar(filtro, ano=antes), dados.filtrar(filtro, ano=ano)

    cards = st.columns(4)
    for card, nome, medida, formato in (
        (cards[0], f"Autos em {ano}", dados.total_autos, dados.em_numero),
        (cards[1], "Multas aplicadas", dados.valor_total, dados.em_reais_curto),
        (cards[2], "Valor médio", dados.valor_medio, dados.em_reais_curto),
        (cards[3], "Taxa de cancelamento", dados.taxa_cancelamento, dados.em_porcentagem),
    ):
        valor_antes, valor = medida(filtro_antes), medida(filtro_ano)
        mudou = dados.variacao(valor_antes, valor, em_pontos=medida is dados.taxa_cancelamento)
        # Cinza de propósito: mais ou menos autos não é bom nem ruim por si só.
        card.metric(nome, formato(valor), f"{mudou} sobre {antes}", delta_color="off")
        card.caption(f"{antes}: {formato(valor_antes)}")
    st.caption(
        f"{antes} e {ano} comparados até {ultimo_dia:%d/%m}, último dia completo da base. "
        "Autos cancelados só entram na taxa de cancelamento."
    )

    st.subheader(f"Autos por mês{onde}")
    meses = dados.MESES[dados.MESES.index(inicio):dados.MESES.index(fim) + 1]
    por_mes = [
        dados.agrupar(lado, "mes", dados.total_autos).rename(lambda mes: mes[:3]).reindex(meses, fill_value=0)
        for lado in (filtro_antes, filtro_ano)
    ]
    grafico(*por_mes, ano)

    esquerda, direita = st.columns([5, 4])
    with esquerda:
        st.subheader(f"Autos por estado em {ano}" + ("" if tipo == "Todos" else f": {tipo}"))
        mapa_de_estados(
            *(dados.agrupar(dados.filtrar(todos_os_estados, ano=a), "uf", dados.total_autos) for a in (ano, antes)), ano,
            escolhido=so_uf, key=f"mapa_{st.session_state.cliques}", on_select=partial(clicar, "mapa", "location", "uf"),
            selection_mode="points",
        )
        st.caption("Clique em um estado para ver o painel só dele. Clique de novo para voltar.")
    with direita:
        st.subheader(f"5 tipos mais comuns{onde}")
        tipos_antes, tipos_ano = (
            dados.agrupar(dados.filtrar(todos_os_tipos, ano=a), "tipo", dados.total_autos) for a in (antes, ano)
        )
        mostrados = list(tipos_ano.sort_values(ascending=False).index[:5])
        if tipo != "Todos" and tipo not in mostrados:  # escolhido no filtro, fora dos 5 primeiros
            mostrados.append(tipo)
        grafico(
            tipos_antes.reindex(mostrados, fill_value=0), tipos_ano.reindex(mostrados, fill_value=0), ano,
            deitado=True, destaque=so_tipo,
            key=f"tipos_{st.session_state.cliques}", on_select=partial(clicar, "tipos", "y", "tipo"), selection_mode="points",
        )
        st.caption("Clique em um tipo para ver o painel só dele. Clique de novo para voltar.")


def mostrar_mensagem(mensagem):
    with st.chat_message(mensagem["role"]):
        st.markdown(mensagem["content"].replace("$", "\\$"))  # sem isso, R$ vira fórmula
        if mensagem.get("consultas"):
            with st.expander(f":material/build: Ferramenta usada · modo {mensagem['modo']}"):
                st.json(mensagem["consultas"])


def tela_conversa(autos):
    st.title(":blue[:material/forum:] Converse com os dados")
    if chat.chave_openrouter():
        st.caption("Modo IA: o modelo escolhe a ferramenta e o Python calcula.")
    else:
        st.caption("Modo local, sem IA: palavras-chave escolhem a ferramenta e o Python calcula.")

    clicada = None
    colunas = st.columns(3)
    for i, pergunta in enumerate(PERGUNTAS):
        if colunas[i % 3].button(pergunta, width="stretch"):
            clicada = pergunta

    mensagens = st.session_state.setdefault("mensagens", [])
    for mensagem in mensagens:
        mostrar_mensagem(mensagem)

    pergunta = st.chat_input("Pergunte sobre os autos de infração...") or clicada
    if pergunta:
        mensagens.append({"role": "user", "content": pergunta})
        mostrar_mensagem(mensagens[-1])
        with st.spinner("Consultando..."):
            historico = [{"role": m["role"], "content": m["content"]} for m in mensagens]
            texto, consultas, modo = chat.responder(historico, autos)
        mensagens.append({"role": "assistant", "content": texto, "consultas": consultas, "modo": modo})
        mostrar_mensagem(mensagens[-1])


# ------------------------------------------------------------ a página em si
arquivos = sorted(BASE.glob("autos_*.csv"))
if not arquivos:
    st.info("Falta baixar a base. No terminal, rode `python dados_publicos/baixar_base.py` e atualize esta página.")
    st.stop()
baixada_em = dt.date.fromtimestamp(max(arquivo.stat().st_mtime for arquivo in arquivos))

with st.sidebar:
    st.title(":blue[:material/explore:] Data Pilot")
    st.caption("O Python calcula, a IA só explica.")
    menu = st.radio("Menu", ["Painel", "Conversa"])
    st.caption(
        "Fonte: autos de infração de 2025 e 2026, camada pública de dados abertos do IBAMA (PAMGIA), "
        f"baixada em {baixada_em:%d/%m/%Y}. Sem nome, CPF/CNPJ ou localização exata."
    )
    st.caption("Projeto de estudo, sem vínculo com o IBAMA.")

autos = carregar(BASE)
if menu == "Painel":
    tela_painel(autos)
else:
    tela_conversa(autos)
