import os
import re
import json
import pandas as pd
import pyodbc
import streamlit as st
from dotenv import load_dotenv
from google import genai

load_dotenv(override=True)

st.set_page_config(
    page_title="Análise de Sentimento - Hortifrúti",
    page_icon="💬",
    layout="wide"
)

def obter_string_conexao_escrita() -> str:
    uid = os.getenv("SQL_WRITE_UID") or os.getenv("SQL_UID")
    pwd = os.getenv("SQL_WRITE_PWD") or os.getenv("SQL_PWD")
    return (
        f"DRIVER={{{os.getenv('SQL_DRIVER')}}};"
        f"SERVER={os.getenv('SQL_SERVER')};"
        f"DATABASE={os.getenv('SQL_DATABASE')};"
        f"UID={uid};"
        f"PWD={{{pwd}}};"
        "TrustServerCertificate=yes;"
    )

def listar_clientes_feedback() -> pd.DataFrame:
    with pyodbc.connect(obter_string_conexao_escrita()) as conn:
        return pd.read_sql("SELECT id, nome FROM dbo.Clientes ORDER BY nome", conn)

def guardar_feedback(
    cliente_id: int | None,
    origem: str,
    mensagem: str,
    sentimento: str,
    pontuacao: float | None = None
):
    with pyodbc.connect(obter_string_conexao_escrita()) as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO dbo.FeedbacksClientes (cliente_id, origem, mensagem, sentimento, pontuacao)
            VALUES (?, ?, ?, ?, ?)
            """,
            (cliente_id, origem, mensagem.strip(), sentimento, pontuacao)
        )
        conn.commit()

def carregar_feedbacks_recentes() -> pd.DataFrame:
    with pyodbc.connect(obter_string_conexao_escrita()) as conn:
        return pd.read_sql(
            """
            SELECT TOP 50
                f.id AS ID,
                f.data_registo AS Data,
                COALESCE(c.nome, '(Sem cliente)') AS Cliente,
                f.origem AS Origem,
                f.sentimento AS Sentimento,
                f.pontuacao AS Pontuacao,
                f.mensagem AS Mensagem
            FROM dbo.FeedbacksClientes f
            LEFT JOIN dbo.Clientes c ON c.id = f.cliente_id
            ORDER BY f.data_registo DESC, f.id DESC
            """,
            conn
        )

def analisar_sentimento_ia(texto: str) -> dict:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise ValueError("Chave GEMINI_API_KEY não encontrada no ficheiro .env.")

    client = genai.Client(api_key=api_key)
    prompt = f"""
Analisa o sentimento da seguinte mensagem ou conversa de um cliente de um negócio de hortifrúti em Luanda.
Responde APENAS com um objeto JSON válido com as chaves:
- "sentimento": exatamente um de "Positivo", "Neutro" ou "Negativo"
- "pontuacao": número decimal de 0.00 (muito negativo) a 10.00 (muito positivo)
- "resumo": breve explicação em português (1 a 2 frases)

Texto para analisar:
'''{texto}'''
"""
    resposta = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=prompt,
    )
    bruto = (resposta.text or "").strip()
    bruto = re.sub(r"^```(?:json)?\s*|\s*```$", "", bruto, flags=re.IGNORECASE | re.DOTALL).strip()
    dados = json.loads(bruto)

    sentimento = str(dados.get("sentimento", "Neutro")).capitalize()
    if sentimento not in ("Positivo", "Neutro", "Negativo"):
        sentimento = "Neutro"

    try:
        pontuacao = round(float(dados.get("pontuacao", 5.0)), 2)
        pontuacao = max(0.0, min(10.0, pontuacao))
    except Exception:
        pontuacao = None

    resumo = str(dados.get("resumo", "")).strip()
    return {
        "sentimento": sentimento,
        "pontuacao": pontuacao,
        "resumo": resumo
    }

st.title("💬 Análise de Sentimento & Feedbacks de Clientes")
st.caption(f"Base ativa: **{os.getenv('SQL_DATABASE')}** • Analise mensagens ou ficheiros `.txt` do WhatsApp e guarde no SQL Server")

if "resultado_sentimento" not in st.session_state:
    st.session_state.resultado_sentimento = None

aba_analisar, aba_historico = st.tabs(["Analisar Nova Mensagem / WhatsApp", "Histórico de Feedbacks"])

with aba_analisar:
    col_esq, col_dir = st.columns([1, 1])

    with col_esq:
        origem_tipo = st.radio("Origem da mensagem:", ["WhatsApp", "Manual", "Outro"], horizontal=True)
        ficheiro_txt = st.file_uploader("Carregar conversa exportada do WhatsApp (.txt)", type=["txt"])
        texto_ficheiro = ""
        if ficheiro_txt is not None:
            texto_ficheiro = ficheiro_txt.read().decode("utf-8", errors="ignore")

        texto_input = st.text_area(
            "Ou cole aqui a mensagem / conversa do cliente:",
            value=texto_ficheiro,
            height=220,
            placeholder="Ex: A batata e a cebola chegaram muito frescas e dentro do prazo, obrigado!"
        )

        if st.button("🔍 Analisar Sentimento", type="primary", use_container_width=True):
            if not texto_input.strip():
                st.warning("Cole uma mensagem ou carregue um ficheiro .txt antes de analisar.")
            else:
                with st.spinner("A analisar com IA..."):
                    try:
                        resultado = analisar_sentimento_ia(texto_input)
                        st.session_state.resultado_sentimento = {
                            "origem": origem_tipo,
                            "mensagem": texto_input.strip(),
                            "sentimento": resultado["sentimento"],
                            "pontuacao": resultado["pontuacao"],
                            "resumo": resultado["resumo"]
                        }
                    except Exception as e:
                        st.error(f"Erro ao analisar sentimento: {e}")

    with col_dir:
        st.subheader("Resultado da Análise")
        res = st.session_state.resultado_sentimento
        if not res:
            st.info("O resultado da análise aparecerá aqui.")
        else:
            cor_badge = {
                "Positivo": "🟢 Positivo",
                "Neutro": "🟡 Neutro",
                "Negativo": "🔴 Negativo"
            }.get(res["sentimento"], res["sentimento"])

            c1, c2 = st.columns(2)
            c1.metric("Sentimento", cor_badge)
            c2.metric("Pontuação", f"{res['pontuacao']:.2f} / 10" if res["pontuacao"] is not None else "-")

            if res["resumo"]:
                st.markdown(f"**Resumo da IA:** {res['resumo']}")

            st.markdown("---")
            try:
                df_cli_fb = listar_clientes_feedback()
                opcoes_cli = {"(Sem cliente associado)": None}
                for _, r in df_cli_fb.iterrows():
                    opcoes_cli[f"{r['nome']} (#{int(r['id'])})"] = int(r["id"])

                cliente_escolhido = st.selectbox(
                    "Associar este feedback a um cliente:",
                    list(opcoes_cli.keys())
                )

                if st.button("💾 Guardar Feedback na Base de Dados", type="primary", use_container_width=True):
                    guardar_feedback(
                        cliente_id=opcoes_cli[cliente_escolhido],
                        origem=res["origem"],
                        mensagem=res["mensagem"],
                        sentimento=res["sentimento"],
                        pontuacao=res["pontuacao"]
                    )
                    st.success("Feedback guardado com sucesso na tabela **FeedbacksClientes**!")
                    st.session_state.resultado_sentimento = None
                    st.rerun()
            except Exception as e:
                st.error(f"Erro ao ligar à base de dados (já criaste a tabela FeedbacksClientes no SSMS?): {e}")

with aba_historico:
    try:
        df_hist = carregar_feedbacks_recentes()
        if df_hist.empty:
            st.info("Ainda não existem feedbacks guardados na base de dados.")
        else:
            st.dataframe(df_hist, use_container_width=True, hide_index=True)
    except Exception as e:
        st.error(f"Erro ao carregar histórico de feedbacks: {e}")
