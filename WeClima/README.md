# 🌤️ WeClima

Web app em **Python + Streamlit** que consulta a **API da OpenWeather** e mostra o clima atual e a previsão do tempo de qualquer cidade.

🔗 **App publicado:** _cole aqui o link da Streamlit Community Cloud_

## Funcionalidades

| Aba | O que faz |
|---|---|
| 🔎 Consultar cidade | Temperatura atual em °C, descrição e ícone do clima, sensação térmica, umidade, vento (km/h e direção) e pressão. Também mostra cards com a previsão dos próximos dias e um gráfico da variação de temperatura com a chance de chuva. |
| ⚖️ Comparar cidades | Clima atual de duas cidades lado a lado, tabela com as diferenças e gráfico com a temperatura prevista das duas |

Tratamento de erros: cidade não encontrada (404), API Key inválida ou ainda não ativada (401), limite de consultas (429), falha de conexão, tempo esgotado e resposta em formato inválido.

## Endpoints utilizados

Base: `https://api.openweathermap.org/data/2.5`. Todos usam os parâmetros `q={cidade}`, `appid={chave}`, `units=metric` (°C) e `lang=pt_br`.

| Endpoint | Uso no app |
|---|---|
| `GET /weather` | Clima atual: `main.temp`, `main.feels_like`, `main.humidity`, `main.pressure`, `wind.speed`, `weather[0].description` e `weather[0].icon` |
| `GET /forecast` | Previsão de 5 dias em intervalos de 3 horas (lista `list`, 40 itens). O app usa esses dados no gráfico e no resumo diário com mínima e máxima. |
| `https://openweathermap.org/img/wn/{icone}@2x.png` | Imagem do ícone do clima |

## Segurança da API Key

A chave **não fica no código**. A função `obter_chave_api()` procura a chave primeiro em `st.secrets["OPENWEATHER_API_KEY"]` e, se não encontrar, na variável de ambiente `OPENWEATHER_API_KEY`. O arquivo `.streamlit/secrets.toml` está no `.gitignore`, então não vai para o GitHub.

## Como o código está organizado (`app.py`)

1. **Chave e comunicação com a API:** `obter_chave_api()` lê a chave e `requisitar_json()` faz o `requests.get`, verifica o código HTTP e converte a resposta de JSON. `buscar_clima_atual()` e `buscar_previsao()` guardam as respostas em cache por 10 minutos.
2. **Tratamento dos dados:** `tratar_clima_atual()`, `tratar_previsao()` e `resumo_diario()` convertem o JSON em dicionários e DataFrames. `horario_local()` ajusta os horários ao fuso da cidade.
3. **Gráficos:** `grafico_temperatura()` (Plotly com dois eixos) e `grafico_comparacao()`.
4. **Telas:** `tela_consulta()`, `tela_comparacao()` e `main()`.

## Como rodar localmente

1. Crie uma conta gratuita em [openweathermap.org](https://openweathermap.org) e copie a sua chave em **My API keys**. Uma chave nova pode levar até 2 horas para ativar.
2. Copie `.streamlit/secrets.toml.example` para `.streamlit/secrets.toml` e cole a chave nele.
3. Rode:

```bash
pip install -r requirements.txt
streamlit run app.py
```

## Publicação na Streamlit Community Cloud

1. Envie o código para o GitHub. O `secrets.toml` não vai junto.
2. Em [share.streamlit.io](https://share.streamlit.io), clique em **Create app**, escolha o repositório e informe `WeClima/app.py` como arquivo principal.
3. Em **Advanced settings → Secrets**, cole a linha `OPENWEATHER_API_KEY = "sua_chave"`.
4. Clique em **Deploy**.
