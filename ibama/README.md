# 🧭 Data Pilot com dados públicos do IBAMA

Painel e conversa sobre os autos de infração ambiental de 2025 e 2026, comparando os dois anos. É o [Data Pilot](../README.md) aplicado a uma base pública real.

> **O Python calcula, a IA só explica.** O número de cada resposta vem de uma função testada.

Projeto de estudo, **sem vínculo com o IBAMA**. Os números não são estatística oficial.

![Painel com os autos de infração por mês, por estado e por tipo](docs/painel.png)

## O que dá para fazer

- **Painel**: quantidade de autos, multas aplicadas, valor médio e taxa de cancelamento, com mapa, meses e tipos de infração. Clicar em um estado ou em um tipo filtra o painel.
- **Conversa**: perguntas em português, como "estados com mais autos de Flora" ou "compare 2025 e 2026". Funciona em modo local, sem IA. Com uma chave do OpenRouter, um modelo escolhe a ferramenta.

## Privacidade e LGPD

A fonte é pública, mas tem dados pessoais, como nome e CPF/CNPJ de quem foi autuado. Dado pessoal público continua protegido pela LGPD. Por isso:

| Cuidado | Como foi feito |
|---|---|
| **Só o necessário** (art. 6º, III) | O script pede 8 das colunas da fonte. Nome, CPF/CNPJ, descrição, endereço e coordenadas nem são baixados. |
| **Número do auto** | Serve só para retirar repetidos, na memória, e não é salvo. Com ele daria para chegar à pessoa autuada. |
| **Base fora do repositório** | Mesmo sem nome, data + município + tipo + valor costumam apontar para um auto só, que poderia ser cruzado com a fonte. Então o GitHub tem o script, e não as linhas. |
| **Respostas agregadas** | O app mostra contagens, somas e médias. Se alguém pergunta quem foi multado, ele responde que não tem esse dado. |

Com um filtro bem estreito, um grupo pode ter um auto só. Não use os resultados para tentar identificar pessoas.

No modo IA, a pergunta e o resultado calculado são enviados ao OpenRouter. As linhas da base, não. Não escreva dados pessoais na conversa.

## De onde vêm os dados

| Dado | Fonte |
|---|---|
| Autos de infração | [camada pública de dados abertos do IBAMA (PAMGIA)](https://pamgia.ibama.gov.br/server/rest/services/app_dadosabertos/adm_auto_infracao_p/MapServer) |
| Contorno dos estados | [API de malhas do IBGE](https://servicodados.ibge.gov.br/api/docs/malhas?versao=3) |
| Nomes dos municípios | [API de localidades do IBGE](https://servicodados.ibge.gov.br/api/docs/localidades) |

O tratamento tem três passos:

1. **Repetidos**: fica uma linha por auto, de preferência a não cancelada.
2. **Municípios**: a mesma cidade aparece escrita de dois jeitos ("Trairão" e "TRAIRAO"). A lista do IBGE é a referência para juntar as duas.
3. **Comparação justa**: os dois anos são cortados no mesmo dia, e o último dia sai, porque podia estar incompleto.

## Como rodar

```bash
git clone https://github.com/thaynapfreire/data-pilot.git
cd data-pilot
python -m venv .venv
.venv\Scripts\activate          # Windows
source .venv/bin/activate       # macOS e Linux
pip install -r requirements.txt
cd ibama
python dados_publicos/baixar_base.py
streamlit run app.py
```

A base baixada fica só no seu computador. Como o IBAMA atualiza a fonte, seus números podem ser diferentes dos da imagem, feita com a base de 15/12/2026.

Para ligar a IA, copie o `.env.example` da pasta principal para `ibama/.env` e coloque a sua chave.

Para rodar os testes, dentro da pasta `ibama`:

```bash
python -m pytest
```

## Limites

- A base mostra multas **aplicadas**. Ela não diz quais foram pagas.
- Ela mostra quantos autos existem, não o motivo. Mais autos pode ser mais infração ou mais fiscalização.
- O modo IA ainda não foi testado com um modelo real.
- O modo local só entende as palavras que conhece. Quando não entende um filtro, avisa em vez de calcular.

Feito com vibe coding: defini as perguntas, testei e corrigi a direção, e a IA (Claude) escreveu o código.
