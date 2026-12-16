"""Painel de triagem de municípios para expansão de academias."""

import os
from decimal import Decimal

import altair as alt
import pandas as pd
import psycopg
import streamlit as st
from psycopg.rows import dict_row
from streamlit.errors import StreamlitSecretNotFoundError

VERDE = "#00736B"
CRITERIOS = (
    ("nota_populacao", "Tamanho de mercado", Decimal("0.40")),
    ("nota_crescimento", "Crescimento populacional", Decimal("0.35")),
    ("nota_pib_per_capita", "Atividade econômica por habitante", Decimal("0.25")),
)
SERIES = (
    ("meta_selic", "Meta Selic", "% a.a.", "Financiamento da abertura"),
    ("dolar_compra", "Dólar compra", "R$/US$", "Equipamentos com componentes importados"),
    ("ipca", "IPCA mensal", "%", "Pressão sobre custos operacionais"),
)
MESES = ("jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez")


def conexao_configurada():
    url = os.getenv("RADAR_DASHBOARD_DATABASE_URL")
    if url:
        return url
    try:
        return st.secrets.get("RADAR_DASHBOARD_DATABASE_URL")
    except StreamlitSecretNotFoundError:
        return None


@st.cache_data(ttl=300, show_spinner="Carregando dados do Radar…")
def carregar_dados():
    with psycopg.connect(conexao_configurada(), row_factory=dict_row, connect_timeout=10) as conn:
        with conn.transaction():
            conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
            municipios = conn.execute(
                """
                SELECT m.*, r.posicao, r.nota_populacao, r.nota_crescimento,
                       r.nota_pib_per_capita, r.nota_final
                FROM gold.indicadores_municipio m
                LEFT JOIN gold.ranking_expansao r USING (municipio_id)
                ORDER BY r.posicao NULLS LAST, m.municipio
                """
            ).fetchall()
            macro = conn.execute(
                """
                SELECT mes_referencia, indicador, valor, referencia_mais_recente, status
                FROM gold.contexto_macro
                ORDER BY mes_referencia
                """
            ).fetchall()
    return pd.DataFrame(municipios), pd.DataFrame(macro)


def numero(valor, casas=0):
    if pd.isna(valor):
        return "—"
    return f"{valor:,.{casas}f}".translate(str.maketrans(",.", ".,"))


def formato_mes(data):
    if pd.isna(data):
        return "—"
    return f"{MESES[data.month - 1]}/{data.year}"


def mostrar_ranking(dados):
    ranking = dados[dados["elegivel"] & dados["posicao"].notna()].head(5)
    st.subheader("Municípios prioritários")
    if ranking.empty:
        st.info("Nenhuma candidata elegível para os filtros selecionados.")
        return

    st.caption("As posições são do ranking geral de Minas Gerais.")
    tabela = pd.DataFrame(
        {
            "Posição": ranking["posicao"].astype("int64"),
            "Município": ranking["municipio"],
            "Região imediata": ranking["regiao_imediata"],
            "População": ranking["populacao_recente"].map(numero),
            "Crescimento a.a.": ranking["crescimento_anual_pct"].map(lambda v: f"{numero(v, 2)}%"),
            "PIB per capita": ranking["pib_per_capita_reais"].map(lambda v: f"R$ {numero(v, 2)}"),
            "Nota final": ranking["nota_final"].map(lambda v: numero(v, 2)),
        }
    )
    st.dataframe(tabela, hide_index=True, width="stretch", height=len(tabela) * 37 + 40)

    cidade = st.selectbox("Detalhar município", ranking["municipio"].tolist())
    dados_cidade = ranking.loc[ranking["municipio"] == cidade].iloc[0]
    contribuicoes = [
        (rotulo, dados_cidade[campo], dados_cidade[campo] * peso)
        for campo, rotulo, peso in CRITERIOS
    ]
    maior = max(contribuicoes, key=lambda linha: linha[2])
    st.markdown(f"**Maior contribuição em {cidade}** · {maior[0]} ({numero(maior[2], 2)} pontos)")
    st.caption(f"PIB municipal de {dados_cidade['ano_pib']} · R$ {numero(dados_cidade['pib_reais'], 2)}")
    origem = [
        f"{numero(dados_cidade['populacao_recente'])} hab. · {dados_cidade['ano_populacao_recente']}",
        f"{numero(dados_cidade['crescimento_anual_pct'], 2)}% a.a. · "
        f"{dados_cidade['ano_populacao_base']}–{dados_cidade['ano_populacao_recente']}",
        f"R$ {numero(dados_cidade['pib_per_capita_reais'], 2)} · {dados_cidade['ano_pib']}",
    ]
    detalhes = pd.DataFrame(
        {
            "Critério": [linha[0] for linha in contribuicoes],
            "Valor de origem": origem,
            "Peso": ["40%", "35%", "25%"],
            "Nota (0–100)": [numero(linha[1], 2) for linha in contribuicoes],
            "Pontos na nota final": [numero(linha[2], 2) for linha in contribuicoes],
        }
    )
    st.dataframe(detalhes, hide_index=True, width="stretch", height=155)


def mostrar_exclusoes(dados):
    excluidos = dados.loc[~dados["elegivel"], ["municipio", "regiao_imediata", "motivos_exclusao"]].copy()
    with st.expander(f"Motivos de exclusão ({len(excluidos)})"):
        if excluidos.empty:
            st.write("Nenhum município excluído no recorte.")
            return
        excluir = excluidos.sort_values("municipio").rename(
            columns={"municipio": "Município", "regiao_imediata": "Região imediata", "motivos_exclusao": "Motivo"}
        )
        excluir["Motivo"] = excluir["Motivo"].map(" · ".join)
        st.dataframe(excluir, hide_index=True, width="stretch", height=280)


def grafico_macro(serie, unidade):
    serie = serie.copy()
    serie["mes"] = pd.to_datetime(serie["mes_referencia"])
    serie["valor"] = serie["valor"].map(lambda v: float(v) if pd.notna(v) else None)
    serie["leitura"] = serie["valor"].map(lambda v: f"{numero(v, 2)} {unidade}")
    base = alt.Chart(serie).encode(
        x=alt.X("mes:T", title=None, axis=alt.Axis(format="%m/%y", tickCount=5, labelAngle=0)),
        y=alt.Y("valor:Q", title=unidade, scale=alt.Scale(zero=False)),
        tooltip=[
            alt.Tooltip("mes:T", title="Mês", format="%m/%Y"),
            alt.Tooltip("leitura:N", title="Valor"),
            alt.Tooltip("status:N", title="Situação"),
        ],
    )
    linha = base.mark_line(color=VERDE)
    pontos = base.mark_point(size=46).encode(
        color=alt.condition(alt.datum.status == "parcial", alt.value("#A65D16"), alt.value(VERDE))
    )
    return (linha + pontos).properties(height=165).configure_view(strokeWidth=0)


def mostrar_contexto(macro):
    st.subheader("Contexto econômico")
    if macro.empty:
        st.info("Séries econômicas indisponíveis nesta publicação.")
        return
    for coluna, (chave, titulo, unidade, finalidade) in zip(st.columns(3), SERIES):
        with coluna:
            serie = macro.loc[macro["indicador"] == chave].sort_values("mes_referencia")
            publicadas = serie.loc[serie["valor"].notna()]
            if serie.empty or publicadas.empty:
                st.metric(titulo, "—")
                st.caption("Aguardando dados.")
                continue
            atual = serie.iloc[-1]
            ultima = publicadas.iloc[-1]
            referencia = ultima["referencia_mais_recente"]
            referencia_fmt = formato_mes(referencia)
            if chave != "ipca" and pd.notna(referencia):
                referencia_fmt = referencia.strftime("%d/%m/%Y")
            valor_formatado = numero(ultima["valor"], 2)
            leitura = f"R$ {valor_formatado}" if chave == "dolar_compra" else f"{valor_formatado} {unidade}"
            st.metric(titulo, leitura)
            status = f"{formato_mes(atual['mes_referencia'])} {atual['status']}"
            st.caption(f"Última referência {referencia_fmt} · {status}")
            st.altair_chart(grafico_macro(serie, unidade))
            st.caption(finalidade)


def mostrar_metodologia():
    with st.expander("Metodologia e fontes"):
        st.write(
            "O Radar inclui municípios mineiros fora da Região Metropolitana de Belo Horizonte, "
            "com população entre 50 mil e 500 mil habitantes. A nota final soma os percentis de população, "
            "crescimento anualizado da população e PIB per capita, ponderados em 40%, 35% e 25%."
        )
        st.write(
            "Empates preservam a mesma nota por critério. Na nota final, prevalecem o maior crescimento, "
            "a maior população e, por último, o menor código do IBGE. O PIB per capita mede produção "
            "econômica por habitante. A análise de renda, concorrência e imóveis fica para a diligência."
        )
        st.markdown("[IBGE · População e PIB municipal](https://sidra.ibge.gov.br/) · [Banco Central · Séries temporais](https://dadosabertos.bcb.gov.br/)")


def main():
    st.set_page_config(page_title="Radar de Expansão", layout="wide")
    st.title("Radar de Expansão")
    st.write("Triagem de municípios para novas academias em Minas Gerais.")
    if not conexao_configurada():
        st.error("O acesso ao banco do Radar precisa ser configurado.")
        st.stop()
    try:
        municipios, macro = carregar_dados()
    except psycopg.Error:
        st.error("O Radar não conseguiu consultar o Supabase. Tente novamente em instantes.")
        st.stop()
    if municipios.empty:
        st.info("A camada gold ainda não tem dados publicados.")
        st.stop()

    col_uf, col_regiao = st.columns([1, 2])
    uf = col_uf.selectbox("UF", sorted(municipios["uf"].unique()))
    dados_uf = municipios.loc[municipios["uf"] == uf]
    regioes = sorted(dados_uf["regiao_imediata"].unique())
    regiao = col_regiao.selectbox("Região imediata", ["Todas as regiões", *regioes])
    dados = dados_uf if regiao == "Todas as regiões" else dados_uf.loc[dados_uf["regiao_imediata"] == regiao]
    ref = dados_uf.iloc[0]
    st.caption(
        f"{int(dados['elegivel'].sum())} candidatas no recorte · "
        f"População {ref['ano_populacao_recente']} · PIB {ref['ano_pib']}"
    )
    mostrar_ranking(dados)
    st.caption("A presença da rede em cada município precisa ser confirmada antes das visitas.")
    mostrar_exclusoes(dados)
    st.divider()
    mostrar_contexto(macro)
    mostrar_metodologia()


if __name__ == "__main__":
    main()
