"""
WeClima — Web App de consulta de condições meteorológicas.

Consome a API da OpenWeather para mostrar:
- o clima atual de uma cidade (temperatura, descrição e ícone);
- sensação térmica, umidade, vento e pressão;
- a previsão para os próximos 5 dias, com gráfico de temperatura;
- a comparação do clima entre duas cidades.

A chave da API é lida do Secrets do Streamlit ou de uma variável de
ambiente e nunca fica escrita no código.
"""

import os
from datetime import datetime, timedelta, timezone

import pandas as pd
import plotly.graph_objects as go
import plotly.express as px
import requests
import streamlit as st

# ---------------------------------------------------------------------------
# Configurações gerais
# ---------------------------------------------------------------------------
URL_BASE = "https://api.openweathermap.org/data/2.5"
URL_ICONE = "https://openweathermap.org/img/wn/{codigo}@2x.png"
TEMPO_LIMITE = 15  # segundos de espera máxima por resposta da API
DIAS_SEMANA = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]

st.set_page_config(page_title="WeClima", page_icon="🌤️", layout="wide")


class ErroAPI(Exception):
    """Erro com mensagem amigável para ser exibida ao usuário."""


# ---------------------------------------------------------------------------
# Chave da API (gerenciamento seguro)
# ---------------------------------------------------------------------------
def obter_chave_api():
    """Lê a API Key do st.secrets ou, se não houver, da variável de ambiente.

    Localmente a chave fica em .streamlit/secrets.toml (ignorado pelo Git);
    na Streamlit Community Cloud ela é cadastrada em Settings → Secrets.
    """
    try:
        chave = st.secrets["OPENWEATHER_API_KEY"]
    except Exception:  # arquivo de secrets ausente ou chave não cadastrada
        chave = os.environ.get("OPENWEATHER_API_KEY")
    return chave.strip() if chave else None


# ---------------------------------------------------------------------------
# Comunicação com a API (requisições HTTP + JSON)
# ---------------------------------------------------------------------------
def requisitar_json(endpoint, cidade, chave):
    """Faz o GET em um endpoint da OpenWeather e devolve o JSON.

    Os parâmetros units=metric e lang=pt_br fazem a API responder em °C e
    com as descrições do clima em português. Cada código de erro HTTP é
    convertido em uma mensagem clara para o usuário.
    """
    params = {"q": cidade, "appid": chave, "units": "metric", "lang": "pt_br"}
    try:
        resposta = requests.get(f"{URL_BASE}/{endpoint}", params=params, timeout=TEMPO_LIMITE)
    except requests.exceptions.ConnectionError:
        raise ErroAPI("Não foi possível conectar à OpenWeather. Verifique sua conexão com a internet.")
    except requests.exceptions.Timeout:
        raise ErroAPI("A OpenWeather demorou demais para responder. Tente novamente em instantes.")

    if resposta.status_code == 404:
        raise ErroAPI(f"Cidade “{cidade}” não encontrada. Confira a grafia ou informe o país (ex.: Paris, FR).")
    if resposta.status_code == 401:
        raise ErroAPI("API Key inválida ou ainda não ativada. Chaves novas podem levar até 2 horas para funcionar.")
    if resposta.status_code == 429:
        raise ErroAPI("Limite de consultas da API atingido. Aguarde um pouco e tente novamente.")
    if resposta.status_code != 200:
        raise ErroAPI(f"A OpenWeather retornou um erro inesperado (código {resposta.status_code}).")

    try:
        return resposta.json()
    except ValueError:
        raise ErroAPI("A OpenWeather retornou uma resposta em formato inválido.")


@st.cache_data(ttl=600, show_spinner=False)
def buscar_clima_atual(cidade, chave):
    """GET /weather → condições meteorológicas atuais da cidade."""
    return requisitar_json("weather", cidade, chave)


@st.cache_data(ttl=600, show_spinner=False)
def buscar_previsao(cidade, chave):
    """GET /forecast → previsão de 5 dias em intervalos de 3 horas."""
    return requisitar_json("forecast", cidade, chave)


# ---------------------------------------------------------------------------
# Tratamento dos dados recebidos
# ---------------------------------------------------------------------------
def url_icone(codigo):
    """Monta a URL da imagem do ícone de clima fornecido pela OpenWeather."""
    return URL_ICONE.format(codigo=codigo)


def direcao_vento(graus):
    """Converte a direção do vento em graus para o ponto cardeal (N, NE, ...)."""
    pontos = ["N", "NE", "L", "SE", "S", "SO", "O", "NO"]
    return pontos[round(graus / 45) % 8]


def horario_local(timestamp, fuso_segundos):
    """Converte um horário UNIX (UTC) para o horário local da cidade."""
    return datetime.fromtimestamp(timestamp, tz=timezone.utc) + timedelta(seconds=fuso_segundos)


def tratar_clima_atual(dados):
    """Extrai do JSON de /weather apenas os campos usados na tela."""
    try:
        clima = dados["weather"][0]
        principal = dados["main"]
        return {
            "cidade": dados["name"],
            "pais": dados.get("sys", {}).get("country", ""),
            "temperatura": principal["temp"],
            "sensacao": principal["feels_like"],
            "minima": principal["temp_min"],
            "maxima": principal["temp_max"],
            "umidade": principal["humidity"],
            "pressao": principal["pressure"],
            "vento_kmh": dados["wind"]["speed"] * 3.6,  # a API envia em m/s
            "vento_direcao": direcao_vento(dados["wind"].get("deg", 0)),
            "descricao": clima["description"].capitalize(),
            "icone": clima["icon"],
            "atualizado": horario_local(dados["dt"], dados["timezone"]),
        }
    except (KeyError, IndexError, TypeError):
        raise ErroAPI("A resposta da OpenWeather veio incompleta ou em formato inesperado.")


def tratar_previsao(dados):
    """Converte a lista de previsões de /forecast em DataFrame.

    Cada item da lista representa um intervalo de 3 horas; os horários
    são convertidos para o fuso da cidade consultada.
    """
    try:
        fuso = dados["city"]["timezone"]
        linhas = [
            {
                "Horário": horario_local(item["dt"], fuso).replace(tzinfo=None),
                "Temperatura": item["main"]["temp"],
                "Sensação": item["main"]["feels_like"],
                "Umidade": item["main"]["humidity"],
                "Chance de chuva": item.get("pop", 0) * 100,
                "Descrição": item["weather"][0]["description"].capitalize(),
                "Ícone": item["weather"][0]["icon"],
            }
            for item in dados["list"]
        ]
    except (KeyError, IndexError, TypeError):
        raise ErroAPI("A previsão retornada pela OpenWeather veio em formato inesperado.")
    return pd.DataFrame(linhas)


def resumo_diario(previsao):
    """Agrupa a previsão de 3 em 3 horas em um resumo por dia.

    Para cada dia calcula a mínima, a máxima e a maior chance de chuva,
    e usa o ícone/descrição do horário mais próximo do meio-dia.
    """
    previsao = previsao.copy()
    previsao["Data"] = previsao["Horário"].dt.date
    previsao["dist_meio_dia"] = (previsao["Horário"].dt.hour - 12).abs()

    dias = []
    for data, grupo in previsao.groupby("Data"):
        referencia = grupo.loc[grupo["dist_meio_dia"].idxmin()]
        dias.append(
            {
                "Data": data,
                "Mínima": grupo["Temperatura"].min(),
                "Máxima": grupo["Temperatura"].max(),
                "Chuva": grupo["Chance de chuva"].max(),
                "Descrição": referencia["Descrição"],
                "Ícone": referencia["Ícone"],
            }
        )
    return pd.DataFrame(dias)


def consultar_cidade(cidade, chave):
    """Busca clima atual e previsão de uma cidade e devolve os dados tratados."""
    atual = tratar_clima_atual(buscar_clima_atual(cidade, chave))
    previsao = tratar_previsao(buscar_previsao(cidade, chave))
    if previsao.empty:
        raise ErroAPI("A OpenWeather não retornou dados de previsão para esta cidade.")
    return atual, previsao


# ---------------------------------------------------------------------------
# Gráficos (Plotly)
# ---------------------------------------------------------------------------
def grafico_temperatura(previsao):
    """Gráfico de linhas da temperatura e sensação térmica previstas,
    com barras de chance de chuva em um segundo eixo."""
    figura = go.Figure()
    figura.add_bar(
        x=previsao["Horário"], y=previsao["Chance de chuva"], name="Chance de chuva (%)",
        yaxis="y2", marker_color="rgba(100, 149, 237, 0.30)",
    )
    figura.add_scatter(
        x=previsao["Horário"], y=previsao["Temperatura"], name="Temperatura (°C)",
        mode="lines+markers", line=dict(color="#EF553B", width=3),
    )
    figura.add_scatter(
        x=previsao["Horário"], y=previsao["Sensação"], name="Sensação térmica (°C)",
        mode="lines", line=dict(color="#FFA15A", dash="dash"),
    )
    figura.update_layout(
        title="Variação prevista da temperatura (próximos 5 dias)",
        yaxis=dict(title="°C"),
        yaxis2=dict(title="Chuva (%)", overlaying="y", side="right", range=[0, 100], showgrid=False),
        legend=dict(orientation="h", y=-0.2),
        hovermode="x unified",
        height=450,
    )
    return figura


def grafico_comparacao(previsoes):
    """Gráfico de linhas com a temperatura prevista de várias cidades."""
    figura = px.line(
        previsoes, x="Horário", y="Temperatura", color="Cidade", markers=True,
        title="Temperatura prevista — comparação entre cidades",
    )
    figura.update_layout(yaxis_title="°C", legend=dict(orientation="h", y=-0.2), hovermode="x unified")
    return figura


# ---------------------------------------------------------------------------
# Componentes de tela
# ---------------------------------------------------------------------------
def mostrar_clima_atual(atual):
    """Mostra o cartão do clima atual: ícone, temperatura e indicadores."""
    col_icone, col_temp = st.columns([1, 3])
    col_icone.image(url_icone(atual["icone"]), width=110)
    with col_temp:
        st.markdown(f"### {atual['cidade']}, {atual['pais']}")
        st.markdown(f"# {atual['temperatura']:.0f} °C")
        st.markdown(f"**{atual['descricao']}** · mín. {atual['minima']:.0f}° / máx. {atual['maxima']:.0f}°")
        st.caption(f"Atualizado às {atual['atualizado']:%H:%M} (horário local)")

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("🌡️ Sensação térmica", f"{atual['sensacao']:.0f} °C")
    c2.metric("💧 Umidade", f"{atual['umidade']} %")
    c3.metric("🌬️ Vento", f"{atual['vento_kmh']:.0f} km/h", atual["vento_direcao"], delta_color="off")
    c4.metric("⏲️ Pressão", f"{atual['pressao']} hPa")


def mostrar_previsao_diaria(dias):
    """Mostra um cartão por dia com ícone, mínima, máxima e chance de chuva."""
    colunas = st.columns(len(dias))
    for coluna, (_, dia) in zip(colunas, dias.iterrows()):
        with coluna.container(border=True):
            st.markdown(f"**{DIAS_SEMANA[dia['Data'].weekday()]} {dia['Data']:%d/%m}**")
            st.image(url_icone(dia["Ícone"]), width=60)
            st.markdown(f"🔺 {dia['Máxima']:.0f}° &nbsp; 🔻 {dia['Mínima']:.0f}°")
            st.caption(f"{dia['Descrição']} · ☔ {dia['Chuva']:.0f}%")


def ler_cidade_da_sessao(chave_sessao, enviado, texto):
    """Guarda a última pesquisa na sessão para o resultado não sumir quando
    o usuário interage com outra parte da página (o Streamlit reexecuta o
    script a cada interação)."""
    if enviado:
        st.session_state[chave_sessao] = texto
    return st.session_state.get(chave_sessao)


# ---------------------------------------------------------------------------
# Telas da aplicação
# ---------------------------------------------------------------------------
def tela_consulta(chave):
    """Aba 1: clima atual e previsão de uma cidade."""
    with st.form("form_consulta"):
        texto = st.text_input("Cidade", placeholder="Ex.: São Paulo  ou  Lisboa, PT")
        enviado = st.form_submit_button("Consultar", type="primary")

    cidade = ler_cidade_da_sessao("cidade_consulta", enviado, texto)
    if cidade is None:
        st.info("Digite o nome de uma cidade e clique em **Consultar**.")
        return
    if not cidade.strip():
        st.warning("Digite o nome de uma cidade.")
        return

    try:
        with st.spinner("Consultando a OpenWeather..."):
            atual, previsao = consultar_cidade(cidade.strip(), chave)
    except ErroAPI as erro:
        st.error(erro)
        return

    mostrar_clima_atual(atual)
    st.divider()
    st.subheader("Previsão para os próximos dias")
    mostrar_previsao_diaria(resumo_diario(previsao))
    st.plotly_chart(grafico_temperatura(previsao), width="stretch")

    with st.expander("Ver previsão detalhada (a cada 3 horas)"):
        st.dataframe(
            previsao.drop(columns="Ícone"), hide_index=True, width="stretch",
            column_config={
                "Horário": st.column_config.DatetimeColumn(format="DD/MM HH:mm"),
                "Temperatura": st.column_config.NumberColumn(format="%.1f °C"),
                "Sensação": st.column_config.NumberColumn(format="%.1f °C"),
                "Umidade": st.column_config.NumberColumn(format="%d %%"),
                "Chance de chuva": st.column_config.NumberColumn(format="%.0f %%"),
            },
        )


def tela_comparacao(chave):
    """Aba 2: comparação do clima atual e da previsão entre duas cidades."""
    with st.form("form_comparacao"):
        col1, col2 = st.columns(2)
        texto1 = col1.text_input("Primeira cidade", placeholder="Ex.: Recife")
        texto2 = col2.text_input("Segunda cidade", placeholder="Ex.: Porto Alegre")
        enviado = st.form_submit_button("Comparar", type="primary")

    par = ler_cidade_da_sessao("cidades_comparacao", enviado, (texto1, texto2))
    if par is None:
        st.info("Informe duas cidades e clique em **Comparar**.")
        return
    cidades = [cidade.strip() for cidade in par]
    if not all(cidades):
        st.warning("Preencha as duas cidades para comparar.")
        return

    resultados = []
    for cidade in cidades:
        try:
            with st.spinner(f"Consultando {cidade}..."):
                resultados.append(consultar_cidade(cidade, chave))
        except ErroAPI as erro:
            st.error(erro)
            return

    # Clima atual lado a lado
    colunas = st.columns(2)
    for coluna, (atual, _) in zip(colunas, resultados):
        with coluna.container(border=True):
            mostrar_clima_atual(atual)

    # Tabela-resumo das diferenças
    (a1, _), (a2, _) = resultados
    nome1, nome2 = a1["cidade"], a2["cidade"]
    if nome1 == nome2:  # evita colunas com o mesmo nome na tabela
        nome1, nome2 = f"{nome1} (1)", f"{nome2} (2)"
    resumo = pd.DataFrame(
        {
            "Indicador": ["Temperatura (°C)", "Sensação térmica (°C)", "Umidade (%)", "Vento (km/h)", "Pressão (hPa)"],
            nome1: [a1["temperatura"], a1["sensacao"], a1["umidade"], a1["vento_kmh"], a1["pressao"]],
            nome2: [a2["temperatura"], a2["sensacao"], a2["umidade"], a2["vento_kmh"], a2["pressao"]],
        }
    )
    resumo["Diferença"] = resumo[nome1] - resumo[nome2]
    st.dataframe(resumo.round(1), hide_index=True, width="stretch")

    # Previsão das duas cidades no mesmo gráfico
    previsoes = []
    for nome, (_, previsao) in zip([nome1, nome2], resultados):
        previsao = previsao.copy()
        previsao["Cidade"] = nome
        previsoes.append(previsao)
    st.plotly_chart(grafico_comparacao(pd.concat(previsoes)), width="stretch")
    st.caption("Os horários do gráfico estão no fuso local de cada cidade.")


def main():
    """Verifica a API Key e monta as abas da aplicação."""
    st.title("🌤️ WeClima")
    st.caption("Condições meteorológicas e previsão do tempo com dados da OpenWeather.")

    chave = obter_chave_api()
    if not chave:
        st.error(
            "API Key da OpenWeather não configurada. Cadastre `OPENWEATHER_API_KEY` em "
            "`.streamlit/secrets.toml` (local) ou em **Settings → Secrets** na Streamlit Cloud."
        )
        st.stop()

    aba_consulta, aba_comparacao = st.tabs(["🔎 Consultar cidade", "⚖️ Comparar cidades"])
    with aba_consulta:
        tela_consulta(chave)
    with aba_comparacao:
        tela_comparacao(chave)

    st.divider()
    st.caption("Fonte: OpenWeather — openweathermap.org/api")


main()
