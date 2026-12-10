"""Data Pilot: painel de vendas que conversa.

Rode com:  streamlit run app.py
"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st
from dotenv import load_dotenv

from datapilot import agente
from datapilot import limpeza as lp
from datapilot import metricas as m

RAIZ = Path(__file__).resolve().parent
EXEMPLO = RAIZ / "dados_exemplo" / "sales.csv"
LIMPO = RAIZ / "data" / "processed" / "vendas_limpas.csv"
COR = "#257de0"
NAO_TENHO = "— não tenho essa coluna —"

# override=True relê o .env a cada interação: salvou a chave, é só atualizar a página.
load_dotenv(RAIZ / ".env", override=True)
st.set_page_config(page_title="Data Pilot", page_icon="🧭", layout="wide")


# ---------------------------------------------------------------- dados
@st.cache_data(show_spinner=False)
def ler_bruto(conteudo: bytes, nome: str) -> pd.DataFrame:
    return lp.ler_arquivo(conteudo, nome)


@st.cache_data(show_spinner="Limpando os dados...")
def preparar(conteudo: bytes, nome: str, mapeamento: tuple) -> tuple[pd.DataFrame, dict]:
    """Lê, padroniza, limpa, salva com ';' e vírgula decimal e lê de volta do mesmo jeito."""
    bruto = lp.ler_arquivo(conteudo, nome)
    padronizado = lp.aplicar_mapeamento(bruto, dict(mapeamento))
    limpo, relatorio = lp.limpar(padronizado)
    lp.salvar_limpo(limpo, LIMPO)
    return lp.ler_limpo(LIMPO), relatorio


def csv_limpo(df: pd.DataFrame) -> bytes:
    return df.to_csv(sep=";", decimal=",", index=False, date_format="%Y-%m-%d").encode("utf-8")


# ---------------------------------------------------------------- barra lateral
with st.sidebar:
    st.title("🧭 Data Pilot")
    st.caption("O Python calcula, a IA só explica.")
    menu = st.radio("Menu", ["📊 Painel", "💬 Conversa"], label_visibility="collapsed")
    st.divider()
    st.subheader("Dados")
    arquivo = st.file_uploader("Envie sua planilha de vendas", type=["csv", "xlsx", "xls"])
    if arquivo is None and EXEMPLO.exists():
        if st.button("Usar a base de exemplo", width="stretch"):
            st.session_state["usar_exemplo"] = True

if arquivo is not None:
    conteudo, nome = arquivo.getvalue(), arquivo.name
elif st.session_state.get("usar_exemplo") and EXEMPLO.exists():
    conteudo, nome = EXEMPLO.read_bytes(), EXEMPLO.name
else:
    st.title("🧭 Data Pilot")
    st.write(
        "Envie uma planilha de vendas (CSV ou Excel) na barra lateral. O Data Pilot limpa os dados, "
        "monta o painel e responde perguntas em português usando as métricas calculadas aqui."
    )
    st.markdown(
        "**Colunas esperadas** (os nomes podem variar, você ajusta depois):\n"
        "- obrigatórias: ID do pedido, data do pedido, ID do cliente, status, preço unitário;\n"
        "- opcionais: quantidade (padrão 1), categoria, cidade."
    )
    st.info("Para testar sem dados próprios, envie o arquivo `dados_exemplo/sales.csv` ou clique em **Usar a base de exemplo**.")
    st.stop()

# ---------------------------------------------------------------- mapeamento de colunas
try:
    bruto = ler_bruto(conteudo, nome)
except Exception as erro:  # arquivo corrompido, formato estranho...
    st.error(f"Não consegui ler o arquivo {nome}: {erro}")
    st.stop()

sugestao = lp.sugerir_mapeamento(list(bruto.columns))
faltam = [c for c in lp.OBRIGATORIOS if not sugestao[c]]
with st.sidebar.expander("Colunas do arquivo", expanded=bool(faltam)):
    opcoes = [NAO_TENHO] + list(bruto.columns)
    mapeamento = {}
    for campo in lp.CAMPOS:
        rotulo = lp.ROTULOS[campo] + ("" if campo in lp.OBRIGATORIOS else " (opcional)")
        escolha = st.selectbox(rotulo, opcoes, index=opcoes.index(sugestao[campo]) if sugestao[campo] else 0, key=f"map_{campo}")
        mapeamento[campo] = None if escolha == NAO_TENHO else escolha

faltam = [lp.ROTULOS[c] for c in lp.OBRIGATORIOS if not mapeamento[c]]
if faltam:
    st.warning("Indique na barra lateral, em **Colunas do arquivo**, qual coluna corresponde a: " + ", ".join(faltam) + ".")
    st.dataframe(bruto.head(10), width="stretch")
    st.stop()

try:
    df, relatorio = preparar(conteudo, nome, tuple(sorted(mapeamento.items(), key=lambda kv: kv[0])))
except Exception as erro:
    st.error(f"Não consegui limpar os dados: {erro}")
    st.stop()

if df.empty:
    st.error("Depois da limpeza não sobrou nenhuma linha válida. Confira as colunas de data e preço.")
    st.stop()

with st.sidebar:
    st.caption(f"📄 {nome} · {m.formatar_numero(len(df))} linhas limpas")
    st.download_button("Baixar dados limpos (CSV ;)", csv_limpo(df), "vendas_limpas.csv", "text/csv", width="stretch")

# Se os dados mudarem, a conversa recomeça (os números antigos não valem mais).
chave_dados = hashlib.md5(conteudo + repr(sorted(mapeamento.items())).encode()).hexdigest()
if st.session_state.get("chave_dados") != chave_dados:
    st.session_state["chave_dados"] = chave_dados
    st.session_state["mensagens"] = []


# ---------------------------------------------------------------- painel
MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]


def mes_em_portugues(mes: str) -> str:
    """'2025-03' -> 'mar/25'."""
    ano, numero = mes.split("-")
    return f"{MESES[int(numero) - 1]}/{ano[2:]}"


def grafico_barras(dados: pd.DataFrame, x: str, y: str, horizontal: bool = False):
    dados = dados.assign(rotulo=dados["receita"].map(m.formatar_brl))
    fig = px.bar(dados, x=y if horizontal else x, y=x if horizontal else y, orientation="h" if horizontal else "v", custom_data=["rotulo"])
    fig.update_traces(marker_color=COR, hovertemplate="%{" + ("y" if horizontal else "x") + "}<br>%{customdata[0]}<extra></extra>")
    fig.update_layout(
        separators=",.",
        margin=dict(l=0, r=0, t=10, b=0),
        height=340,
        xaxis_title=None,
        yaxis_title=None,
        bargap=0.25,
        hoverlabel=dict(font_size=13),
    )
    eixo_valor = fig.update_xaxes if horizontal else fig.update_yaxes
    eixo_valor(tickprefix="R$ ", tickformat=",.0f", gridcolor="rgba(128,128,128,0.15)")
    if horizontal:
        fig.update_yaxes(autorange="reversed")
    return fig


def tela_painel() -> None:
    st.title("📊 Painel de vendas")

    inicio, fim = df["data_pedido"].min().date(), df["data_pedido"].max().date()
    col_cat, col_periodo = st.columns([1, 2])
    categorias = ["Todas"] + sorted(df["categoria"].unique())
    categoria = col_cat.selectbox("Categoria", categorias)
    periodo = col_periodo.date_input("Período", (inicio, fim), min_value=inicio, max_value=fim, format="DD/MM/YYYY")
    data_inicio, data_fim = (periodo if isinstance(periodo, tuple) and len(periodo) == 2 else (inicio, fim))

    filtrado = m.filtrar(df, categoria, data_inicio, data_fim)
    r = m.resumo(filtrado)

    c1, c2, c3 = st.columns(3)
    c1.metric("Receita total", m.formatar_brl(r["receita_total"]))
    c2.metric("Pedidos concluídos", m.formatar_numero(r["pedidos"]))
    c3.metric("Ticket médio", m.formatar_brl(r["ticket_medio"]))
    c4, c5, c6 = st.columns(3)
    c4.metric("Clientes únicos", m.formatar_numero(r["clientes_unicos"]))
    c5.metric("Taxa de cancelamento", f"{r['taxa_cancelamento_pct']:.2f}%".replace(".", ","))
    c6.metric("Receita média por cliente", m.formatar_brl(r["receita_media_por_cliente"]), help="Melhoria: receita total ÷ clientes únicos")

    mensal = m.receita_por_mes(filtrado)
    cidades = m.top_cidades(filtrado, 5)

    g1, g2 = st.columns([3, 2])
    with g1:
        st.subheader("Receita por mês")
        if mensal.empty:
            st.info("Sem pedidos concluídos nesse filtro.")
        else:
            st.plotly_chart(grafico_barras(mensal.assign(mes=mensal["mes"].map(mes_em_portugues)), "mes", "receita"), width="stretch")
    with g2:
        st.subheader("Top 5 cidades por receita")
        if cidades.empty:
            st.info("Sem pedidos concluídos nesse filtro.")
        else:
            st.plotly_chart(grafico_barras(cidades, "cidade", "receita", horizontal=True), width="stretch")

    with st.expander("Ver os números em tabela"):
        t1, t2 = st.columns(2)
        t1.dataframe(mensal.assign(receita=mensal["receita"].map(m.formatar_brl)), hide_index=True, width="stretch")
        t2.dataframe(cidades.assign(receita=cidades["receita"].map(m.formatar_brl)), hide_index=True, width="stretch")

    with st.expander("Qualidade dos dados (o que a limpeza fez)"):
        st.write(
            f"- Linhas recebidas: **{relatorio['linhas_recebidas']}**\n"
            f"- Linhas com data ou preço inválido removidas: **{relatorio['linhas_invalidas_removidas']}**\n"
            f"- Duplicadas removidas: **{relatorio['duplicadas_removidas']}**\n"
            f"- Linhas finais: **{relatorio['linhas_finais']}**\n"
            f"- Status padronizados: {relatorio['status']}"
        )
        st.dataframe(df.head(50), hide_index=True, width="stretch")


# ---------------------------------------------------------------- conversa
SUGESTOES = [
    "Como estão as vendas no geral?",
    "Qual foi a receita de Eletrônicos?",
    "Qual o melhor mês em receita?",
    "Quais as 3 cidades que mais vendem?",
    "Quanto cada cliente gasta em média?",
    "Qual a receita do quarto trimestre de 2025?",
]


def mostrar_chamadas(chamadas: list[dict]) -> None:
    if not chamadas:
        return
    with st.expander(f"🔧 Ferramentas usadas ({len(chamadas)})"):
        for chamada in chamadas:
            st.markdown(f"**{chamada['ferramenta']}** · argumentos: `{chamada['argumentos']}`")
            st.json(chamada["resultado"], expanded=False)


def tela_conversa() -> None:
    st.title("💬 Converse com os dados")
    modelo = os.getenv("OPENROUTER_MODEL") or agente.MODELO_PADRAO
    chave = os.getenv("OPENROUTER_API_KEY", "").strip()
    if not chave or chave == "coloque-sua-chave-aqui":
        st.warning(
            "Falta a chave do OpenRouter. Copie `.env.example` para `.env`, coloque sua chave em "
            "`OPENROUTER_API_KEY`, salve o arquivo e atualize esta página."
        )
        st.stop()
    st.caption(f"Modelo: `{modelo}` · as respostas usam só as ferramentas de métricas, os mesmos números do painel.")

    mensagens = st.session_state.setdefault("mensagens", [])
    for msg in mensagens:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            mostrar_chamadas(msg.get("chamadas", []))

    pergunta = None
    if not mensagens:
        st.write("Experimente perguntar:")
        colunas = st.columns(3)
        for i, sugestao_txt in enumerate(SUGESTOES):
            if colunas[i % 3].button(sugestao_txt, width="stretch"):
                pergunta = sugestao_txt

    pergunta = st.chat_input("Pergunte sobre as vendas...") or pergunta
    if not pergunta:
        return

    mensagens.append({"role": "user", "content": pergunta})
    with st.chat_message("user"):
        st.markdown(pergunta)

    with st.chat_message("assistant"):
        with st.spinner("Consultando as métricas..."):
            historico = [{"role": msg["role"], "content": msg["content"]} for msg in mensagens]
            try:
                resposta = agente.responder(historico, df)
            except agente.ErroDoModelo as erro:
                mensagens.pop()  # deixa o usuário perguntar de novo
                st.error(str(erro))
                return
        st.markdown(resposta.texto)
        mostrar_chamadas(resposta.chamadas)
        if resposta.modelo:
            st.caption(f"Respondido por `{resposta.modelo}`")
    mensagens.append({"role": "assistant", "content": resposta.texto, "chamadas": resposta.chamadas})


if menu == "📊 Painel":
    tela_painel()
else:
    tela_conversa()
