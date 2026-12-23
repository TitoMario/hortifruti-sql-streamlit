import os
import urllib.parse
import pandas as pd
import psycopg2
import streamlit as st
from dotenv import load_dotenv

load_dotenv(override=True)

st.set_page_config(
    page_title="Dashboard - Hortifrúti",
    page_icon="📊",
    layout="wide"
)

def obter_conexao():
    database_url = os.getenv("DATABASE_URL") or st.secrets.get("DATABASE_URL")
    if not database_url:
        raise ValueError("DATABASE_URL não encontrada no .env nem nos Segredos do Streamlit Cloud.")
    return psycopg2.connect(database_url)

def formatar_kz(valor: float) -> str:
    if pd.isna(valor):
        valor = 0.0
    return f"{float(valor):,.2f} Kz".replace(",", "X").replace(".", ",").replace("X", ".")

def consultar_df(sql: str, params: tuple = ()) -> pd.DataFrame:
    with obter_conexao() as conn:
        return pd.read_sql(sql, conn, params=params)

st.title("📊 Painel de Indicadores — Hortifrúti")
st.caption("Base ativa: **Supabase (PostgreSQL)** • Valores em Kwanzas (Kz / AOA)")

# Filtro de dias para considerar um cliente inativo
with st.sidebar:
    st.header("Filtros do Painel")
    dias_inatividade = st.slider(
        "Considerar cliente inativo após (dias):",
        min_value=7,
        max_value=90,
        value=30,
        step=1
    )
    if st.button("🔄 Atualizar Dados", use_container_width=True):
        st.rerun()

try:
    # 1. KPIs Principais
    df_kpis = consultar_df("""
        SELECT
            COALESCE(SUM(CASE WHEN v.data_venda::date = CURRENT_DATE THEN iv.total ELSE 0 END), 0) AS vendas_hoje,
            COALESCE(SUM(CASE WHEN EXTRACT(MONTH FROM v.data_venda) = EXTRACT(MONTH FROM CURRENT_DATE)
                               AND EXTRACT(YEAR FROM v.data_venda) = EXTRACT(YEAR FROM CURRENT_DATE)
                              THEN iv.total ELSE 0 END), 0) AS vendas_mes,
            COUNT(DISTINCT CASE WHEN EXTRACT(MONTH FROM v.data_venda) = EXTRACT(MONTH FROM CURRENT_DATE)
                                 AND EXTRACT(YEAR FROM v.data_venda) = EXTRACT(YEAR FROM CURRENT_DATE)
                                THEN v.id END) AS num_vendas_mes,
            COALESCE(SUM(iv.total), 0) AS faturamento_total,
            COUNT(DISTINCT v.id) AS total_vendas
        FROM vendas v
        LEFT JOIN itensvenda iv ON iv.venda_id = v.id
    """)

    vendas_hoje = float(df_kpis.loc[0, "vendas_hoje"] or 0)
    vendas_mes = float(df_kpis.loc[0, "vendas_mes"] or 0)
    num_vendas_mes = int(df_kpis.loc[0, "num_vendas_mes"] or 0)
    faturamento_total = float(df_kpis.loc[0, "faturamento_total"] or 0)
    total_vendas = int(df_kpis.loc[0, "total_vendas"] or 0)
    ticket_medio = (faturamento_total / total_vendas) if total_vendas > 0 else 0.0

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Vendas de Hoje", formatar_kz(vendas_hoje))
    c2.metric("Total do Mês Atual", formatar_kz(vendas_mes))
    c3.metric("Pedidos no Mês", f"{num_vendas_mes}")
    c4.metric("Ticket Médio Geral", formatar_kz(ticket_medio))

    # 1.1 KPIs de Custo e Margem de Lucro Real
    df_lucro = consultar_df("""
        SELECT
            COALESCE(SUM(iv.total), 0) AS receita,
            COALESCE(SUM(iv.quantidade * iv.custo_unitario), 0) AS custo_total
        FROM itensvenda iv
    """)
    receita_total = float(df_lucro.loc[0, "receita"] or 0)
    custo_total = float(df_lucro.loc[0, "custo_total"] or 0)
    lucro_bruto = receita_total - custo_total
    margem_pct = (lucro_bruto / receita_total * 100) if receita_total > 0 else 0.0

    l1, l2, l3 = st.columns(3)
    l1.metric("Custo Total (Histórico)", formatar_kz(custo_total))
    l2.metric("Lucro Bruto Estimado", formatar_kz(lucro_bruto))
    l3.metric("Margem Média", f"{margem_pct:.1f}%")

    st.markdown("---")

    # 2. Evolução de Vendas por Dia e Faturamento por Categoria
    col_evol, col_cat = st.columns([2, 1])

    with col_evol:
        st.subheader("📈 Evolução de Vendas (por dia)")
        df_dias = consultar_df("""
            SELECT
                TO_CHAR(v.data_venda, 'YYYY-MM-DD') AS "Data",
                SUM(iv.total) AS "Total_Kz"
            FROM vendas v
            INNER JOIN itensvenda iv ON iv.venda_id = v.id
            GROUP BY v.data_venda
            ORDER BY v.data_venda
        """)
        if df_dias.empty:
            st.info("Ainda não existem vendas registadas.")
        else:
            st.line_chart(df_dias.set_index("Data")["Total_Kz"])

    with col_cat:
        st.subheader("🧺 Vendas por Categoria")
        df_cat = consultar_df("""
            SELECT
                COALESCE(p.categoria, 'Sem categoria') AS "Categoria",
                SUM(iv.total) AS "Total_Kz"
            FROM itensvenda iv
            INNER JOIN produtos p ON p.id = iv.produto_id
            GROUP BY p.categoria
            ORDER BY "Total_Kz" DESC
        """)
        if df_cat.empty:
            st.info("Sem dados por categoria.")
        else:
            st.bar_chart(df_cat.set_index("Categoria")["Total_Kz"])

    st.markdown("---")

    # 3. Top 5 Produtos e Top 5 Clientes
    col_prod, col_cli = st.columns(2)

    with col_prod:
        st.subheader("🏆 Top 5 Produtos (em Faturamento)")
        df_top_prod = consultar_df("""
            SELECT
                p.nome AS "Produto",
                SUM(iv.quantidade) AS "Qtd_Vendida",
                SUM(iv.total) AS "Total_Kz"
            FROM itensvenda iv
            INNER JOIN produtos p ON p.id = iv.produto_id
            GROUP BY p.nome
            ORDER BY "Total_Kz" DESC
            LIMIT 5
        """)
        if df_top_prod.empty:
            st.info("Sem vendas de produtos ainda.")
        else:
            df_top_prod["Total_Kz"] = df_top_prod["Total_Kz"].apply(formatar_kz)
            st.dataframe(df_top_prod, use_container_width=True, hide_index=True)

    with col_cli:
        st.subheader("⭐ Top 5 Clientes")
        df_top_cli = consultar_df("""
            SELECT
                c.nome AS "Cliente",
                COUNT(DISTINCT v.id) AS "Pedidos",
                SUM(iv.total) AS "Total_Gasto_Kz"
            FROM clientes c
            INNER JOIN vendas v ON v.cliente_id = c.id
            INNER JOIN itensvenda iv ON iv.venda_id = v.id
            GROUP BY c.nome
            ORDER BY "Total_Gasto_Kz" DESC
            LIMIT 5
        """)
        if df_top_cli.empty:
            st.info("Sem compras de clientes ainda.")
        else:
            df_top_cli["Total_Gasto_Kz"] = df_top_cli["Total_Gasto_Kz"].apply(formatar_kz)
            st.dataframe(df_top_cli, use_container_width=True, hide_index=True)

    st.markdown("---")

    # 4. Clientes Inativos (para reativação via WhatsApp)
    st.subheader(f"💤 Clientes Inativos (sem compras há mais de {dias_inatividade} dias ou nunca compraram)")
    df_inativos = consultar_df("""
        SELECT
            c.id,
            c.nome AS "Cliente",
            c.telefone AS "Telefone",
            c.endereco AS "Endereco",
            MAX(v.data_venda) AS "Ultima_Compra",
            (CURRENT_DATE - MAX(v.data_venda)) AS "Dias_Sem_Comprar"
        FROM clientes c
        LEFT JOIN vendas v ON v.cliente_id = c.id
        GROUP BY c.id, c.nome, c.telefone, c.endereco
        HAVING MAX(v.data_venda) IS NULL
            OR (CURRENT_DATE - MAX(v.data_venda)) >= %s
        ORDER BY "Ultima_Compra" ASC NULLS FIRST
    """, params=(dias_inatividade,))

    if df_inativos.empty:
        st.success("Ótimo! Todos os clientes compraram recentemente.")
    else:
        for _, row in df_inativos.iterrows():
            col_info, col_btn = st.columns([3, 1])
            with col_info:
                ultima = "Nunca comprou" if pd.isna(row["Ultima_Compra"]) else f"Última compra: {row['Ultima_Compra']} ({int(row['Dias_Sem_Comprar'])} dias)"
                st.markdown(f"**{row['Cliente']}** — {row['Endereco'] or 'Sem endereço'} • *{ultima}*")
            with col_btn:
                tel_limpo = "".join(filter(str.isdigit, str(row["Telefone"] or "")))
                if tel_limpo:
                    if len(tel_limpo) == 9:
                        tel_limpo = "244" + tel_limpo
                    msg = f"Olá {row['Cliente']}! Temos produtos frescos de hortifrúti disponíveis hoje para entrega. Quer ver a nossa lista e os preços em Kz?"
                    url_wpp = f"https://wa.me/{tel_limpo}?text={urllib.parse.quote(msg)}"
                    st.link_button("📲 Reativar no WhatsApp", url_wpp, use_container_width=True)
                else:
                    st.caption("Sem telefone")

except Exception as e:
    st.error(f"Erro ao carregar os indicadores da base de dados: {e}")
