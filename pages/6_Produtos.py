import os
from datetime import date
import pandas as pd
import pyodbc
import streamlit as st
from dotenv import load_dotenv

load_dotenv(override=True)

st.set_page_config(
    page_title="Produtos e Preços - Hortifrúti",
    page_icon="🏷️",
    layout="wide"
)

UNIDADES_VALIDAS = ["Kg", "Saco", "Caixa", "Kit", "Unidade", "Lote"]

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
            SELECT id, nome, categoria, unidade, preco_atual, custo_unitario, stock_atual, stock_minimo
            FROM dbo.Produtos
            ORDER BY categoria, nome
            """,
            conn
        )

def adicionar_produto(
    nome: str,
    categoria: str,
    unidade: str,
    preco_atual: float,
    custo_unitario: float,
    stock_inicial: int,
    stock_minimo: int
):
    with pyodbc.connect(obter_string_conexao()) as conn:
        cursor = conn.cursor()
        try:
            cursor.execute(
                """
                INSERT INTO dbo.Produtos (nome, categoria, unidade, preco_atual, custo_unitario, stock_atual, stock_minimo)
                OUTPUT INSERTED.id
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    nome.strip(),
                    categoria.strip(),
                    unidade,
                    float(preco_atual),
                    float(custo_unitario),
                    int(stock_inicial),
                    int(stock_minimo)
                )
            )
            novo_id = int(cursor.fetchone()[0])

            if stock_inicial > 0:
                cursor.execute(
                    """
                    INSERT INTO dbo.MovimentacoesStock (produto_id, tipo, quantidade, motivo, data_movimento)
                    VALUES (?, N'Entrada', ?, N'Stock inicial (novo produto)', ?)
                    """,
                    (novo_id, int(stock_inicial), date.today())
                )
            conn.commit()
            return novo_id
        except Exception:
            conn.rollback()
            raise

def atualizar_produto(
    produto_id: int,
    nome: str,
    categoria: str,
    unidade: str,
    preco_atual: float,
    custo_unitario: float,
    stock_minimo: int
):
    with pyodbc.connect(obter_string_conexao()) as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            UPDATE dbo.Produtos
            SET nome = ?,
                categoria = ?,
                unidade = ?,
                preco_atual = ?,
                custo_unitario = ?,
                stock_minimo = ?
            WHERE id = ?
            """,
            (
                nome.strip(),
                categoria.strip(),
                unidade,
                float(preco_atual),
                float(custo_unitario),
                int(stock_minimo),
                int(produto_id)
            )
        )
        conn.commit()

st.title("🏷️ Gestão de Produtos e Preços")
st.caption(f"Base ativa: **{os.getenv('SQL_DATABASE')}** • Atualize preços, custos, unidades e cadastre novos produtos em Kz")

try:
    df_prod = carregar_produtos()
except Exception as e:
    st.error(f"Erro ao ligar à base de dados (já executaste os ALTER TABLE de 'unidade' e 'custo_unitario' no SSMS?): {e}")
    st.stop()

aba_lista, aba_novo, aba_editar = st.tabs([
    "Catálogo Atual",
    "Adicionar Novo Produto",
    "Editar Preço / Dados"
])

# --- ABA 1: Catálogo ---
with aba_lista:
    if df_prod.empty:
        st.info("Ainda não existem produtos registados.")
    else:
        df_show = df_prod.copy()
        df_show["preco_atual"] = df_show["preco_atual"].apply(formatar_kz)
        df_show["custo_unitario"] = df_show["custo_unitario"].apply(formatar_kz)
        df_show.columns = [
            "ID",
            "Produto",
            "Categoria",
            "Unidade",
            "Preço Atual (Kz)",
            "Custo Unit. (Kz)",
            "Stock Atual",
            "Stock Mínimo"
        ]
        st.dataframe(df_show, use_container_width=True, hide_index=True)

# --- ABA 2: Novo Produto ---
with aba_novo:
    categorias_existentes = sorted(df_prod["categoria"].dropna().unique().tolist()) if not df_prod.empty else []
    sugestoes_cat = list(dict.fromkeys(categorias_existentes + ["Cebolas", "Tubérculos", "Citrinos", "Kits Processados"]))

    with st.form("form_novo_produto", clear_on_submit=True):
        col1, col2 = st.columns(2)
        with col1:
            nome_novo = st.text_input("Nome do produto *", placeholder="Ex: Kit Sopa Pronta (1 kg)")
            cat_opcao = st.selectbox("Categoria:", sugestoes_cat + ["Outra (escrever)"])
            cat_outra = st.text_input("Se escolheu 'Outra', escreva o nome da categoria:")
            unidade_nova = st.selectbox("Unidade de venda:", UNIDADES_VALIDAS)
        with col2:
            preco_novo = st.number_input("Preço de venda (Kz) *", min_value=0.0, value=0.0, step=100.0)
            custo_novo = st.number_input("Custo unitário (Kz):", min_value=0.0, value=0.0, step=100.0)
            stock_ini = st.number_input("Stock inicial:", min_value=0, value=0, step=1)
            stock_min = st.number_input("Stock mínimo para alerta:", min_value=0, value=5, step=1)

        if st.form_submit_button("✅ Cadastrar Produto", type="primary"):
            categoria_final = cat_outra.strip() if cat_opcao == "Outra (escrever)" else cat_opcao
            if not nome_novo.strip():
                st.warning("Informe o nome do produto.")
            elif not categoria_final:
                st.warning("Informe a categoria do produto.")
            elif preco_novo <= 0:
                st.warning("O preço deve ser maior que zero.")
            else:
                try:
                    novo_id = adicionar_produto(
                        nome_novo,
                        categoria_final,
                        unidade_nova,
                        preco_novo,
                        custo_novo,
                        stock_ini,
                        stock_min
                    )
                    st.success(f"Produto **#{novo_id} — {nome_novo} ({unidade_nova})** cadastrado com sucesso!")
                    st.rerun()
                except Exception as e:
                    st.error(f"Erro ao cadastrar produto: {e}")

# --- ABA 3: Editar Produto ---
with aba_editar:
    if df_prod.empty:
        st.info("Não existem produtos para editar.")
    else:
        opcoes_edit = {
            f"#{int(r['id'])} — {r['nome']} [{r['unidade']}] ({formatar_kz(float(r['preco_atual']))})": r
            for _, r in df_prod.iterrows()
        }
        escolha = st.selectbox("Selecione o produto para editar:", list(opcoes_edit.keys()))
        reg = opcoes_edit[escolha]

        with st.form("form_editar_produto"):
            col_a, col_b = st.columns(2)
            with col_a:
                edit_nome = st.text_input("Nome do produto:", value=str(reg["nome"]))
                edit_cat = st.text_input("Categoria:", value=str(reg["categoria"] or ""))
                idx_un = UNIDADES_VALIDAS.index(reg["unidade"]) if reg["unidade"] in UNIDADES_VALIDAS else 0
                edit_unidade = st.selectbox("Unidade de venda:", UNIDADES_VALIDAS, index=idx_un)
            with col_b:
                edit_preco = st.number_input(
                    "Novo preço atual (Kz):",
                    min_value=0.0,
                    value=float(reg["preco_atual"]),
                    step=100.0
                )
                edit_custo = st.number_input(
                    "Custo unitário (Kz):",
                    min_value=0.0,
                    value=float(reg["custo_unitario"]),
                    step=100.0
                )
                edit_min = st.number_input(
                    "Stock mínimo:",
                    min_value=0,
                    value=int(reg["stock_minimo"]),
                    step=1
                )

            if st.form_submit_button("💾 Guardar Alterações", type="primary"):
                if not edit_nome.strip():
                    st.warning("O nome do produto não pode ficar vazio.")
                else:
                    try:
                        atualizar_produto(
                            produto_id=int(reg["id"]),
                            nome=edit_nome,
                            categoria=edit_cat,
                            unidade=edit_unidade,
                            preco_atual=edit_preco,
                            custo_unitario=edit_custo,
                            stock_minimo=edit_min
                        )
                        st.success(f"Produto **#{int(reg['id'])} — {edit_nome} [{edit_unidade}]** atualizado com sucesso!")
                        st.rerun()
                    except Exception as e:
                        st.error(f"Erro ao atualizar produto: {e}")