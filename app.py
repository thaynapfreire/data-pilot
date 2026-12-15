"""Data Pilot: a tela. Rode com: streamlit run app.py"""

from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st
from dotenv import load_dotenv

import chat
import dados

PASTA = Path(__file__).parent
EXEMPLO = PASTA / "dados_exemplo" / "sales.csv"
PERGUNTAS = [
    "Qual foi a receita total?",
    "Qual a receita do quarto trimestre?",
    "Qual o ticket médio de Moda?",
    "Quais cidades mais vendem?",
    "Quanto cada cliente gasta em média?",
    "Qual a taxa de cancelamento?",
]

load_dotenv(override=True)
st.set_page_config(page_title="Data Pilot", page_icon="🧭", layout="wide")


@st.cache_data(show_spinner="Lendo e limpando a planilha...")
def carregar(arquivo, nome):
    if nome.endswith(".xlsx"):
        planilha = pd.read_excel(arquivo)
    else:
        planilha = pd.read_csv(arquivo, sep=None, engine="python")  # descobre o separador
    vendas = dados.limpar(planilha)
    return dados.salvar_e_reler(vendas), len(planilha)


def grafico(serie, deitado=False):
    tabela = serie.reset_index()
    tabela.columns = ["nome", "receita"]
    tabela["valor"] = tabela["receita"].map(dados.em_reais)
    if deitado:
        figura = px.bar(tabela, x="receita", y="nome", orientation="h", custom_data=["valor"])
        figura.update_yaxes(autorange="reversed", type="category")
    else:
        figura = px.bar(tabela, x="nome", y="receita", custom_data=["valor"])
        figura.update_xaxes(type="category")
    figura.update_traces(marker_color="#257de0", hovertemplate="%{customdata[0]}<extra></extra>")
    figura.update_layout(separators=",.", xaxis_title=None, yaxis_title=None, height=320, margin_t=10)
    eixo = figura.update_xaxes if deitado else figura.update_yaxes
    eixo(tickprefix="R$ ", tickformat=",.0f", nticks=5)
    st.plotly_chart(figura, width="stretch")


def tela_painel(vendas, linhas_recebidas):
    st.title("📊 Painel de vendas")

    coluna1, coluna2 = st.columns(2)
    categoria = coluna1.selectbox("Categoria", ["Todas"] + sorted(vendas["categoria"].unique()))
    inicio, fim = vendas["data"].min().date(), vendas["data"].max().date()
    periodo = coluna2.date_input("Período", (inicio, fim), min_value=inicio, max_value=fim, format="DD/MM/YYYY")
    if len(periodo) == 2:  # enquanto a pessoa escolhe, vem só a primeira data
        inicio, fim = periodo
    filtro = dados.filtrar(vendas, None if categoria == "Todas" else categoria, inicio, fim)

    cards = st.columns(3) + st.columns(3)
    cards[0].metric("Receita total", dados.em_reais(dados.receita_total(filtro)))
    cards[1].metric("Pedidos", dados.em_numero(dados.total_pedidos(filtro)))
    cards[2].metric("Ticket médio", dados.em_reais(dados.ticket_medio(filtro)))
    cards[3].metric("Clientes únicos", dados.em_numero(dados.clientes_unicos(filtro)))
    cards[4].metric("Taxa de cancelamento", dados.em_porcentagem(dados.taxa_cancelamento(filtro)))
    cards[5].metric("Receita média por cliente", dados.em_reais(dados.receita_por_cliente(filtro)))

    esquerda, direita = st.columns([3, 2])
    with esquerda:
        st.subheader("Receita por mês")
        grafico(dados.receita_por_mes(filtro))
    with direita:
        st.subheader("Top 5 locais")
        grafico(dados.top_locais(filtro), deitado=True)

    with st.expander("Ver os dados limpos"):
        st.write(f"Linhas recebidas: {linhas_recebidas}. Depois da limpeza: {len(vendas)}.")
        st.dataframe(filtro.head(100), hide_index=True)


def mostrar_mensagem(mensagem):
    with st.chat_message(mensagem["role"]):
        st.markdown(mensagem["content"].replace("$", "\\$"))  # sem isso, R$ vira fórmula
        if mensagem.get("consultas"):
            with st.expander(f"🔧 Ferramenta usada · modo {mensagem['modo']}"):
                st.json(mensagem["consultas"])


def tela_conversa(vendas):
    st.title("💬 Converse com os dados")
    if chat.chave_openrouter():
        st.caption("Modo IA: o modelo escolhe a ferramenta e o Python calcula.")
    else:
        st.caption("Modo local, sem IA: palavras-chave escolhem a ferramenta e o Python calcula.")

    clicada = None
    colunas = st.columns(3)
    for i, pergunta in enumerate(PERGUNTAS):
        if colunas[i % 3].button(pergunta, width="stretch"):
            clicada = pergunta

    mensagens = st.session_state.mensagens
    for mensagem in mensagens:
        mostrar_mensagem(mensagem)

    pergunta = st.chat_input("Pergunte sobre as vendas...") or clicada
    if pergunta:
        mensagens.append({"role": "user", "content": pergunta})
        mostrar_mensagem(mensagens[-1])
        with st.spinner("Consultando..."):
            historico = [{"role": m["role"], "content": m["content"]} for m in mensagens]
            texto, consultas, modo = chat.responder(historico, vendas)
        mensagens.append({"role": "assistant", "content": texto, "consultas": consultas, "modo": modo})
        mostrar_mensagem(mensagens[-1])


# ------------------------------------------------------------ a página em si
with st.sidebar:
    st.title("🧭 Data Pilot")
    st.caption("O Python calcula, a IA só explica.")
    menu = st.radio("Menu", ["📊 Painel", "💬 Conversa"])
    enviado = st.file_uploader("Usar outra planilha (opcional)", type=["csv", "xlsx"])
    nome = enviado.name if enviado else EXEMPLO.name
    st.caption(f"Dados em uso: {nome}")

try:
    vendas, linhas_recebidas = carregar(enviado or EXEMPLO, nome)
except ValueError as erro:
    st.error(f"Não consegui usar a planilha {nome}. {erro}")
    st.stop()

# Trocou a planilha, a conversa recomeça.
if st.session_state.get("planilha") != nome:
    st.session_state.planilha = nome
    st.session_state.mensagens = []

if menu == "📊 Painel":
    tela_painel(vendas, linhas_recebidas)
else:
    tela_conversa(vendas)
