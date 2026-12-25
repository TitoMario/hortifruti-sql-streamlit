# Plataforma de Gestão do Hortifrúti

Sistema completo de gestão operacional e análise inteligente para negócios de hortifrúti, desenvolvido com **Python**, **Streamlit**, **Google Gemini API** e **Supabase (PostgreSQL)**. Integra o acompanhamento de vendas em tempo real, controlo de stock e gestão de quebras com **consultas SQL em linguagem natural** e **análise de sentimento do cliente**.

---

## Funcionalidades Principais

- **Vendas em Tempo Real:** Acompanhamento contínuo dos registos comerciais para visibilidade imediata do desempenho diário.
- **Controlo de Stock:** Monitorização das quantidades disponíveis de produtos (`produtos`), ajudando a evitar ruturas e a melhorar a reposição.
- **Gestão de Quebras:** Registo e acompanhamento de perdas e desperdícios de produtos perecíveis para proteger a margem operacional.
- **Consultas SQL em Linguagem Natural (IA):** Permite fazer perguntas diretas sobre vendas, stock, clientes ou quebras; a IA gera e executa a consulta SQL automaticamente e devolve uma resposta clara na hora.
- **Análise de Sentimento do Cliente:** Avaliação automática do feedback e da perceção dos clientes em relação aos produtos e ao atendimento.

---

## Tecnologias Utilizadas

- **Interface & Deploy:** Streamlit / Streamlit Cloud
- **Inteligência Artificial:** Google Gemini API (Text-to-SQL e Análise de Sentimento)
- **Base de Dados:** Supabase (PostgreSQL)
- **Linguagem:** Python

---

## Principais Entidades da Base de Dados

A aplicação utiliza uma base de dados relacional no Supabase (PostgreSQL) com foco nas seguintes tabelas principais:

- `clientes` — registo e identificação dos clientes da operação;
- `produtos` — catálogo de itens de hortifrúti e dados de stock;
- `vendas` — histórico e registo em tempo real das transações comerciais.

---

## Como Executar Localmente

1. **Clonar o repositório e ativar o ambiente virtual:**
   ```bash
   git clone https://github.com/TitoMario/hortifruti-sql-streamlit.git
   cd hortifruti-sql-streamlit
   python -m venv venv
   ```
   - PowerShell: `.\venv\Scripts\Activate.ps1`
   - CMD: `venv\Scripts\activate.bat`

2. **Instalar as dependências:**
   ```bash
   pip install -r requirements.txt
   ```

3. **Configurar as variáveis de ambiente (`.env`):**
   ```env
   GEMINI_API_KEY=a_tua_chave_gemini
   DATABASE_URL=postgresql://postgres.SEU_PROJECT_REF:TUA_SENHA@aws-0-eu-west-1.pooler.supabase.com:5432/postgres?sslmode=require
   ```

4. **Iniciar a aplicação:**
   ```bash
   python -m streamlit run app.py
   ```

---

## Deploy no Streamlit Cloud

1. Envia o código para o GitHub (garantindo que `.env` e `venv/` estão no `.gitignore`).
2. Acede a `share.streamlit.io` e seleciona `app.py` como ficheiro principal.
3. Em **Settings → Secrets**, adiciona:
   ```toml
   GEMINI_API_KEY = "a_tua_chave_gemini"
   DATABASE_URL = "postgresql://postgres.SEU_PROJECT_REF:TUA_SENHA@aws-0-eu-west-1.pooler.supabase.com:5432/postgres?sslmode=require"
   ```

---

## Documentação Completa

Podes consultar a documentação técnica detalhada aqui:
[Documentação Técnica (PDF)](Documentação%20Técnica%20-%20Plataforma%20de%20Gestão%20do%20Hortifrúti.pdf)

---

## Autor

Desenvolvido por **Nelson Tito Mário** ([GitHub: TitoMario](https://github.com/TitoMario)).
