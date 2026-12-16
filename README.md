# 🧭 Data Pilot

Painel de vendas em Python que também conversa: você pergunta em português e recebe as métricas que o código calculou.

> **O Python calcula, a IA só explica.** O modelo escolhe qual função chamar, e o número da resposta vem dessa função.

Projeto do desafio Data Pilot da DIO, feito com pandas, Streamlit, Plotly e OpenRouter.

**Também nesta pasta:** [Data Pilot com dados públicos do IBAMA](ibama/README.md), a mesma ideia aplicada a autos de infração ambiental, sem dados pessoais no repositório.

## O que o app faz

- **📊 Painel**: receita total, pedidos, ticket médio, clientes únicos, taxa de cancelamento e receita média por cliente, com receita por mês e os 5 locais que mais vendem. Tem filtro de categoria e de período.
- **💬 Conversa**: perguntas como "qual a receita do quarto trimestre?". Abaixo de cada resposta, o app mostra qual ferramenta foi usada e o que ela devolveu.

![Painel do Data Pilot com a base de exemplo](docs/prints/painel.png)

## A conversa tem dois modos

| Modo | Quando | Quem escolhe a ferramenta |
|---|---|---|
| **IA** | com uma chave do OpenRouter no `.env` | o modelo de linguagem |
| **Local** | sem chave, ou se a IA falhar | palavras-chave na pergunta, sem IA |

Nos dois, quem calcula é o Python, com as mesmas funções do painel. O modo em uso aparece na tela.

![Conversa respondida no modo local, com a ferramenta usada aberta](docs/prints/conversa.png)

*Conversa no modo local: a pergunta aciona a função `receita_total`, e o painel abaixo mostra o que ela devolveu.*

## Como o código está organizado

| Arquivo | O que faz |
|---|---|
| `dados.py` | limpa a planilha e calcula as métricas |
| `chat.py` | descreve as ferramentas e responde às perguntas |
| `app.py` | monta a tela |
| `test_datapilot.py` | confere os números numa planilha pequena |
| `dados_exemplo/` | a base fictícia e o script que a gerou |

O caminho do dado: planilha → `limpar()` → métricas → painel e conversa.

A limpeza converte datas, padroniza o status, remove duplicados e cria a coluna de receita. O arquivo limpo é salvo com `;` como separador e vírgula como decimal, e lido do mesmo jeito.

## De onde vêm os dados

A base [`dados_exemplo/sales.csv`](dados_exemplo/sales.csv) é **fictícia**, criada para este projeto por [`gerar_base.py`](dados_exemplo/gerar_base.py), porque a planilha das aulas não estava disponível. São 2.460 linhas de 2025, com problemas colocados de propósito: 60 linhas duplicadas, datas em dois formatos e status escrito de vários jeitos.

Também dá para enviar outra planilha (CSV ou XLSX) pela barra lateral. Ela precisa ter uma coluna de **data** e uma de **preço ou valor**. Se faltar cliente ou status, as métricas que dependem deles aparecem como "não disponível". Os nomes de coluna aceitos estão na lista `NOMES`, em `dados.py`. Os valores são sempre mostrados em R$, sem conversão de moeda.

## Como rodar

```bash
git clone https://github.com/thaynapfreire/data-pilot.git
cd data-pilot
python -m venv .venv
.venv\Scripts\activate          # Windows
source .venv/bin/activate       # macOS e Linux
pip install -r requirements.txt
streamlit run app.py
```

Abra `http://localhost:8501`. O app já começa com a base de exemplo e a conversa em modo local.

### Ligar a IA (opcional)

1. Crie uma chave em [openrouter.ai/keys](https://openrouter.ai/keys).
2. Copie `.env.example` para `.env` e cole a chave em `OPENROUTER_API_KEY`.
3. Atualize a página.

O `.env` está no `.gitignore`: cada pessoa usa a própria chave. O app também só aceita acesso do próprio computador (`.streamlit/config.toml`).

### Testes

```bash
python -m pytest
```

## Ferramentas que o modelo pode chamar

Todas aceitam `categoria`, `data_inicio` e `data_fim`.

| Ferramenta | Pergunta que responde |
|---|---|
| `receita_total` | Quanto faturamos? |
| `total_pedidos` | Quantos pedidos tivemos? |
| `ticket_medio` | Qual o valor médio por pedido? |
| `clientes_unicos` | Quantos clientes compraram? |
| `taxa_cancelamento` | Quanto foi cancelado? |
| `receita_por_cliente` | Quanto cada cliente gasta em média? |
| `receita_por_mes` | Qual foi o melhor mês? |
| `top_locais` | Onde mais vendemos? |

## Melhorias que fiz

1. **Métrica nova:** receita média por cliente, no painel e na conversa.
2. **Gráfico novo:** os 5 locais que mais vendem.
3. **Filtro de período** nas perguntas, como "receita do quarto trimestre".
4. **Modo local**, para o app funcionar sem chave e quando o modelo gratuito falha.

## Limitações

- O modo IA foi testado com respostas simuladas do OpenRouter (veja `test_datapilot.py`), ainda não com um modelo real.
- O modo local só entende perguntas com as palavras que ele conhece, e filtra apenas por categoria, mês e trimestre (do ano mais recente da base). Se a pergunta cita algo fora disso, como uma categoria que não existe, ele avisa em vez de calcular.
- O modelo gratuito tem limite de uso e varia de velocidade. Ao trocar de modelo, confira no OpenRouter se ele aceita chamada de ferramentas.
