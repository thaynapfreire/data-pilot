# 🧭 Data Pilot

Painel de vendas em Python que também conversa: você pergunta em português, e um agente de IA responde com as métricas que o código calculou.

> **A regra que segura tudo: o Python calcula, a IA só explica.**
> O modelo de linguagem nunca faz conta. Ele só escolhe qual função chamar, e a resposta usa o número que a função devolveu. Por isso dá para usar um modelo gratuito sem que ele invente valores.

Projeto feito no desafio Data Pilot da DIO, sem framework de agentes: limpeza com pandas, métricas em funções Python, painel em Streamlit + Plotly e chat ligado a um modelo pelo OpenRouter com *tool calling*.

## O que o app faz

O app tem dois menus:

- **📊 Painel**: receita total, pedidos concluídos, ticket médio, clientes únicos, taxa de cancelamento e receita média por cliente, com gráfico de receita por mês e ranking das 5 cidades que mais vendem. Tudo filtrável por categoria e período.
- **💬 Conversa**: perguntas em linguagem natural ("qual foi a receita de Eletrônicos no quarto trimestre?"). O modelo escolhe a ferramenta, o Python executa e o app mostra, abaixo de cada resposta, quais ferramentas foram chamadas, com quais argumentos e o que devolveram.

## De onde vêm os dados

Você envia a sua planilha de vendas (CSV ou Excel) pela barra lateral. O app reconhece sozinho colunas com nomes comuns (`pedido`, `order_id`, `data`, `situação`, `preço`, `qtd`...) e, se não reconhecer, você indica qual coluna é qual em **Colunas do arquivo**.

| Campo | Obrigatório | Exemplos de nome aceitos |
|---|---|---|
| ID do pedido | sim | `id_pedido`, `pedido`, `order_id` |
| Data do pedido | sim | `data_pedido`, `data`, `order_date` (aceita `2025-03-14` e `14/03/2025`) |
| ID do cliente | sim | `id_cliente`, `cliente`, `customer_id` |
| Status | sim | `status`, `situacao` |
| Preço unitário | sim | `preco_unitario`, `preco`, `price` (aceita `99.90`, `99,90`, `R$ 1.234,56`) |
| Quantidade | não (padrão 1) | `quantidade`, `qtd`, `quantity` |
| Categoria | não | `categoria`, `category` |
| Cidade | não | `cidade`, `city` |

**Base de exemplo.** Como a planilha usada nas aulas não estava disponível para download, o repositório traz uma base fictícia em [`dados_exemplo/sales.csv`](dados_exemplo/sales.csv): 2.460 linhas de pedidos de uma loja on-line em 2025, com 5 categorias e 12 cidades. Ela é "suja" de propósito, como uma planilha real: status escrito de vários jeitos (`Concluído`, ` concluido `, `Entregue`...), datas em dois formatos e 60 linhas duplicadas. Foi gerada por [`scripts/gerar_base_exemplo.py`](scripts/gerar_base_exemplo.py), com semente fixa (rodar de novo gera o mesmo arquivo).

## Como o código está organizado

O app é montado em camadas, cada uma num arquivo:

```
data-pilot/
├── app.py                        # Streamlit: upload, painel e conversa
├── datapilot/
│   ├── limpeza.py                # 1. lê o arquivo, padroniza colunas, limpa e salva
│   ├── metricas.py               # 2. uma função por pergunta de negócio
│   ├── ferramentas.py            # 3. descrição das ferramentas + executor por nome
│   └── agente.py                 # 4. laço de chat com o OpenRouter
├── dados_exemplo/sales.csv       # base fictícia para testar
├── scripts/gerar_base_exemplo.py # gera a base fictícia
├── tests/test_datapilot.py       # testes de limpeza, métricas, ferramentas e agente
├── requirements.txt
└── .env.example
```

1. **Limpeza** (`limpeza.py`): converte datas, padroniza o status em `concluido` / `cancelado` / `pendente`, converte números no formato brasileiro, remove duplicados e cria a coluna `receita = quantidade × preço unitário`. O arquivo limpo é salvo com `;` como separador e vírgula como decimal, e lido de volta do mesmo jeito.
2. **Métricas** (`metricas.py`): receita, pedidos, ticket médio e clientes contam só pedidos concluídos. A taxa de cancelamento é cancelados ÷ todos os pedidos.
3. **Painel** (`app.py`): cards com `st.metric` e gráficos Plotly.
4. **Ferramentas e agente** (`ferramentas.py`, `agente.py`): cada função é descrita com nome, descrição e parâmetros; o modelo recebe a lista, pede uma ferramenta pelo nome, o Python executa e devolve o resultado para o modelo escrever a resposta.

## Como instalar e rodar

Precisa de Python 3.11 ou mais novo.

```bash
git clone <link-do-seu-repositorio>
cd data-pilot
python -m venv .venv
```

Ative o ambiente virtual:

```bash
# Windows (PowerShell)
.venv\Scripts\Activate.ps1
# macOS / Linux
source .venv/bin/activate
```

Instale as dependências:

```bash
pip install -r requirements.txt
```

### Configurar o `.env`

1. Crie uma conta em [openrouter.ai](https://openrouter.ai) e gere uma chave em **Keys**.
2. Copie o arquivo de exemplo:
   ```bash
   cp .env.example .env        # macOS / Linux
   copy .env.example .env      # Windows
   ```
3. Abra o `.env` e cole a sua chave:
   ```
   OPENROUTER_API_KEY=sk-or-...
   OPENROUTER_MODEL=openrouter/free
   ```

O `.env` está no `.gitignore` e nunca vai para o repositório. O painel funciona sem chave; só a conversa precisa dela.

**Cada pessoa usa a própria chave.** Quem clonar o projeto precisa criar o próprio `.env` com uma chave do OpenRouter. Além disso, o arquivo `.streamlit/config.toml` faz o app aceitar acesso só do próprio computador (`localhost`), para que ninguém na mesma rede Wi-Fi use o chat com a sua chave.

### Rodar o app

O app é Streamlit, então roda com `streamlit run`, e não como um script Python comum:

```bash
streamlit run app.py
```

Abra `http://localhost:8501`, envie a sua planilha ou clique em **Usar a base de exemplo**.

### Rodar os testes

```bash
python -m pytest
```

Os testes conferem a limpeza numa base pequena com resultado conhecido, que as métricas batem com o cálculo direto no pandas, que cada ferramenta devolve o mesmo número do card do painel e que o agente executa a ferramenta que o modelo pede (com o OpenRouter simulado, sem gastar chamadas).

## Ferramentas que o modelo pode chamar

Todas aceitam os filtros opcionais `categoria`, `data_inicio` e `data_fim` (formato `AAAA-MM-DD`), menos `listar_categorias`.

| Ferramenta | Responde a | Parâmetros extras |
|---|---|---|
| `resumo_vendas` | "Como estão as vendas?" (todas as métricas juntas) | |
| `receita_total` | "Quanto faturamos?" | |
| `total_pedidos` | "Quantos pedidos tivemos?" | |
| `ticket_medio` | "Qual o valor médio por pedido?" | |
| `clientes_unicos` | "Quantos clientes compraram?" | |
| `taxa_cancelamento` | "Quanto cancelou?" | |
| `receita_media_por_cliente` | "Quanto cada cliente gasta em média?" | |
| `receita_por_mes` | "Qual foi o melhor mês?" | |
| `top_cidades` | "Onde mais vendemos?" | `n` (padrão 5) |
| `listar_categorias` | "Que categorias existem?" | |

Se o modelo pedir uma categoria que não existe ou uma data inválida, a ferramenta devolve um erro em texto com as opções válidas, e o modelo pode tentar de novo.

## Melhorias que escolhi

Das quatro ideias do desafio, fiz todas:

1. **Métrica nova: receita média por cliente.** Receita total ÷ clientes únicos. Aparece como card no painel e como a ferramenta `receita_media_por_cliente`. A descrição da ferramenta explica a diferença para o ticket médio (por pedido), para o modelo não confundir as duas.
2. **Gráfico novo: as 5 cidades que mais vendem**, ao lado da receita mensal, e a ferramenta `top_cidades` com o parâmetro `n`.
3. **Intenção nova com parâmetro de período.** Todas as ferramentas aceitam `data_inicio` e `data_fim`, então perguntas como "receita do quarto trimestre" ou "pedidos em novembro" funcionam. O prompt de sistema informa ao modelo o intervalo de datas da base para ele montar o período.
4. **Portfólio:** este README, testes automatizados e uma base de exemplo para qualquer pessoa rodar o projeto.

Além disso, o app aceita o upload de qualquer planilha de vendas, com reconhecimento automático das colunas.

## Números de referência (base de exemplo)

Para conferir se o chat bate com o painel:

| Filtro | Receita total | Pedidos | Ticket médio | Clientes | Cancelamento | Receita média/cliente |
|---|---|---|---|---|---|---|
| Todas as categorias | R$ 902.723,00 | 2.064 | R$ 437,37 | 380 | 8,42% | R$ 2.375,59 |
| Moda | R$ 187.898,70 | 524 | R$ 358,59 | 282 | 9,66% | R$ 666,31 |

Receita de out a dez de 2025: R$ 310.573,00. Cidade que mais vende: São Paulo (R$ 224.666,20).

## Prints

<!--
Para adicionar os prints:
1. Crie a pasta docs/prints e salve nela as imagens painel.png e conversa.png.
2. Apague esta linha de comentário e as de abertura e fechamento, deixando:

![Painel do Data Pilot](docs/prints/painel.png)
![Conversa respondida pelo Data Pilot](docs/prints/conversa.png)
-->

## Limitações

- O modelo gratuito (`openrouter/free`) tem limite de uso e varia de velocidade; às vezes uma resposta falha. O app mostra o erro e deixa perguntar de novo.
- Se trocar de modelo no `.env`, confira no OpenRouter se ele suporta chamada de ferramentas (*tool calling*).
- Cada linha da planilha é tratada como um item; pedidos com vários itens são contados uma vez (pelo ID do pedido) em pedidos e ticket médio.
