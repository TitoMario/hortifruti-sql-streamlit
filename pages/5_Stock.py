import os
from datetime import date
import pandas as pd
import pyodbc
import streamlit as st
from dotenv import load_dotenv

load_dotenv(override=True)

st.set_page_config(
    page_title="Stock e Quebras - Hortifrúti",
    page_icon="📦",
    layout="wide"
)

def obter_string_conexao() -> str:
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

def formatar_kz(valor: float) -> str:
    if pd.isna(valor):
        valor = 0.0
    return f"{float(valor):,.2f} Kz".replace(",", "X").replace(".", ",").replace("X", ".")

def carregar_produtos() -> pd.DataFrame:
    with pyodbc.connect(obter_string_conexao()) as conn:
        return pd.read_sql(
            """
            SELECT id, nome, categoria, preco_atual, stock_atual, stock_minimo
            FROM dbo.Produtos
            ORDER BY nome
            """,
            conn
        )

def carregar_movimentacoes() -> pd.DataFrame:
    with pyodbc.connect(obter_string_conexao()) as conn:
        return pd.read_sql(
            """
            SELECT
                m.id AS ID,
                m.data_movimento AS Data,
                p.nome AS Produto,
                m.tipo AS Tipo,
                m.quantidade AS Qtd,
                (m.quantidade * p.preco_atual) AS Valor_Estimado_Kz,
                COALESCE(m.motivo, '-') AS Motivo
            FROM dbo.MovimentacoesStock m
            INNER JOIN dbo.Produtos p ON p.id = m.produto_id
            ORDER BY m.data_movimento DESC, m.id DESC
            """,
            conn
        )

def registar_movimentacao(produto_id: int, tipo: str, quantidade: int, motivo: str, data_mov: date):
    with pyodbc.connect(obter_string_conexao()) as conn:
        cursor = conn.cursor()
        try:
            if tipo == "Entrada":
                cursor.execute(
                    "UPDATE dbo.Produtos SET stock_atual = stock_atual + ? WHERE id = ?",
                    (quantidade, produto_id)
                )
            else:
                cursor.execute("SELECT stock_atual FROM dbo.Produtos WHERE id = ?", (produto_id,))
                stock_disp = int(cursor.fetchone()[0])
                if quantidade > stock_disp:
                    raise ValueError(f"Stock insuficiente! Disponível atualmente: {stock_disp}.")
                cursor.execute(
                    "UPDATE dbo.Produtos SET stock_atual = stock_atual - ? WHERE id = ?",
                    (quantidade, produto_id)
                )

            cursor.execute(
                """
                INSERT INTO dbo.MovimentacoesStock (produto_id, tipo, quantidade, motivo, data_movimento)
                VALUES (?, ?, ?, ?, ?)
                """,
                (produto_id, tipo, quantidade, motivo.strip() or None, data_mov)
            )
            conn.commit()
        except Exception:
            conn.rollback()
            raise

st.title("📦 Controlo de Stock e Quebras")
st.caption(f"Base ativa: **{os.getenv('SQL_DATABASE')}** • Entradas, saídas e registo de perdas em Kz")

try:
    df_prod = carregar_produtos()
    df_mov = carregar_movimentacoes()
except Exception as e:
    st.error(f"Erro ao ligar à base de dados (já executaste o script SQL de Stock no SSMS?): {e}")
    st.stop()

# --- KPIs de Stock ---
total_itens_stock = int(df_prod["stock_atual"].sum()) if not df_prod.empty else 0
alertas_baixo = int((df_prod["stock_atual"] <= df_prod["stock_minimo"]).sum()) if not df_prod.empty else 0
qtd_quebras = int(df_mov.loc[df_mov["Tipo"] == "Quebra", "Qtd"].sum()) if not df_mov.empty else 0
valor_quebras = float(df_mov.loc[df_mov["Tipo"] == "Quebra", "Valor_Estimado_Kz"].sum()) if not df_mov.empty else 0.0

c1, c2, c3, c4 = st.columns(4)
c1.metric("Unidades em Stock", f"{total_itens_stock}")
c2.metric("Produtos em Alerta (Baixo)", f"{alertas_baixo}")
c3.metric("Total de Quebras (Qtd)", f"{qtd_quebras}")
c4.metric("Perda Estimada (Quebras)", formatar_kz(valor_quebras))

st.markdown("---")

aba_atual, aba_registar, aba_historico = st.tabs([
    "Stock Atual",
    "Registar Entrada / Quebra",
    "Histórico de Movimentações"
])

with aba_atual:
    if df_prod.empty:
        st.info("Nenhum produto encontrado na tabela Produtos.")
    else:
        df_show = df_prod.copy()
        df_show["Estado"] = df_show.apply(
            lambda r: "🔴 Baixo" if r["stock_atual"] <= r["stock_minimo"] else "🟢 Normal",
            axis=1
        )
        df_show["Valor_Stock_Kz"] = (df_show["stock_atual"] * df_show["preco_atual"]).apply(formatar_kz)
        df_show["preco_atual"] = df_show["preco_atual"].apply(formatar_kz)
        df_show.columns = ["ID", "Produto", "Categoria", "Preço Atual", "Stock Atual", "Stock Mín.", "Estado", "Valor em Stock"]
        st.dataframe(df_show, use_container_width=True, hide_index=True)

with aba_registar:
    if df_prod.empty:
        st.warning("Cadastre produtos primeiro.")
    else:
        opcoes_prod = {
            f"{row['nome']} (Stock atual: {int(row['stock_atual'])})": int(row["id"])
            for _, row in df_prod.iterrows()
        }
        with st.form("form_mov_stock", clear_on_submit=True):
            col_a, col_b = st.columns(2)
            with col_a:
                prod_label = st.selectbox("Produto:", list(opcoes_prod.keys()))
                tipo_mov = st.selectbox("Tipo de Movimentação:", ["Entrada", "Quebra", "Saída"])
                quantidade = st.number_input("Quantidade:", min_value=1, value=1, step=1)
            with col_b:
                data_mov = st.date_input("Data:", value=date.today())
                motivo = st.text_input(
                    "Motivo / Observação:",
                    placeholder="Ex: Compra de 2 caixas no mercado / Produto deteriorado"
                )

            if st.form_submit_button("💾 Registar Movimentação", type="primary"):
                try:
                    registar_movimentacao(
                        produto_id=opcoes_prod[prod_label],
                        tipo=tipo_mov,
                        quantidade=int(quantidade),
                        motivo=motivo,
                        data_mov=data_mov
                    )
                    st.success(f"**{tipo_mov}** de **{quantidade}** unidade(s) registada com sucesso!")
                    st.rerun()
                except Exception as e:
                    st.error(f"Erro ao registar: {e}")

with aba_historico:
    if df_mov.empty:
        st.info("Ainda não existem movimentações registadas.")
    else:
        df_hist = df_mov.copy()
        df_hist["Valor_Estimado_Kz"] = df_hist["Valor_Estimado_Kz"].apply(formatar_kz)
        st.dataframe(df_hist, use_container_width=True, hide_index=True)