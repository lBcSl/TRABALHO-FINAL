# TRABALHO-FINAL

Dois web apps em **Python + Streamlit** que consomem APIs públicas.

| Projeto | Pasta | API | App publicado |
|---|---|---|---|
| 📊 Nomes do Brasil: popularidade de nomes | [`nomes-ibge/`](nomes-ibge/) | API de Nomes do IBGE | _cole aqui o link_ |
| 🌤️ WeClima: clima e previsão do tempo | [`WeClima/`](WeClima/) | OpenWeather | _cole aqui o link_ |

🎥 **Vídeo demonstrativo:** _cole aqui o link do YouTube (não listado)_

A documentação de cada app, com os endpoints usados e como rodar, está no `README.md` da pasta dele.

## Publicação na Streamlit Community Cloud

Os dois apps ficam neste mesmo repositório. Crie um app para cada um em [share.streamlit.io](https://share.streamlit.io) e, em **Main file path**, informe:

- `nomes-ibge/app.py`
- `WeClima/app.py`. Em **Advanced settings → Secrets**, cole `OPENWEATHER_API_KEY = "sua_chave"`.
