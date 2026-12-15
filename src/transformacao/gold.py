"""Publica os indicadores, o ranking e o contexto econômico do Radar."""

import argparse
import os
from collections import defaultdict
from datetime import timedelta
from decimal import Decimal
from itertools import groupby
from pathlib import Path
from zoneinfo import ZoneInfo

import psycopg

from src.ingestao.bronze import LOCK_BRONZE

DDL = Path(__file__).resolve().parents[2] / "sql" / "003_gold.sql"
PRIMEIRO_ANO_COMPARAVEL = 2024
PESOS = (40, 35, 25)
UNIDADES_MACRO = {"meta_selic": "% ao ano", "dolar_compra": "BRL/USD", "ipca": "% ao mês"}


def indicadores_municipais(municipios, fatos, execucao_id):
    por_chave = {
        (municipio, indicador, referencia.year): (valor, resposta_id)
        for municipio, indicador, referencia, valor, resposta_id in fatos
    }
    anos_pop = {ano for _, indicador, ano in por_chave if indicador == "populacao_estimada"}
    ano_recente = max(anos_pop)
    bases = {ano for ano in anos_pop if PRIMEIRO_ANO_COMPARAVEL <= ano < ano_recente}
    if not bases:
        raise ValueError("A silver precisa ter dois anos populacionais da base pós-Censo 2022.")
    ano_base = min(bases, key=lambda ano: (abs(ano - (ano_recente - 5)), ano))
    ano_pib = max(ano for _, indicador, ano in por_chave if indicador == "pib")
    periodo = Decimal(ano_recente - ano_base)
    linhas = []
    for codigo, nome, uf, regiao, na_rmbh, resposta_localidade in municipios:
        recent, base, pib, per_capita = (
            por_chave.get((codigo, indicador, ano), (None, None))
            for indicador, ano in (
                ("populacao_estimada", ano_recente), ("populacao_estimada", ano_base),
                ("pib", ano_pib), ("pib_per_capita", ano_pib),
            )
        )
        populacao, populacao_base = recent[0], base[0]
        crescimento = None
        motivos = []
        if na_rmbh:
            motivos.append("Integra a Região Metropolitana de Belo Horizonte")
        if populacao is None:
            motivos.append(f"População de {ano_recente} indisponível")
        elif not 50_000 <= populacao <= 500_000:
            motivos.append("População fora da faixa de 50 mil a 500 mil")
        if populacao_base is None or populacao_base <= 0:
            motivos.append(f"População-base de {ano_base} indisponível ou inválida")
        elif populacao is not None and populacao > 0:
            crescimento = ((populacao / populacao_base) ** (Decimal(1) / periodo) - 1) * 100
        if pib[0] is None or pib[0] <= 0:
            motivos.append(f"PIB municipal de {ano_pib} indisponível ou inválido")
        if per_capita[0] is None or per_capita[0] <= 0:
            motivos.append(f"PIB per capita de {ano_pib} indisponível ou inválido")
        origens = sorted({resposta_localidade, recent[1], base[1], pib[1], per_capita[1]} - {None})
        linhas.append(
            (
                codigo, nome, uf, regiao, populacao, ano_recente, populacao_base,
                ano_base, crescimento, pib[0], per_capita[0], ano_pib,
                not motivos, motivos, origens, execucao_id,
            )
        )
    return linhas


def postos_dobrados(valores):
    """Retorna duas vezes o posto médio, menos dois, usando inteiros."""
    postos = {}
    anteriores = 0
    for _, grupo in groupby(sorted(valores, key=lambda item: item[1]), key=lambda item: item[1]):
        codigos = [codigo for codigo, _ in grupo]
        for codigo in codigos:
            postos[codigo] = 2 * anteriores + len(codigos) - 1
        anteriores += len(codigos)
    return postos


def ranking_expansao(linhas):
    elegiveis = [linha for linha in linhas if linha[12]]
    if len(elegiveis) < 2:
        return [(linha[0], 1, Decimal(100), Decimal(100), Decimal(100), Decimal(100)) for linha in elegiveis]

    postos = [
        postos_dobrados((linha[0], linha[coluna]) for linha in elegiveis)
        for coluna in (4, 8, 10)
    ]
    ponderacao = {
        linha[0]: sum(peso * criterio[linha[0]] for peso, criterio in zip(PESOS, postos))
        for linha in elegiveis
    }
    denominador = Decimal(2 * (len(elegiveis) - 1))
    ordenadas = sorted(
        elegiveis, key=lambda linha: (-ponderacao[linha[0]], -linha[8], -linha[4], linha[0]),
    )
    return [
        (
            linha[0], posicao,
            *(Decimal(100 * criterio[linha[0]]) / denominador for criterio in postos),
            Decimal(ponderacao[linha[0]]) / denominador,
        )
        for posicao, linha in enumerate(ordenadas, start=1)
    ]


def contexto_macro(fatos, ate, execucao_id):
    por_mes = defaultdict(list)
    ultimas = {}
    selic = []
    for indicador, referencia, valor, resposta_id in fatos:
        if referencia > ate or valor is None:
            continue
        por_mes[indicador, referencia.replace(day=1)].append((referencia, valor, resposta_id))
        ultimas[indicador] = max(ultimas.get(indicador, referencia), referencia)
        if indicador == "meta_selic":
            selic.append((referencia, valor, resposta_id))
    selic.sort()

    mes_atual = ate.replace(day=1)
    mes = mes_atual
    linhas = []
    for _ in range(12):
        for indicador, unidade in UNIDADES_MACRO.items():
            observacoes = por_mes[indicador, mes]
            if indicador == "meta_selic" and not observacoes:
                anteriores = [linha for linha in selic if linha[0] < mes]
                observacoes = anteriores[-1:]
            if indicador == "dolar_compra" and observacoes:
                valor = sum(linha[1] for linha in observacoes) / len(observacoes)
                origens = sorted({linha[2] for linha in observacoes})
            elif observacoes:
                _, valor, origem = max(observacoes)
                origens = [origem]
            else:
                valor, origens = None, []
            status = "pendente"
            if valor is not None:
                status = "parcial" if mes == mes_atual else "fechado"
            linhas.append((mes, indicador, valor, unidade, ultimas.get(indicador), status, origens, execucao_id))
        mes = (mes - timedelta(days=1)).replace(day=1)
    return linhas


def publicar(conexao):
    conexao.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK_BRONZE,))
    execucoes = conexao.execute(
        """
        SELECT DISTINCT e.execucao_id, e.iniciada_em
        FROM silver.dim_municipio m
        JOIN bronze.resposta_fonte r ON r.resposta_id = m.resposta_localidade_id
        JOIN bronze.execucao e ON e.execucao_id = r.execucao_id
        WHERE e.status = 'concluida'
        """
    ).fetchall()
    if len(execucoes) != 1:
        raise ValueError("A dimensão municipal da silver precisa apontar para uma execução concluída.")
    execucao_id, iniciada_em = execucoes[0]
    ate = iniciada_em.astimezone(ZoneInfo("America/Sao_Paulo")).date()
    municipios = conexao.execute(
        """
        SELECT m.municipio_id, m.nome, e.sigla, g.nome, m.na_rmbh, m.resposta_localidade_id
        FROM silver.dim_municipio m
        JOIN silver.dim_estado e USING (uf_id)
        JOIN silver.dim_regiao_imediata g USING (regiao_imediata_id)
        """
    ).fetchall()
    municipal = conexao.execute(
        """
        SELECT municipio_id, indicador, data_referencia, valor, resposta_id
        FROM silver.fato_indicador_municipal
        """
    ).fetchall()
    macro = conexao.execute(
        "SELECT indicador, data_referencia, valor, resposta_id FROM silver.fato_indicador_macro"
    ).fetchall()
    indicadores = indicadores_municipais(municipios, municipal, execucao_id)
    ranking = ranking_expansao(indicadores)
    contexto = contexto_macro(macro, ate, execucao_id)
    with conexao.cursor() as cursor:
        cursor.execute(DDL.read_text(encoding="utf-8"))
        for tabela in ("ranking_expansao", "indicadores_municipio", "contexto_macro"):
            cursor.execute(f"DELETE FROM gold.{tabela}")
        cursor.executemany(
            """
            INSERT INTO gold.indicadores_municipio
                (municipio_id, municipio, uf, regiao_imediata, populacao_recente,
                 ano_populacao_recente, populacao_base, ano_populacao_base,
                 crescimento_anual_pct, pib_reais, pib_per_capita_reais, ano_pib,
                 elegivel, motivos_exclusao, respostas_fonte_ids, execucao_id)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            indicadores,
        )
        cursor.executemany(
            """
            INSERT INTO gold.ranking_expansao
                (municipio_id, posicao, nota_populacao, nota_crescimento, nota_pib_per_capita, nota_final)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            ranking,
        )
        cursor.executemany(
            """
            INSERT INTO gold.contexto_macro
                (mes_referencia, indicador, valor, unidade, referencia_mais_recente,
                 status, respostas_fonte_ids, execucao_id)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """,
            contexto,
        )
    return execucao_id, len(indicadores), len(ranking), len(contexto)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        parser.error("defina DATABASE_URL no ambiente")
    with psycopg.connect(database_url) as conexao:
        execucao, municipios, candidatas, macro = publicar(conexao)
    print(f"Gold publicada a partir de {execucao}: {municipios} municipios, {candidatas} candidatas e {macro} linhas macro.")


if __name__ == "__main__":
    main()
