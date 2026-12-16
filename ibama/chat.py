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

# nome: (função que calcula, função que formata, descrição, palavras do modo local)
# No modo local vale a primeira que combinar. Sem nenhuma palavra de valor, a pergunta é de quantidade.
FERRAMENTAS = {
    "taxa_cancelamento": (
        dados.taxa_cancelamento, dados.em_porcentagem,
        "Percentual de autos cancelados sobre todos os autos.",
        ["cancel"],
    ),
    "valor_maximo": (
        dados.valor_maximo, dados.em_reais,
        "Valor da maior multa.",
        ["maior multa", "maiores multas", "multa mais alta", "multas mais altas", "multa mais cara", "valor maximo"],
    ),
    "valor_mediano": (
        dados.valor_mediano, dados.em_reais,
        "Valor mediano das multas: metade fica abaixo dele.",
        ["median", "multa tipica"],
    ),
    "valor_medio": (
        dados.valor_medio, dados.em_reais,
        "Valor médio das multas. Poucas multas muito altas puxam esse número para cima.",
        ["valor medio", "valores medios", "multa media", "media das multas", "media de multa", "valor em media", "media do valor"],
    ),
    "valor_total": (
        dados.valor_total, dados.em_reais,
        "Soma das multas aplicadas. É o valor aplicado, não o valor pago.",
        ["valor", "soma", "dinheiro", "reais", "quanto foi", "quanto em mult", "quanto de mult", "quanto o ibama"],
    ),
    "total_autos": (
        dados.total_autos, dados.em_numero,
        "Quantidade de autos de infração, sem os cancelados.",
        ["auto", "multa", "infrac", "quantos", "quantas", "quantidade", "onde"],
    ),
}

# por: (como aparece na resposta, palavras do modo local)
GRUPOS = {
    "uf": ("estado", r"\b(?:estados?|ufs?|onde)\b"),
    "tipo": ("tipo de infração", r"\b(?:tipos?|temas?|assuntos?|categorias?)\b|\binfracoes (?:sao )?mais\b"),
    "mes": ("mês", r"\b(?:mes|meses|mensal|mensais|evolucao)\b"),
    "municipio": ("município", r"\b(?:municipios?|cidades?)\b"),
}

MESES = ["janeiro", "fevereiro", "marco", "abril", "maio", "junho",
         "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"]
TRIMESTRES = ["primeiro trimestre", "segundo trimestre", "terceiro trimestre", "quarto trimestre"]
ESTADOS = {dados.sem_acento(nome): sigla for sigla, nome in dados.UFS.items()}
COMPARA = r"\b(?:(?:n?os )?(?:dois|2) anos|ambos os anos|por ano|ano a ano|entre os anos|yoy|anual|cresc\w+|aument\w+|subi\w+|diminu\w+|cai\w*|reduz\w+|queda|vari[ao]\w+|mudou|mudaram)\b"
LIGACAO = r"\b(?:em|de|da|do|das|dos|na|no|nas|nos)\s+"

# Palavras que podem vir depois de "em", "de", "na"... sem ser um filtro.
COMUNS = """em de da do das dos na no nas nos a o as os um uma cada todo todos toda todas ano brasil pais
anos trimestre periodo media mediana total valor valores auto autos multa multas infracao infracoes numero
quantidade ranking ordem mesmo mesma dois ambos maior maiores menor menores mais menos cancelamento cancelados taxa ibama base dados""".split()


CAMPOS = ("tipo", "uf", "ano", "mes_inicio", "mes_fim")


def executar(nome, pedido, autos):
    """Roda a ferramenta pelo nome e devolve o resultado já formatado."""
    if nome not in FERRAMENTAS:
        return {"erro": f"A ferramenta {nome} não existe."}
    filtros = {campo: pedido[campo] for campo in CAMPOS if pedido.get(campo)}
    for campo in ("tipo", "uf"):
        valores = filtros.get(campo, [])
        for valor in [valores] if isinstance(valores, str) else valores:
            if valor not in set(autos[campo]):
                return {"erro": f"{valor} não existe na base."}
    por = pedido.get("agrupar_por")
    if por and por not in GRUPOS:
        return {"erro": f"Não sei agrupar por {por}."}
    if pedido.get("comparar_anos"):
        filtros.pop("ano", None)
        return comparar(nome, por, pedido, filtros, autos)

    filtros.setdefault("ano", dados.anos(autos)[1])  # sem ano na pergunta, vale o mais recente
    calcular, formatar = FERRAMENTAS[nome][:2]
    recorte = dados.filtrar(autos, **filtros)
    if not por:
        return {"resultado": formatar(calcular(recorte)), "filtros": filtros}

    grupos = dados.agrupar(recorte, por, calcular)
    if por in ("uf", "tipo") and nome == "total_autos":  # quem não tem nenhum auto também conta, com zero
        pedidos = filtros.get(por) or sorted(autos[por].unique())
        grupos = grupos.reindex([pedidos] if isinstance(pedidos, str) else pedidos, fill_value=0)
    ordem = pedido.get("ordem") or ("tempo" if por == "mes" else "maior")
    if ordem != "tempo":
        grupos = grupos.sort_values(ascending=ordem in ("menor", "caiu"), kind="stable").head(int(pedido.get("quantos") or 5))
    return {
        "resultado": {dados.UFS.get(chave, chave): formatar(valor) for chave, valor in grupos.items()},
        "agrupado_por": GRUPOS[por][0], "ordem": ordem, "filtros": filtros,
    }


def comparar(nome, por, pedido, filtros, autos):
    """O mesmo cálculo nos dois anos, até o mesmo dia, com a variação."""
    calcular, formatar = FERRAMENTAS[nome][:2]
    em_pontos = nome == "taxa_cancelamento"
    antes, depois = dados.anos(autos)
    recorte = dados.mesmo_periodo(dados.filtrar(autos, **filtros), autos["data"].max())
    lados = [dados.filtrar(recorte, ano=ano) for ano in (antes, depois)]
    extra = {"comparacao": f"{antes} e {depois}, até {autos['data'].max():%d/%m}", "filtros": filtros}
    if not por:
        a, b = (calcular(lado) for lado in lados)
        resultado = {str(antes): formatar(a), str(depois): formatar(b), "Variação": dados.variacao(a, b, em_pontos)}
        return {"resultado": resultado, "ordem": "tempo", **extra}

    tabela = pd.concat([dados.agrupar(lado, por, calcular).rename(lambda chave: str(chave).split("/")[0]) for lado in lados], axis=1)
    tabela.columns = ["antes", "depois"]
    if nome in ("total_autos", "valor_total"):
        tabela = tabela.fillna(0)
    tabela = tabela.dropna()
    primeiros = {str(antes): tabela["antes"].idxmax(), str(depois): tabela["depois"].idxmax()} if len(tabela) else {}
    ordem = pedido.get("ordem") or ("tempo" if por == "mes" else "maior")
    if ordem in ("cresceu", "caiu"):  # pela diferença, não pela porcentagem: de 1 para 3 são 200%, mas são só 2 autos
        tabela = tabela.loc[(tabela["depois"] - tabela["antes"]).sort_values(ascending=ordem == "caiu", kind="stable").index]
    elif ordem != "tempo":
        tabela = tabela.sort_values("depois", ascending=ordem == "menor", kind="stable")
    if ordem != "tempo":
        tabela = tabela.head(int(pedido.get("quantos") or 5))
    resultado = {
        dados.UFS.get(linha.Index, linha.Index):
            f"{formatar(linha.depois)} ({antes}: {formatar(linha.antes)}, {dados.variacao(linha.antes, linha.depois, em_pontos)})"
        for linha in tabela.itertuples()
    }
    primeiros = {ano: dados.UFS.get(chave, chave) for ano, chave in primeiros.items()}
    return {"resultado": resultado, "agrupado_por": GRUPOS[por][0], "ordem": ordem, "primeiro_de_cada_ano": primeiros, **extra}


# --------------------------------------------------- modo IA (com a chave)
def descrever_ferramentas():
    """Monta a lista de ferramentas no formato que o modelo entende."""
    parametros = {
        "type": "object",
        "properties": {
            "agrupar_por": {"type": "string", "enum": list(GRUPOS), "description": "Um resultado por estado, tipo de infração, mês ou município. Omita para um número só."},
            "comparar_anos": {"type": "boolean", "description": "true compara os dois anos da base, até o mesmo dia, com a variação."},
            "ordem": {"type": "string", "enum": ["maior", "menor", "cresceu", "caiu", "tempo"], "description": "Ordem do agrupamento. tempo só vale para mes; cresceu e caiu, só com comparar_anos."},
            "quantos": {"type": "integer", "description": "Quantos grupos devolver. Padrão: 5."},
            "tipo": {"type": "array", "items": {"type": "string"}, "description": "Filtra por tipos de infração. Omita para todos."},
            "uf": {"type": "array", "items": {"type": "string"}, "description": "Filtra por estados, pela sigla. Omita para todos."},
            "ano": {"type": "integer", "description": "Ano dos autos. Omita para o mais recente."},
            "mes_inicio": {"type": "integer", "description": "Primeiro mês, de 1 a 12."},
            "mes_fim": {"type": "integer", "description": "Último mês, de 1 a 12."},
        },
    }
    return [
        {"type": "function", "function": {"name": nome, "description": item[2], "parameters": parametros}}
        for nome, item in FERRAMENTAS.items()
    ]


def responder_com_ia(historico, autos, chave):
    instrucoes = (
        "Você responde perguntas sobre autos de infração do IBAMA, em português e em poucas frases. "
        "Nunca calcule nem invente números: use sempre as ferramentas e copie os valores como vieram. "
        "Não interprete causas. Se nenhuma ferramenta responder, diga que não tem esse dado. "
        f"Os dados vão de {autos['data'].min():%Y-%m-%d} a {autos['data'].max():%Y-%m-%d}. "
        f"Tipos de infração: {', '.join(sorted(autos['tipo'].unique()))}."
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
            resultado = executar(nome, filtros, autos)
            consultas.append({"ferramenta": nome, **resultado})
            mensagens.append({
                "role": "tool",
                "tool_call_id": pedido["id"],
                "content": json.dumps(resultado, ensure_ascii=False),
            })

    raise ValueError("O modelo não chegou a uma resposta.")


# -------------------------------------------------- modo local (sem chave)
def tirar(texto, nomes, antes):
    """Procura cada nome no texto. Devolve os encontrados e o texto sem eles."""
    achados = []
    # Do mais longo para o mais curto: "mato grosso do sul" antes de "mato grosso".
    for nome in sorted(nomes, key=len, reverse=True):
        padrao = antes(nome) + re.escape(nome) + r"\b"
        if re.search(padrao, texto):
            if nomes[nome] not in achados:
                achados.append(nomes[nome])
            texto = re.sub(padrao, " ", texto)
    return achados, texto


def entender(pergunta, autos):
    """Separa a pergunta em filtros, agrupamento e ordem. Devolve (pedido, aviso)."""
    pedido, resto = {}, pergunta

    tipos = {dados.sem_acento(tipo): tipo for tipo in autos["tipo"].unique()}
    achados, resto = tirar(resto, tipos, lambda nome: rf"(?:{LIGACAO})?(?:\btipo\s+(?:de\s+)?(?:infracao\s+)?)?\b")
    if achados:
        pedido["tipo"] = achados

    # "para" e as siglas só valem depois de "em", "no", "de"... para não confundir com palavras comuns.
    nomes = ESTADOS | {sigla.lower(): sigla for sigla in dados.UFS} | {"uf_pa": "PA"}
    achados, resto = tirar(
        resto, nomes,
        lambda nome: r"(?:\bestados?\s+)?" + (LIGACAO if nome == "para" or len(nome) == 2 else rf"(?:{LIGACAO})?\b"),
    )
    if achados:
        pedido["uf"] = achados

    # Anos: um filtra, dois comparam. Palavras como "cresceu" também pedem comparação.
    antes, depois = dados.anos(autos)
    resto = re.sub(r"\b(?:n?o )?ano passado\b", f"em {antes}", resto)
    resto = re.sub(r"\b(?:n?este|ness?e|o) ano\b(?! a ano)|\bano atual\b", f"em {depois}", resto)
    citados = sorted({int(ano) for ano in re.findall(r"\b(?:19|20)\d\d\b", resto)})
    if any(ano not in (antes, depois) for ano in citados):
        return pedido, f"Esta base só tem {antes} e {depois}, então não calculei."
    resto = re.sub(rf"(?:{LIGACAO})?\b(?:{antes}|{depois})\b", " ", resto)
    varios = any(len(pedido.get(campo, [])) > 1 for campo in ("uf", "tipo"))
    if len(citados) == 2 or re.search(COMPARA, resto) or (re.search(r"\bcompar", resto) and not varios):
        pedido["comparar_anos"] = True
    elif citados:
        pedido["ano"] = citados[0]

    trimestres = [i for i, nome in enumerate(TRIMESTRES) if nome in resto]
    meses = [i for i, nome in enumerate(MESES) if re.search(rf"\b{nome}\b", resto)]
    if trimestres or meses:  # "de outubro a dezembro" vai do primeiro ao último
        pedido["mes_inicio"] = 3 * trimestres[0] + 1 if trimestres else meses[0] + 1
        pedido["mes_fim"] = 3 * trimestres[-1] + 3 if trimestres else meses[-1] + 1
        # "no mês de março" é filtro; "por mês de janeiro a março" é agrupamento.
        resto = re.sub(LIGACAO + r"(?:mes|meses)\s+(?:de\s+)?(?=" + "|".join(MESES) + ")", " ", resto)
        resto = re.sub(r"\b(?:" + "|".join(TRIMESTRES + MESES) + r")\b", " ", resto)

    grupos = [por for por, (_, palavras) in GRUPOS.items() if re.search(palavras, resto)]
    if len(grupos) > 1:
        return pedido, "Consigo agrupar por um critério de cada vez: estado, tipo, mês ou município. Qual você prefere?"
    if not grupos:  # comparar dois estados ou dois tipos já é agrupar
        grupos = [campo for campo in ("uf", "tipo") if len(pedido.get(campo, [])) > 1][:1]
    if grupos:
        pedido["agrupar_por"] = grupos[0]
        if pedido.get("comparar_anos") and re.search(r"\b(?:cresc|aument|subi)", resto):
            pedido["ordem"] = "cresceu"
        elif pedido.get("comparar_anos") and re.search(r"\b(?:diminu|cai|reduz|queda)", resto):
            pedido["ordem"] = "caiu"
        elif re.search(r"\b(?:menos|menor|menores)\b", resto):
            pedido["ordem"] = "menor"
        elif grupos[0] != "mes" or re.search(r"\b(?:mais|maior|maiores)\b", resto):
            pedido["ordem"] = "maior"
        quantos = re.search(r"\btop\s*(\d{1,2})\b|\b(\d{1,2})\s+(?:\w+\s+)?(?:estados|tipos|meses|municipios|cidades)\b", resto)
        if quantos:
            pedido["quantos"] = int(quantos[1] or quantos[2])
        elif re.search(r"\btod[oa]s\s+(?:os|as)\b", resto):
            pedido["quantos"] = 99

    for palavra in re.findall(LIGACAO + r"(?=(\w+))", resto):
        conhecida = palavra in COMUNS or any(re.search(p, palavra) for _, p in GRUPOS.values())
        if not conhecida:
            # Melhor avisar do que mostrar o total como se fosse a resposta.
            comuns = dados.agrupar(autos, "tipo", dados.total_autos).nlargest(5).index
            return pedido, (
                f"**{palavra}** não é um filtro desta base, então não calculei. Isso não quer dizer que não houve autos "
                f"sobre o assunto. Posso filtrar por estado, mês, trimestre ou tipo de infração: {', '.join(comuns)} e outros."
            )
    return pedido, None


def escolher_ferramenta(pergunta):
    for nome, item in FERRAMENTAS.items():
        if any(palavra in pergunta for palavra in item[3]):
            return nome
    return None


NAO_SEI = (
    "Não entendi a pergunta. Sei contar autos, somar multas, calcular valor médio, mediano e a maior multa, "
    "e a taxa de cancelamento. Tudo pode ser por estado, tipo, mês ou município, em um ano ou comparando os dois. "
    "Por exemplo: *estados com mais autos de Flora em 2025*."
)


ORIGEM = (
    "Os dados são públicos. Um script em Python pediu à camada de dados abertos do IBAMA (PAMGIA) os autos de infração "
    "de 2025 e 2026, só com as colunas necessárias: data, tipo, município, estado, valor e se foi cancelado. "
    "O número do auto serviu só para retirar os repetidos e não foi guardado. "
    "Nome e CPF/CNPJ nem foram baixados."
)


def explicar_motivo(pergunta, autos):
    """A base não explica causas. Se a pergunta cita um estado, mostra a posição dele e do que são os autos."""
    limite = "Os dados mostram quantos autos existem, não o motivo."
    pedido, aviso = entender(pergunta, autos)
    if aviso or len(pedido.get("uf", [])) != 1 or pedido.get("comparar_anos"):
        return f"{limite} Posso mostrar a quantidade por estado, tipo, mês ou município.", []
    uf, ano = pedido["uf"][0], pedido.get("ano", dados.anos(autos)[1])
    recorte = dados.filtrar(autos, tipo=pedido.get("tipo"), ano=ano, mes_inicio=pedido.get("mes_inicio"), mes_fim=pedido.get("mes_fim"))
    grupos = dados.agrupar(recorte, "uf", dados.total_autos)
    total = grupos.get(uf, 0)
    tipo = f" de {', '.join(pedido['tipo'])}" if "tipo" in pedido else ""
    periodo = " no período" if "mes_inicio" in pedido else ""
    texto = (
        f"{dados.UFS[uf]} teve **{dados.em_numero(total)}** autos{tipo} em {ano}{periodo} e ficou em "
        f"**{int((grupos > total).sum()) + 1}º lugar** entre os estados."
    )
    if tipo or not total:
        return f"{texto} {limite}", []

    tipos = dados.agrupar(dados.filtrar(recorte, uf=uf), "tipo", dados.total_autos)
    tipos = tipos.sort_values(ascending=False, kind="stable").head(5)
    partes = [f"{dados.em_numero(n)} ({dados.trocar_separadores(f'{100 * n / total:.1f}')}%)" for n in tipos]
    lista = "\n".join(f"{i}. {nome}: **{parte}**" for i, (nome, parte) in enumerate(zip(tipos.index, partes), 1))
    return (
        f"{texto} Os tipos de infração mais comuns foram:\n\n{lista}\n\n"
        "Isso mostra do que são os autos. O motivo de serem mais ou menos, a base não diz."
    ), [{"ferramenta": "total_autos", "resultado": dict(zip(tipos.index, partes)), "agrupado_por": "tipo de infração", "filtros": {**pedido, "ano": ano}}]


def responder_local(pergunta, autos):
    original = pergunta
    pergunta = re.sub(r"\bpará\b", "uf_pa", pergunta.lower())  # com acento, é o estado; sem, pode ser a palavra "para"
    pergunta = " ".join(re.sub(r"[^\w\s%]", " ", dados.sem_acento(pergunta)).split())

    if re.search(r"\b(?:pag[ao]s?|pagou|pagaram|arrecad\w+|recebid\w+)\b", pergunta):
        return "Esta base mostra as multas aplicadas. Ela não diz quais foram pagas.", []
    if re.search(r"\b(?:quem|nomes?|cpfs?|cnpjs?|infrator(?:es)?|autuad[oa]s?|empresas?|pessoas?)\b", pergunta):
        return "Esta base não tem nome nem CPF/CNPJ. Esses dados existem na fonte, mas ficaram de fora porque as perguntas daqui não precisam deles.", []
    if re.search(r"\bpor ?que\b|\bmotivos?\b|\bcausas?\b", pergunta):
        return explicar_motivo(pergunta, autos)
    if re.search(r"\bde onde (?:vem|vieram|sao|saiu|sairam)\b|\bfontes?\b|\borigem\b|\b(?:baix|colet|extra|consegui)\w*", pergunta):
        return ORIGEM, []
    if re.search(r"%|percent|porcent|proporcao|menor multa|media de autos|autos em media", pergunta) and "cancel" not in pergunta:
        return NAO_SEI, []
    pedido, aviso = entender(pergunta, autos)
    nome = escolher_ferramenta(pergunta) or ("total_autos" if pedido else None)  # "Pesca por estado" já diz o bastante
    if not nome:
        return NAO_SEI, []
    if aviso:  # devolve a palavra como a pessoa escreveu, com acento
        for palavra in re.findall(r"\w+", original):
            aviso = aviso.replace(f"**{dados.sem_acento(palavra)}**", f"**{palavra[0].upper()}{palavra[1:]}**")
        return aviso, []

    saida = executar(nome, pedido, autos)
    if "erro" in saida:
        return saida["erro"], []
    resultado, descricao = saida["resultado"], FERRAMENTAS[nome][2]
    if isinstance(resultado, dict):
        marca = (lambda i: "-") if saida["ordem"] == "tempo" else (lambda i: f"{i}.")
        resultado = "\n".join(f"{marca(i)} {chave}: **{valor}**" for i, (chave, valor) in enumerate(resultado.items(), 1))
        ordem = {
            "maior": ", do maior para o menor", "menor": ", do menor para o maior", "tempo": "",
            "cresceu": ", começando por onde mais aumentou", "caiu": ", começando por onde mais diminuiu",
        }[saida["ordem"]]
        if saida.get("primeiro_de_cada_ano") and re.search(r"\bmesm[oa]s?\b", pergunta):
            (antes, primeiro_antes), (depois, primeiro_depois) = saida["primeiro_de_cada_ano"].items()
            if primeiro_antes == primeiro_depois:
                conclusao = f"Sim, foi o mesmo: **{primeiro_depois}** ficou em primeiro nos dois anos."
            else:
                conclusao = f"Não. Em {antes} foi **{primeiro_antes}** e, em {depois}, **{primeiro_depois}**."
            resultado = f"{conclusao}\n\n{resultado}"
        if "agrupado_por" in saida:
            descricao += f" Por {saida['agrupado_por']}{ordem}."
    else:
        resultado = f"**{resultado}**"
    partes = [*pedido.get("tipo", []), *(dados.UFS[uf] for uf in pedido.get("uf", []))]
    if "mes_inicio" in pedido:
        inicio, fim = (MESES[pedido[campo] - 1].replace("marco", "março") for campo in ("mes_inicio", "mes_fim"))
        partes.append(inicio if inicio == fim else f"{inicio} a {fim}")
    ultimo_dia = autos["data"].max()
    if "comparacao" in saida:
        partes.append(f"{saida['comparacao']} de cada ano")
    else:
        ano = saida["filtros"]["ano"]
        partes.append(f"{ano}, até {ultimo_dia:%d/%m}" if ano == ultimo_dia.year else f"{ano} inteiro" if "mes_inicio" not in pedido else str(ano))
    return f"{resultado}\n\n{descricao}\n\nFiltro: {', '.join(partes)}.", [{"ferramenta": nome, **saida}]


# ----------------------------------------------------------------- entrada
def chave_openrouter():
    chave = os.getenv("OPENROUTER_API_KEY", "").strip()
    return "" if chave == "coloque-sua-chave-aqui" else chave


def responder(historico, autos):
    """Devolve (texto, consultas feitas, modo usado)."""
    if chave_openrouter():
        try:
            return *responder_com_ia(historico, autos, chave_openrouter()), "IA"
        except (requests.RequestException, ValueError, KeyError, IndexError, TypeError, AttributeError):
            # O modelo gratuito falha às vezes: o modo local assume a pergunta.
            return *responder_local(historico[-1]["content"], autos), "local (a IA não respondeu)"
    return *responder_local(historico[-1]["content"], autos), "local"
