# 📊 Nomes do Brasil

Web app em **Python + Streamlit** que consulta a **API de Nomes do IBGE** (dados do Censo 2010) e mostra a popularidade de nomes próprios no Brasil.

🔗 **App publicado:** _cole aqui o link da Streamlit Community Cloud_

## Funcionalidades

| Aba | O que faz |
|---|---|
| 🔎 Consultar nome | Total de pessoas com o nome no Brasil, década de maior popularidade, gráfico de linhas por década, gráfico de barras por estado (frequência absoluta ou por 100 mil habitantes) e participação de cada região |
| ⚖️ Comparar nomes | Compara de 2 a 5 nomes: gráfico de linhas por década, gráfico de barras com o total de cada nome e tabela |
| 🏆 Ranking | Nomes mais populares com filtros de década, sexo e estado |

Tratamento de erros: nome inválido, nome não encontrado (a API devolve uma lista vazia), falha de conexão, tempo esgotado, erro HTTP e JSON inválido.

## Endpoints utilizados

Base: `https://servicodados.ibge.gov.br/api`

| Endpoint | Uso no app |
|---|---|
| `GET /v2/censos/nomes/{nome}` | Frequência do nome por década de nascimento. O total nacional é a soma das décadas. |
| `GET /v2/censos/nomes/{nome}?groupBy=UF` | Frequência, população e proporção (por 100 mil hab.) em cada estado |
| `GET /v2/censos/nomes/ranking?decada=&sexo=&localidade=` | Ranking dos nomes mais frequentes. O valor de `decada` é o ano final do período: `decada=1940` devolve os nascidos de 1930 a 1939. |
| `GET /v1/localidades/estados` | Converte o código do estado (ex.: `35`) em sigla, nome e região |

Exemplo de resposta de `/v2/censos/nomes/joao`:

```json
[{"nome": "JOAO", "localidade": "BR",
  "res": [{"periodo": "1930[", "frequencia": 60155},
          {"periodo": "[1930,1940[", "frequencia": 141772}, "..."]}]
```

`"1930["` significa "nascidos antes de 1930" e `"[1930,1940["` significa "de 1930 até antes de 1940".

## Como o código está organizado (`app.py`)

1. **Comunicação com a API:** `requisitar_json()` faz o `requests.get`, converte a resposta de JSON e transforma as falhas em `ErroAPI` com uma mensagem amigável. As funções `buscar_*()` chamam cada endpoint e usam `st.cache_data` para não repetir a mesma requisição.
2. **Tratamento dos dados:** as funções `montar_tabela_*()` convertem o JSON em DataFrames do pandas. `validar_nome()` confere o texto digitado e `formatar_periodo()` deixa o rótulo da década legível.
3. **Gráficos:** as funções `grafico_*()` montam os gráficos com Plotly Express.
4. **Telas:** `tela_consulta()`, `tela_comparacao()`, `tela_ranking()` e `main()`.

## Como rodar localmente

```bash
pip install -r requirements.txt
streamlit run app.py
```

## Publicação na Streamlit Community Cloud

1. Envie o código para o GitHub.
2. Em [share.streamlit.io](https://share.streamlit.io), clique em **Create app**, escolha o repositório e informe `nomes-ibge/app.py` como arquivo principal.
3. Clique em **Deploy**. Este app não precisa de chave de API.
