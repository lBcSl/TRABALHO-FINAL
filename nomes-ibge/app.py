"""
Nomes do Brasil — Web App de análise da popularidade de nomes.

Consome a API de Nomes do IBGE (Censo 2010) para mostrar:
- a frequência nacional de um nome;
- a distribuição do nome por décadas de nascimento;
- a distribuição do nome por estado e por região;
- a comparação entre vários nomes;
- o ranking dos nomes mais populares por década, sexo e estado.
"""

import re

import pandas as pd
import plotly.express as px
import requests
import streamlit as st

# ---------------------------------------------------------------------------
# Configurações gerais
# ---------------------------------------------------------------------------
URL_NOMES = "https://servicodados.ibge.gov.br/api/v2/censos/nomes"
URL_ESTADOS = "https://servicodados.ibge.gov.br/api/v1/localidades/estados"
TEMPO_LIMITE = 15  # segundos de espera máxima por resposta da API

# Valores aceitos pelo parâmetro "decada" do endpoint de ranking.
# Atenção: o valor indica o ANO FINAL do período — decada=1940 devolve os
# nascidos entre 1930 e 1939, e decada=1930 devolve os nascidos antes de 1930.
DECADAS_RANKING = [1930, 1940, 1950, 1960, 1970, 1980, 1990, 2000, 2010]

# Ordem cronológica dos rótulos de década usados nos gráficos e tabelas
ORDEM_DECADAS = ["Até 1930"] + [f"{ano}s" for ano in range(1930, 2010, 10)]

st.set_page_config(page_title="Nomes do Brasil", page_icon="📊", layout="wide")


class ErroAPI(Exception):
    """Erro com mensagem amigável para ser exibida ao usuário."""


# ---------------------------------------------------------------------------
# Comunicação com a API (requisições HTTP + JSON)
# ---------------------------------------------------------------------------
def requisitar_json(url, params=None):
    """Faz uma requisição GET e devolve o corpo já convertido de JSON.

    Converte as falhas técnicas (sem internet, demora, erro HTTP, JSON
    inválido) em ErroAPI, com uma mensagem que o usuário entende.
    """
    try:
        resposta = requests.get(url, params=params, timeout=TEMPO_LIMITE)
        resposta.raise_for_status()
        return resposta.json()
    except requests.exceptions.ConnectionError:
        raise ErroAPI("Não foi possível conectar à API do IBGE. Verifique sua conexão com a internet.")
    except requests.exceptions.Timeout:
        raise ErroAPI("A API do IBGE demorou demais para responder. Tente novamente em instantes.")
    except requests.exceptions.HTTPError as erro:
        raise ErroAPI(f"A API do IBGE retornou um erro (código {erro.response.status_code}).")
    except ValueError:
        raise ErroAPI("A API do IBGE retornou uma resposta em formato inválido.")


@st.cache_data(ttl=3600, show_spinner=False)
def buscar_frequencia_por_decada(nome):
    """GET /nomes/{nome} → frequência do nome em cada década de nascimento."""
    return requisitar_json(f"{URL_NOMES}/{nome}")


@st.cache_data(ttl=3600, show_spinner=False)
def buscar_frequencia_por_uf(nome):
    """GET /nomes/{nome}?groupBy=UF → frequência e proporção em cada estado."""
    return requisitar_json(f"{URL_NOMES}/{nome}", params={"groupBy": "UF"})


@st.cache_data(ttl=3600, show_spinner=False)
def buscar_ranking(decada=None, sexo=None, localidade=None):
    """GET /nomes/ranking → os nomes mais frequentes, com filtros opcionais."""
    params = {"decada": decada, "sexo": sexo, "localidade": localidade}
    params = {chave: valor for chave, valor in params.items() if valor}  # remove filtros vazios
    return requisitar_json(f"{URL_NOMES}/ranking", params=params)


@st.cache_data(ttl=86400, show_spinner=False)
def buscar_estados():
    """GET /localidades/estados → tabela com código, sigla, nome e região de cada UF."""
    dados = requisitar_json(URL_ESTADOS)
    estados = pd.DataFrame(
        {
            "codigo": str(uf["id"]),
            "UF": uf["sigla"],
            "Estado": uf["nome"],
            "Região": uf["regiao"]["nome"],
        }
        for uf in dados
    )
    return estados.sort_values("Estado").reset_index(drop=True)


# ---------------------------------------------------------------------------
# Tratamento dos dados recebidos
# ---------------------------------------------------------------------------
def validar_nome(texto):
    """Confere se o texto é um único nome próprio (apenas letras).

    A API de Nomes trabalha com prenomes isolados, por isso nomes compostos
    ou com números são recusados antes de chamar a API.
    """
    nome = texto.strip()
    if not nome:
        return None, "Digite um nome para pesquisar."
    if not re.fullmatch(r"[A-Za-zÀ-ÖØ-öø-ÿ]+", nome):
        return None, "Digite apenas um nome, sem espaços, números ou símbolos (ex.: Maria)."
    return nome, None


def formatar_periodo(periodo):
    """Transforma o período da API em um rótulo legível.

    A API usa a notação de intervalos: "1930[" significa "antes de 1930" e
    "[1950,1960[" significa "de 1950 até antes de 1960".
    """
    if periodo.startswith("["):
        inicio = periodo.strip("[").split(",")[0]
        return f"{inicio}s"
    return f"Até {periodo.strip('[')}"


def rotulo_decada_ranking(decada):
    """Rótulo do filtro de década do ranking (decada=1940 → "1930s")."""
    if decada is None:
        return "Todas"
    if decada == 1930:
        return "Até 1930"
    return f"{decada - 10}s"


def montar_tabela_decadas(dados):
    """Converte o JSON de décadas em DataFrame (colunas Década e Frequência)."""
    if not dados:
        return pd.DataFrame(columns=["Década", "Frequência"])
    linhas = [
        {"Década": formatar_periodo(item["periodo"]), "Frequência": item["frequencia"]}
        for item in dados[0]["res"]
    ]
    return pd.DataFrame(linhas)


def montar_tabela_ufs(dados, estados):
    """Converte o JSON agrupado por UF e junta com nome e região de cada estado.

    A "proporção" da API indica quantas pessoas têm o nome a cada 100 mil
    habitantes do estado, o que permite comparar estados de tamanhos diferentes.
    """
    linhas = []
    for item in dados:
        for registro in item["res"]:
            linhas.append(
                {
                    "codigo": str(item["localidade"]),
                    "Frequência": registro["frequencia"],
                    "Por 100 mil hab.": registro["proporcao"],
                }
            )
    if not linhas:
        return pd.DataFrame()
    tabela = pd.DataFrame(linhas).merge(estados, on="codigo", how="left")
    return tabela.drop(columns="codigo").sort_values("Frequência", ascending=False)


def montar_tabela_regioes(tabela_ufs):
    """Soma a frequência dos estados de cada região."""
    return (
        tabela_ufs.groupby("Região", as_index=False)["Frequência"]
        .sum()
        .sort_values("Frequência", ascending=False)
    )


def montar_tabela_ranking(dados):
    """Converte o JSON do ranking em DataFrame."""
    if not dados or not dados[0]["res"]:
        return pd.DataFrame()
    tabela = pd.DataFrame(dados[0]["res"])
    tabela = tabela.rename(columns={"ranking": "Posição", "nome": "Nome", "frequencia": "Frequência"})
    tabela["Nome"] = tabela["Nome"].str.title()
    return tabela[["Posição", "Nome", "Frequência"]]


def formatar_numero(valor):
    """Formata números no padrão brasileiro (1.234.567)."""
    return f"{valor:,.0f}".replace(",", ".")


# ---------------------------------------------------------------------------
# Gráficos (Plotly)
# ---------------------------------------------------------------------------
def grafico_decadas(tabela, nome):
    """Gráfico de linhas com a frequência do nome em cada década."""
    figura = px.line(
        tabela, x="Década", y="Frequência", markers=True,
        title=f"Nascimentos com o nome {nome} por década",
    )
    figura.update_layout(yaxis_tickformat=",d", separators=",.")
    return figura


def grafico_ufs(tabela, coluna):
    """Gráfico de barras com os estados ordenados pela coluna escolhida."""
    tabela = tabela.sort_values(coluna, ascending=True)
    figura = px.bar(
        tabela, x=coluna, y="UF", orientation="h", color="Região",
        hover_data={"Estado": True}, height=650,
        title=f"{coluna} por estado",
    )
    figura.update_layout(yaxis_title=None, separators=",.")
    return figura


def grafico_regioes(tabela):
    """Gráfico de pizza com a participação de cada região."""
    figura = px.pie(tabela, names="Região", values="Frequência", hole=0.45, title="Participação por região")
    figura.update_traces(textinfo="percent+label")
    return figura


def grafico_comparacao(tabela):
    """Gráfico de linhas com uma linha por nome comparado."""
    figura = px.line(
        tabela, x="Década", y="Frequência", color="Nome", markers=True,
        title="Comparação da frequência por década",
        # Garante a ordem cronológica mesmo se um nome não tiver alguma década
        category_orders={"Década": ORDEM_DECADAS},
    )
    figura.update_layout(yaxis_tickformat=",d", separators=",.")
    return figura


def grafico_ranking(tabela):
    """Gráfico de barras horizontais com os nomes do ranking."""
    figura = px.bar(
        tabela.sort_values("Frequência"), x="Frequência", y="Nome",
        orientation="h", height=600, title="Nomes mais frequentes",
    )
    figura.update_layout(yaxis_title=None, separators=",.")
    return figura


# ---------------------------------------------------------------------------
# Telas da aplicação
# ---------------------------------------------------------------------------
def tela_consulta():
    """Aba 1: pesquisa de um nome com dados nacionais, por década e por estado."""
    with st.form("form_consulta"):
        texto = st.text_input("Nome", placeholder="Ex.: Maria")
        enviado = st.form_submit_button("Pesquisar", type="primary")

    # Guarda a pesquisa na sessão: assim o resultado continua na tela quando
    # o usuário mexe em outro controle (o Streamlit reexecuta o script todo).
    if enviado:
        st.session_state["pesquisa_nome"] = texto
    texto = st.session_state.get("pesquisa_nome")
    if texto is None:
        st.info("Digite um nome e clique em **Pesquisar**.")
        return

    nome, erro = validar_nome(texto)
    if erro:
        st.warning(erro)
        return

    try:
        with st.spinner("Consultando a API do IBGE..."):
            dados_decadas = buscar_frequencia_por_decada(nome)
            dados_ufs = buscar_frequencia_por_uf(nome)
            estados = buscar_estados()
    except ErroAPI as erro:
        st.error(erro)
        return

    tabela_decadas = montar_tabela_decadas(dados_decadas)
    if tabela_decadas.empty:
        st.warning(f"O nome **{nome}** não foi encontrado na base do IBGE.")
        st.caption("A base só inclui nomes com pelo menos 20 ocorrências em um município, conforme o Censo 2010.")
        return

    nome_formatado = nome.title()
    total = int(tabela_decadas["Frequência"].sum())
    pico = tabela_decadas.loc[tabela_decadas["Frequência"].idxmax()]
    tabela_ufs = montar_tabela_ufs(dados_ufs, estados)

    # Indicadores principais
    st.subheader(f"Resultados para {nome_formatado}")
    col1, col2, col3 = st.columns(3)
    col1.metric("Pessoas registradas no Brasil", formatar_numero(total))
    col2.metric("Década de maior popularidade", pico["Década"], f"{formatar_numero(pico['Frequência'])} nascimentos", delta_color="off")
    if not tabela_ufs.empty:
        estado_lider = tabela_ufs.iloc[0]
        col3.metric("Estado com mais registros", estado_lider["Estado"], f"{formatar_numero(estado_lider['Frequência'])} pessoas", delta_color="off")

    # Distribuição temporal
    st.plotly_chart(grafico_decadas(tabela_decadas, nome_formatado), width="stretch")

    # Distribuição geográfica
    if tabela_ufs.empty:
        st.info("A API não retornou dados por estado para este nome.")
        return

    st.subheader("Distribuição geográfica")
    medida = st.radio(
        "Medida exibida no gráfico",
        ["Frequência", "Por 100 mil hab."],
        horizontal=True,
        help="'Por 100 mil hab.' permite comparar estados com populações diferentes.",
    )
    col_estados, col_regioes = st.columns([3, 2])
    with col_estados:
        st.plotly_chart(grafico_ufs(tabela_ufs, medida), width="stretch")
    with col_regioes:
        tabela_regioes = montar_tabela_regioes(tabela_ufs)
        st.plotly_chart(grafico_regioes(tabela_regioes), width="stretch")
        st.dataframe(tabela_regioes, hide_index=True, width="stretch")

    with st.expander("Ver tabelas completas"):
        st.dataframe(tabela_decadas, hide_index=True, width="stretch")
        st.dataframe(tabela_ufs, hide_index=True, width="stretch")


def tela_comparacao():
    """Aba 2: comparação da frequência de dois ou mais nomes."""
    with st.form("form_comparacao"):
        texto = st.text_input(
            "Nomes para comparar (separados por vírgula)",
            placeholder="Ex.: Ana, Julia, Beatriz",
        )
        enviado = st.form_submit_button("Comparar", type="primary")

    if enviado:
        st.session_state["pesquisa_comparacao"] = texto
    texto = st.session_state.get("pesquisa_comparacao")
    if texto is None:
        st.info("Informe de 2 a 5 nomes separados por vírgula e clique em **Comparar**.")
        return

    nomes = [parte.strip() for parte in texto.split(",") if parte.strip()]
    if not 2 <= len(nomes) <= 5:
        st.warning("Informe de 2 a 5 nomes, separados por vírgula.")
        return
    for nome in nomes:
        _, erro = validar_nome(nome)
        if erro:
            st.warning(f"“{nome}”: {erro}")
            return

    # Busca cada nome separadamente para saber exatamente quais não existem
    tabelas, nao_encontrados = [], []
    try:
        with st.spinner("Consultando a API do IBGE..."):
            for nome in nomes:
                tabela = montar_tabela_decadas(buscar_frequencia_por_decada(nome))
                if tabela.empty:
                    nao_encontrados.append(nome.title())
                else:
                    tabela["Nome"] = nome.title()
                    tabelas.append(tabela)
    except ErroAPI as erro:
        st.error(erro)
        return

    if nao_encontrados:
        st.warning("Não encontrado(s) na base do IBGE: " + ", ".join(nao_encontrados))
    if len(tabelas) < 2:
        st.error("É preciso que pelo menos dois nomes sejam encontrados para fazer a comparação.")
        return

    comparacao = pd.concat(tabelas, ignore_index=True)
    totais = comparacao.groupby("Nome", as_index=False)["Frequência"].sum().sort_values("Frequência", ascending=False)

    # Um cartão de total para cada nome
    colunas = st.columns(len(totais))
    for coluna, (_, linha) in zip(colunas, totais.iterrows()):
        coluna.metric(linha["Nome"], formatar_numero(linha["Frequência"]))

    st.plotly_chart(grafico_comparacao(comparacao), width="stretch")
    figura_totais = px.bar(totais, x="Nome", y="Frequência", color="Nome", title="Total de pessoas registradas")
    figura_totais.update_layout(showlegend=False, yaxis_tickformat=",d", separators=",.")
    st.plotly_chart(figura_totais, width="stretch")

    with st.expander("Ver tabela da comparação"):
        st.dataframe(
            comparacao.pivot(index="Década", columns="Nome", values="Frequência")
            .reindex([d for d in ORDEM_DECADAS if d in set(comparacao["Década"])])
            .fillna(0).astype(int),
            width="stretch",
        )


def tela_ranking():
    """Aba 3: ranking dos nomes mais frequentes com filtros."""
    try:
        estados = buscar_estados()
    except ErroAPI as erro:
        st.error(erro)
        return

    col1, col2, col3 = st.columns(3)
    decada = col1.selectbox(
        "Década de nascimento", [None] + DECADAS_RANKING,
        format_func=rotulo_decada_ranking,
    )
    sexo = col2.selectbox(
        "Sexo", [None, "F", "M"],
        format_func=lambda s: {None: "Ambos", "F": "Feminino", "M": "Masculino"}[s],
    )
    opcoes_uf = [None] + estados["codigo"].tolist()
    nomes_uf = dict(zip(estados["codigo"], estados["Estado"]))
    localidade = col3.selectbox(
        "Local", opcoes_uf, format_func=lambda c: "Brasil" if c is None else nomes_uf[c],
    )

    try:
        with st.spinner("Consultando a API do IBGE..."):
            ranking = montar_tabela_ranking(buscar_ranking(decada, sexo, localidade))
    except ErroAPI as erro:
        st.error(erro)
        return

    if ranking.empty:
        st.warning("A API não retornou dados para os filtros escolhidos.")
        return

    col_grafico, col_tabela = st.columns([3, 2])
    col_grafico.plotly_chart(grafico_ranking(ranking), width="stretch")
    col_tabela.dataframe(ranking, hide_index=True, width="stretch", height=600)


def main():
    """Monta o cabeçalho e as abas da aplicação."""
    st.title("📊 Nomes do Brasil")
    st.caption("Popularidade dos nomes no Brasil com dados do Censo 2010 — API de Nomes do IBGE.")

    aba_consulta, aba_comparacao, aba_ranking = st.tabs(["🔎 Consultar nome", "⚖️ Comparar nomes", "🏆 Ranking"])
    with aba_consulta:
        tela_consulta()
    with aba_comparacao:
        tela_comparacao()
    with aba_ranking:
        tela_ranking()

    st.divider()
    st.caption("Fonte: IBGE — servicodados.ibge.gov.br/api/docs/nomes")


main()
