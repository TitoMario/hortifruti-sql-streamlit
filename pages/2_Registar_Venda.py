import os
import urllib.parse
from datetime import date
import pandas as pd
import psycopg2
import streamlit as st
from dotenv import load_dotenv

load_dotenv(override=True)

st.set_page_config(
    page_title="Registar Venda - Hortifrúti",
    page_icon="🛒",
    layout="wide"
)

def obter_conexao():
    database_url = os.getenv("DATABASE_URL") or st.secrets.get("DATABASE_URL")
    if not database_url:
        raise ValueError("DATABASE_URL não encontrada no .env nem nos Segredos do Streamlit Cloud.")
    return psycopg2.connect(database_url)

def carregar_clientes() -> pd.DataFrame:
    with obter_conexao() as conn:
        return pd.read_sql("SELECT id, nome, telefone, endereco FROM clientes ORDER BY nome", conn)

def carregar_produtos() -> pd.DataFrame:
    with obter_conexao() as conn:
        return pd.read_sql(
            """
            SELECT id, nome, categoria, preco_atual, custo_unitario, stock_atual
            FROM produtos
            ORDER BY nome
            """,
            conn
        )

def cadastrar_cliente(nome: str, telefone: str, endereco: str, genero: str) -> int:
    with obter_conexao() as conn:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO clientes (nome, telefone, endereco, genero)
                VALUES (%s, %s, %s, %s)
                RETURNING id
                """,
                (nome.strip(), telefone.strip(), endereco.strip(), genero)
            )
            novo_id = cursor.fetchone()[0]
        conn.commit()
        return int(novo_id)

def gravar_venda(cliente_id: int, data_venda: date, itens: list[dict]) -> int:
    with obter_conexao() as conn:
        try:
            with conn.cursor() as cursor:
                # 1. Valida stock suficiente para todos os itens antes de gravar
                for item in itens:
                    cursor.execute(
                        "SELECT stock_atual FROM produtos WHERE id = %s",
                        (item["produto_id"],)
                    )
                    row = cursor.fetchone()
                    if not row:
                        raise ValueError(f"Produto '{item['nome']}' não encontrado.")
                    stock_disp = int(row[0])
                    if item["quantidade"] > stock_disp:
                        raise ValueError(
                            f"Stock insuficiente para '{item['nome']}'. "
                            f"Pedido: {item['quantidade']} | Disponível: {stock_disp}."
                        )

                # 2. Cria a venda (incluindo colunas NOT NULL com valores iniciais)
                cursor.execute(
                    """
                    INSERT INTO vendas (cliente_id, data_venda, status_pagamento, status_entrega, taxa_entrega)
                    VALUES (%s, %s, 'Pendente', 'Pendente', 0.00)
                    RETURNING id
                    """,
                    (cliente_id, data_venda)
                )
                venda_id = int(cursor.fetchone()[0])

                # 3. Insere os itens (com custo_unitario histórico), abate no stock e regista a movimentação de Saída
                for item in itens:
                    cursor.execute(
                        """
                        INSERT INTO itensvenda (venda_id, produto_id, quantidade, preco_unitario, custo_unitario, total)
                        VALUES (%s, %s, %s, %s, %s, %s)
                        """,
                        (
                            venda_id,
                            item["produto_id"],
                            item["quantidade"],
                            item["preco_unitario"],
                            item["custo_unitario"],
                            item["total"],
                        )
                    )
                    cursor.execute(
                        "UPDATE produtos SET stock_atual = stock_atual - %s WHERE id = %s",
                        (item["quantidade"], item["produto_id"])
                    )
                    cursor.execute(
                        """
                        INSERT INTO movimentacoesstock (produto_id, tipo, quantidade, motivo, data_movimento)
                        VALUES (%s, 'Saída', %s, %s, %s)
                        """,
                        (item["produto_id"], item["quantidade"], f"Venda #{venda_id}", data_venda)
                    )

            conn.commit()
            return venda_id
        except Exception:
            conn.rollback()
            raise

def formatar_kz(valor: float) -> str:
    return f"{valor:,.2f} Kz".replace(",", "X").replace(".", ",").replace("X", ".")

def gerar_resumo_whatsapp(venda_id: int, nome_cliente: str, data_v: date, itens: list[dict], total_geral: float) -> str:
    linhas = [
        f"*Resumo do Pedido #{venda_id} — Hortifrúti*",
        f"Cliente: {nome_cliente}",
        f"Data: {data_v.strftime('%d/%m/%Y')}",
        "",
        "*Itens:*"
    ]
    for it in itens:
        linhas.append(f"- {it['quantidade']}x {it['nome']} ({formatar_kz(it['total'])})")
    linhas.extend([
        "",
        f"*Total: {formatar_kz(total_geral)}*",
        "Pagamento: Multicaixa Express ou Transferência Bancária.",
        "Obrigado pela preferência!"
    ])
    return "\n".join(linhas)

# Inicializa o carrinho na sessão
if "carrinho" not in st.session_state:
    st.session_state.carrinho = []

st.title("🛒 Registar Nova Venda")
st.caption("Base ativa: **Supabase (PostgreSQL)** • Registo direto com baixa automática de stock e custo histórico")

try:
    df_clientes = carregar_clientes()
    df_produtos = carregar_produtos()
except Exception as e:
    st.error(f"Erro ao ligar à base de dados: {e}")
    st.stop()

col_esq, col_dir = st.columns([1, 1])

# --- COLUNA ESQUERDA: Cliente e Data ---
with col_esq:
    st.subheader("1. Dados do Cliente")
    if not df_clientes.empty:
        opcoes_clientes = {
            f"{row['nome']} ({row['telefone'] or 'sem tel.'})": int(row["id"])
            for _, row in df_clientes.iterrows()
        }
        cliente_label = st.selectbox("Selecione o cliente:", list(opcoes_clientes.keys()))
        cliente_id = opcoes_clientes[cliente_label]
        cliente_info = df_clientes[df_clientes["id"] == cliente_id].iloc[0]
    else:
        st.warning("Ainda não existem clientes registados.")
        cliente_id = None
        cliente_info = None

    data_venda = st.date_input("Data da venda:", value=date.today())

    with st
