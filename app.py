import io
import os
import re
import pandas as pd
import psycopg2
import streamlit as st
from dotenv import load_dotenv
from google import genai
from google.genai import types

# Carrega as variáveis do arquivo .env
load_dotenv(override=True)

st.set_page_config(
    page_title="Assistente SQL - Hortifrúti",
    page_icon="🥬",
    layout="wide"
)

def get_connection():
    url = os.getenv("DATABASE_URL") or st.secrets.get("DATABASE_URL")
    if not url:
        raise ValueError("DATABASE_URL não encontrada no .env nem nos Segredos do Streamlit Cloud.")
    return psycopg2.connect(url)

def gerar_excel_bytes(df: pd.DataFrame) -> bytes:
    """Converte um DataFrame para ficheiro Excel (.xlsx) em memória."""
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Resultados")
    return buffer.getvalue()

def renderizar_dados(df: pd.DataFrame, chave_unica: str):
    """Exibe tabela, botão de exportação para Excel e gráfico automático."""
    if df is None or df.empty:
        return

    with st.expander("📊 Ver tabela, gráfico e exportar para Excel", expanded=True):
        aba_tabela, aba_grafico = st.tabs(["Tabela & Excel", "Gráfico"])

        with aba_tabela:
            st.dataframe(df, use_container_width=True, hide_index=True)
            excel_bytes = gerar_excel_bytes(df)
            st.download_button(
                label="📥 Baixar em Excel (.xlsx)",
                data=excel_bytes,
                file_name=f"consulta_hortifruti_{chave_unica}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                key=f"dl_{chave_unica}"
            )

        with aba_grafico:
            colunas_numericas = df.select_dtypes(include="number").columns.tolist()
            colunas_texto = df.select_dtypes(exclude="number").columns.tolist()

            if not colunas_numericas or len(df) < 2:
                st.info("A consulta atual não tem dados numéricos suficientes para gerar um gráfico.")
            else:
                eixo_y = st.selectbox(
                    "Valor (Eixo Y):",
                    colunas_numericas,
                    key=f"y_{chave_unica}"
                )
                if colunas_texto:
                    eixo_x = st.selectbox(
                        "Categoria (Eixo X):",
                        colunas_texto,
                        key=f"x_{chave_unica}"
                    )
                    dados_grafico = df.set_index(eixo_x)[eixo_y]
                else:
                    dados_grafico = df[eixo_y]

                tipo_grafico = st.radio(
                    "Tipo de gráfico:",
                    ["Barras", "Linhas"],
                    horizontal=True,
                    key=f"tipo_{chave_unica}"
                )
                if tipo_grafico == "Barras":
                    st.bar_chart(dados_grafico)
                else:
                    st.line_chart(dados_grafico)

# Ferramentas do Assistente
def consultar_banco(sql_query: str) -> str:
    """Executa uma consulta SELECT no banco PostgreSQL (Supabase)."""
    query_limpa = sql_query.strip()
    query_upper = query_limpa.upper()

    if not (query_upper.startswith("SELECT") or query_upper.startswith("WITH")):
        return "Erro de segurança: apenas consultas de leitura (SELECT) são permitidas."

    comandos_proibidos = [
        "INSERT", "UPDATE", "DELETE", "DROP", "ALTER",
        "TRUNCATE", "EXEC", "EXECUTE", "CREATE", "GRANT", "REVOKE"
    ]
    for comando in comandos_proibidos:
        if re.search(rf"\b{comando}\b", query_upper):
            return f"Erro de segurança: o comando '{comando}' não é permitido."

    try:
        conexao = get_connection()
        cursor = conexao.cursor()
        cursor.execute(query_limpa)
        colunas = [column[0] for column in cursor.description]
        linhas = cursor.fetchall()
        resultados = [dict(zip(colunas, linha)) for linha in linhas]
        cursor.close()
        conexao.close()

        # Guarda o DataFrame da última consulta para exibir tabela/gráfico/Excel
        if resultados:
            df = pd.DataFrame(resultados)
            # Converte colunas Decimal do PostgreSQL para float (necessário para gráficos)
            for col in df.columns:
                if df[col].dtype == "object":
                    try:
                        df[col] = pd.to_numeric(df[col])
                    except (ValueError, TypeError):
                        pass
            st.session_state.ultimo_df = df

        return str(resultados)
    except Exception as e:
        return f"Erro ao consultar o PostgreSQL: {str(e)}"

def listar_tabelas_e_colunas() -> str:
    """Lista todas as tabelas e colunas disponíveis no schema public do PostgreSQL."""
    try:
        conexao = get_connection()
        cursor = conexao.cursor()
        query = """
            SELECT table_name, column_name, data_type
            FROM information_schema.columns
            WHERE table_schema = 'public'
            ORDER BY table_name, ordinal_position;
        """
        cursor.execute(query)
        estrutura = {}
        for tabela, coluna, tipo in cursor.fetchall():
            estrutura.setdefault(tabela, []).append(f"{coluna} ({tipo})")
        cursor.close()
        conexao.close()
        return str(estrutura)
    except Exception as e:
        return f"Erro ao ler o esquema do banco: {str(e)}"

# Interface Principal
st.title("🥬 Assistente SQL Inteligente — Hortifrúti")
st.caption("Conectado à base **Supabase (PostgreSQL)** (modo apenas leitura • valores em Kz)")

with st.sidebar:
    st.header("Controles")
    if st.button("🗑️ Limpar conversa", use_container_width=True):
        st.session_state.mensagens = []
        st.session_state.pop("chat", None)
        st.session_state.pop("ultimo_df", None)
        st.rerun()
    st.markdown("---")
    st.markdown("**Exemplos de perguntas:**")
    st.markdown("- *Quais são os 5 clientes que mais gastaram?*")
    st.markdown("- *Quais são os produtos mais vendidos em quantidade?*")
    st.markdown("- *Qual foi o total faturado por mês?*")
    st.markdown("- *Qual é o faturamento por categoria de produto?*")
    st.markdown("- *Quais clientes ainda não fizeram nenhuma compra?*")

# Inicializa o chat Gemini com o contexto exato da base PostgreSQL (Supabase)
if "chat" not in st.session_state:
    api_key = os.getenv("GEMINI_API_KEY") or st.secrets.get("GEMINI_API_KEY")
    client = genai.Client(api_key=api_key)
    st.session_state.chat = client.chats.create(
        model="gemini-3.5-flash-lite",
        config=types.GenerateContentConfig(
            tools=[listar_tabelas_e_colunas, consultar_banco],
            system_instruction=(
                "Você é um assistente de banco de dados PostgreSQL (Supabase) especializado na análise de vendas da base 'hortifruti'. "
                "Esquema principal (schema public, nomes em minúsculas, SEM prefixo dbo.):\n"
                "- clientes (id, nome, telefone, endereco, genero ['M' ou 'F'])\n"
                "- produtos (id, nome, categoria, preco_atual, stock_atual, stock_minimo, unidade, custo_unitario)\n"
                "- vendas (id, cliente_id -> clientes.id, data_venda, status_pagamento, metodo_pagamento, status_entrega, taxa_entrega, zona_entrega)\n"
                "- itensvenda (id, venda_id -> vendas.id, produto_id -> produtos.id, quantidade, preco_unitario, total, custo_unitario)\n"
                "- movimentacoesstock (id, produto_id -> produtos.id, tipo, quantidade, motivo, data_movimento)\n"
                "- feedbacksclientes (id, cliente_id -> clientes.id, origem, mensagem, sentimento, pontuacao, data_registo)\n"
                "Regras:\n"
                "1. Use apenas sintaxe PostgreSQL (ex.: LIMIT 5 em vez de TOP 5; EXTRACT(MONTH FROM data) em vez de MONTH(); CURRENT_DATE em vez de GETDATE()).\n"
                "2. Se tiver qualquer dúvida sobre colunas ou tabelas, chame listar_tabelas_e_colunas primeiro.\n"
                "3. Para faturamento histórico, use itensvenda.total (ou quantidade * preco_unitario) e faça INNER JOIN ou LEFT JOIN corretos entre as tabelas.\n"
                "4. Gere apenas comandos SELECT.\n"
                "5. Todos os valores monetários estão em Kwanzas (Kz / AOA); nunca use Real (R$)."
            )
        )
    )

if "mensagens" not in st.session_state:
    st.session_state.mensagens = []

# Mostra o histórico da conversa
for i, msg in enumerate(st.session_state.mensagens):
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        if msg.get("df") is not None:
            renderizar_dados(msg["df"], chave_unica=str(i))

# Caixa de entrada de perguntas
if prompt := st.chat_input("Faça uma pergunta sobre clientes, produtos ou vendas..."):
    st.session_state.mensagens.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        with st.spinner("Consultando o banco de dados..."):
            st.session_state.ultimo_df = None
            try:
                resposta = st.session_state.chat.send_message(prompt)
                texto_resposta = resposta.text
            except Exception as e:
                texto_resposta = f"⚠️ Não foi possível processar a pergunta: {e}"

            st.markdown(texto_resposta)
            df_resultado = st.session_state.get("ultimo_df")
            indice = len(st.session_state.mensagens)
            if df_resultado is not None:
                renderizar_dados(df_resultado, chave_unica=str(indice))

    st.session_state.mensagens.append({
        "role": "assistant",
        "content": texto_resposta,
        "df": df_resultado
    })
