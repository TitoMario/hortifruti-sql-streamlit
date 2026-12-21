import os
from datetime import date
import pandas as pd
import pyodbc
import streamlit as st
from dotenv import load_dotenv

load_dotenv(override=True)

st.set_page_config(
    page_title="Entregas e Pagamentos - Hortifrúti",
    page_icon="🚚",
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

def carregar_entregas(data_filtro: date | None, filtro_entrega: str, filtro_pagamento: str) -> pd.DataFrame:
    query = """
        SELECT
            v.id AS Venda_ID,
            v.data_venda AS Data,
            c.nome AS Cliente,
            c.telefone AS Telefone,
            COALESCE(NULLIF(v.zona_entrega, ''), c.endereco, 'Não definida') AS Zona,
            COALESCE(SUM(iv.total), 0) AS Subtotal_Produtos,
            v.taxa_entrega AS Taxa_Entrega,
            COALESCE(SUM(iv.total), 0) + v.taxa_entrega AS Total_Geral,
            v.status_pagamento AS Status_Pagamento,
            COALESCE(v.metodo_pagamento, '-') AS Metodo_Pagamento,
            v.status_entrega AS Status_Entrega
        FROM dbo.Vendas v
        INNER JOIN dbo.Clientes c ON c.id = v.cliente_id
        LEFT JOIN dbo.ItensVenda iv ON iv.venda_id = v.id
        WHERE 1=1
    """
    params = []
    if data_filtro is not None:
        query += " AND CAST(v.data_venda AS date) = ?"
        params.append(data_filtro)
    if filtro_entrega != "Todos":
        query += " AND v.status_entrega = ?"
        params.append(filtro_entrega)
    if filtro_pagamento != "Todos":
        query += " AND v.status_pagamento = ?"
        params.append(filtro_pagamento)

    query += """
        GROUP BY
            v.id, v.data_venda, c.nome, c.telefone,
            v.zona_entrega, c.endereco, v.taxa_entrega,
            v.status_pagamento, v.metodo_pagamento, v.status_entrega
        ORDER BY Zona ASC, v.id DESC
    """
    with pyodbc.connect(obter_string_conexao()) as conn:
        return pd.read_sql(query, conn, params=params)

def atualizar_venda(venda_id: int, status_pagamento: str, metodo_pagamento: str, status_entrega: str, taxa_entrega: float, zona_entrega: str):
    with pyodbc.connect(obter_string_conexao()) as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            UPDATE dbo.Vendas
            SET status_pagamento = ?,
                metodo_pagamento = ?,
                status_entrega   = ?,
                taxa_entrega     = ?,
                zona_entrega     = ?
            WHERE id = ?
            """,
            (status_pagamento, metodo_pagamento, status_entrega, taxa_entrega, zona_entrega.strip(), venda_id)
        )
        conn.commit()

st.title("🚚 Gestão de Entregas e Pagamentos")
st.caption(f"Base ativa: **{os.getenv('SQL_DATABASE')}** • Organização de rotas por zona em Luanda")

with st.sidebar:
    st.header("Filtros")
    filtrar_por_data = st.checkbox("Filtrar por data específica", value=False)
    data_selecionada = st.date_input("Data:", value=date.today()) if filtrar_por_data else None
    filtro_entrega = st.selectbox("Estado da Entrega:", ["Todos", "Pendente", "Em rota", "Entregue"])
    filtro_pagamento = st.selectbox("Estado do Pagamento:", ["Todos", "Pendente", "Pago"])

try:
    df = carregar_entregas(data_selecionada, filtro_entrega, filtro_pagamento)
except Exception as e:
    st.error(f"Erro ao carregar entregas (já executaste o ALTER TABLE no SSMS?): {e}")
    st.stop()

# --- KPIs rápidos ---
total_pedidos = len(df)
pendentes_entrega = int((df["Status_Entrega"] != "Entregue").sum()) if not df.empty else 0
valor_a_receber = float(df.loc[df["Status_Pagamento"] == "Pendente", "Total_Geral"].sum()) if not df.empty else 0.0
valor_recebido = float(df.loc[df["Status_Pagamento"] == "Pago", "Total_Geral"].sum()) if not df.empty else 0.0

c1, c2, c3, c4 = st.columns(4)
c1.metric("Pedidos Listados", f"{total_pedidos}")
c2.metric("Por Entregar", f"{pendentes_entrega}")
c3.metric("Por Receber", formatar_kz(valor_a_receber))
c4.metric("Já Recebido", formatar_kz(valor_recebido))

st.markdown("---")

if df.empty:
    st.info("Nenhum pedido encontrado com os filtros atuais.")
else:
    aba_tabela, aba_rota, aba_atualizar = st.tabs([
        "Lista Geral",
        "Rota Agrupada por Zona",
        "Atualizar Pedido"
    ])

    with aba_tabela:
        df_show = df.copy()
        for col in ["Subtotal_Produtos", "Taxa_Entrega", "Total_Geral"]:
            df_show[col] = df_show[col].apply(formatar_kz)
        st.dataframe(df_show, use_container_width=True, hide_index=True)

    with aba_rota:
        st.markdown("**Resumo pronto para copiar e enviar ao estafeta/motoboy:**")
        linhas_rota = []
        for zona, grupo in df[df["Status_Entrega"] != "Entregue"].groupby("Zona"):
            linhas_rota.append(f"📍 {zona} ({len(grupo)} entrega(s))")
            for _, row in grupo.iterrows():
                pag = "PAGO" if row["Status_Pagamento"] == "Pago" else f"COBRAR {formatar_kz(row['Total_Geral'])}"
                linhas_rota.append(f"   • Pedido #{row['Venda_ID']} — {row['Cliente']} ({row['Telefone'] or 's/ tel.'}) [{pag}]")
            linhas_rota.append("")
        if linhas_rota:
            st.code("\n".join(linhas_rota), language="text")
        else:
            st.success("Todas as entregas filtradas já estão concluídas!")

    with aba_atualizar:
        opcoes = {
            f"#{row['Venda_ID']} — {row['Cliente']} ({row['Zona']}) • {formatar_kz(row['Total_Geral'])}": row
            for _, row in df.iterrows()
        }
        escolha = st.selectbox("Selecione o pedido para atualizar:", list(opcoes.keys()))
        reg = opcoes[escolha]

        with st.form("form_atualizar_entrega"):
            col_a, col_b = st.columns(2)
            with col_a:
                idx_pag = 0 if reg["Status_Pagamento"] == "Pendente" else 1
                novo_status_pag = st.selectbox("Estado do Pagamento:", ["Pendente", "Pago"], index=idx_pag)
                metodos = ["-", "Multicaixa Express", "Transferência Bancária", "BNI Kiwi", "Dinheiro"]
                idx_met = metodos.index(reg["Metodo_Pagamento"]) if reg["Metodo_Pagamento"] in metodos else 0
                novo_metodo = st.selectbox("Método de Pagamento:", metodos, index=idx_met)
                nova_taxa = st.number_input("Taxa de Entrega (Kz):", min_value=0.0, value=float(reg["Taxa_Entrega"]), step=500.0)

            with col_b:
                estados_ent = ["Pendente", "Em rota", "Entregue"]
                idx_ent = estados_ent.index(reg["Status_Entrega"]) if reg["Status_Entrega"] in estados_ent else 0
                novo_status_ent = st.selectbox("Estado da Entrega:", estados_ent, index=idx_ent)
                nova_zona = st.text_input("Zona / Bairro:", value=str(reg["Zona"]))

            if st.form_submit_button("💾 Guardar Alterações", type="primary"):
                try:
                    atualizar_venda(
                        venda_id=int(reg["Venda_ID"]),
                        status_pagamento=novo_status_pag,
                        metodo_pagamento=None if novo_metodo == "-" else novo_metodo,
                        status_entrega=novo_status_ent,
                        taxa_entrega=float(nova_taxa),
                        zona_entrega=nova_zona
                    )
                    st.success(f"Pedido **#{reg['Venda_ID']}** atualizado com sucesso!")
                    st.rerun()
                except Exception as e:
                    st.error(f"Erro ao atualizar: {e}")