"""Publica dimensões e indicadores tratados a partir da última carga bronze concluída."""

import argparse
import json
import os
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlsplit

import psycopg
from psycopg import sql

from src.ingestao.bronze import LOCK_BRONZE, REFERENCIA_RMBH, UF, carregar_rmbh

DDL = Path(__file__).resolve().parents[2] / "sql" / "002_silver.sql"
MARCADORES = {None, "", "-", "...", "..", "X"}
INDICADORES_IBGE = {
    "9324": ("populacao_estimada", "pessoas", Decimal(1)),
    "37": ("pib", "BRL", Decimal(1000)),
    "63": ("ipca", "% ao mês", Decimal(1)),
}


def observacao(valor, fator, unidade, resposta_id):
    if valor in MARCADORES:
        motivo = f"IBGE/BCB retornou {valor!r}" if valor else "Fonte sem valor"
        return None, unidade, motivo, resposta_id
    numero = Decimal(valor) * fator
    if not numero.is_finite():
        raise ValueError(f"Valor não finito na captura {resposta_id}: {valor!r}")
    return numero, unidade, None, resposta_id


def obter_localidades(capturas, recurso):
    rota = f"/api/v1/localidades/{recurso}"
    for resposta_id, endpoint, dados in reversed(capturas):
        if urlsplit(endpoint).path == rota and dados:
            return resposta_id, dados
    raise ValueError(f"Captura de localidades ausente: {rota}")


def dimensoes(capturas):
    _, regioes = obter_localidades(capturas, "regioes")
    _, estados = obter_localidades(capturas, "estados")
    _, imediatas = obter_localidades(capturas, f"estados/{UF}/regioes-imediatas")
    resposta_id, municipios = obter_localidades(capturas, f"estados/{UF}/municipios")
    metropolitana = carregar_rmbh(municipios)
    referencia = json.loads(REFERENCIA_RMBH.read_text(encoding="utf-8"))
    fonte_rm = referencia["fonte_composicao"]
    return (
        [(r["id"], r["nome"], r["sigla"]) for r in regioes],
        [(e["id"], e["regiao"]["id"], e["nome"], e["sigla"]) for e in estados],
        [(r["id"], UF, r["nome"]) for r in imediatas],
        [
            (
                m["id"], UF, m["regiao-imediata"]["id"], m["nome"],
                str(m["id"]) in metropolitana, resposta_id, fonte_rm,
            )
            for m in municipios
        ],
    )


def fatos(capturas, municipios):
    municipais = {}
    macros = {}
    per_capita = {}
    por_prefixo = {str(municipio)[:6]: municipio for municipio in municipios}
    for resposta_id, endpoint, dados in capturas:
        rota = urlsplit(endpoint).path
        if rota.startswith("/api/v3/agregados/") and "/variaveis/" in rota:
            for variavel in dados:
                indicador, unidade, fator = INDICADORES_IBGE[str(variavel["id"])]
                for resultado in variavel["resultados"]:
                    for serie in resultado["series"]:
                        for periodo, valor in serie["serie"].items():
                            item = observacao(valor, fator, unidade, resposta_id)
                            if indicador == "ipca":
                                referencia = datetime.strptime(periodo, "%Y%m").date()
                                macros[indicador, referencia] = item
                            else:
                                mes, dia = (7, 1) if indicador == "populacao_estimada" else (12, 31)
                                referencia = date(int(periodo), mes, dia)
                                municipio = int(serie["localidade"]["id"])
                                municipais[municipio, indicador, referencia] = item
        elif rota.startswith("/api/v1/pesquisas/38/indicadores/47001/resultados/"):
            for variavel in dados:
                for serie in variavel["res"]:
                    municipio = por_prefixo[str(serie["localidade"])[:6]]
                    for ano, valor in serie["res"].items():
                        per_capita[municipio, int(ano)] = (valor, resposta_id)
        elif rota.startswith("/dados/serie/bcdata.sgs."):
            tipo = rota.split(".")[-1].split("/")[0]
            indicador, unidade = {
                "432": ("meta_selic", "% ao ano"),
                "10813": ("dolar_compra", "BRL/USD"),
            }[tipo]
            for linha in dados:
                referencia = datetime.strptime(linha["data"], "%d/%m/%Y").date()
                macros[indicador, referencia] = observacao(
                    linha["valor"], Decimal(1), unidade, resposta_id,
                )

    chaves_pib = [(municipio, referencia) for municipio, indicador, referencia in municipais if indicador == "pib"]
    for municipio, referencia in chaves_pib:
        chave = (municipio, referencia.year)
        if chave not in per_capita:
            raise ValueError(f"Captura de PIB per capita ausente para {municipio} em {referencia.year}.")
        valor, resposta_id = per_capita[chave]
        municipais[municipio, "pib_per_capita", referencia] = observacao(
            valor, Decimal(1), "BRL/habitante", resposta_id,
        )

    if {key[1] for key in municipais} != {"populacao_estimada", "pib", "pib_per_capita"}:
        raise ValueError("Carga bronze sem os três indicadores municipais esperados.")
    if {key[0] for key in macros} != {"ipca", "meta_selic", "dolar_compra"}:
        raise ValueError("Carga bronze sem as três séries macroeconômicas esperadas.")
    return municipais, macros


def atualizar(cursor, tabela, colunas, chave, registros):
    nomes = [sql.Identifier(coluna) for coluna in colunas]
    atualizaveis = [coluna for coluna in colunas if coluna not in chave]
    comando = sql.SQL("INSERT INTO silver.{} ({}) VALUES ({}) ON CONFLICT ({}) DO UPDATE SET {}")
    cursor.executemany(
        comando.format(
            sql.Identifier(tabela),
            sql.SQL(", ").join(nomes),
            sql.SQL(", ").join(sql.Placeholder() for _ in colunas),
            sql.SQL(", ").join(sql.Identifier(coluna) for coluna in chave),
            sql.SQL(", ").join(
                sql.SQL("{0} = EXCLUDED.{0}").format(sql.Identifier(coluna))
                for coluna in atualizaveis
            ),
        ),
        registros,
    )


def publicar(conexao):
    conexao.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK_BRONZE,))
    execucao = conexao.execute(
        """
        SELECT execucao_id FROM bronze.execucao
         WHERE status = 'concluida'
         ORDER BY iniciada_em DESC, execucao_id DESC LIMIT 1
        """
    ).fetchone()
    if not execucao:
        raise ValueError("Nenhuma execução concluída na bronze.")
    fonte = "bronze.resposta_fonte"
    if conexao.execute("SELECT to_regclass('bronze.respostas_execucao')").fetchone()[0]:
        fonte = "bronze.respostas_execucao"
    capturas = conexao.execute(
        f"""
        SELECT r.resposta_id, r.endpoint, r.payload_json FROM {fonte} e
        JOIN bronze.resposta_fonte r USING (resposta_id)
        WHERE e.execucao_id = %s AND r.payload_json IS NOT NULL ORDER BY r.resposta_id
        """,
        execucao,
    ).fetchall()
    regioes, estados, imediatas, municipios = dimensoes(capturas)
    municipais, macros = fatos(capturas, {m[0] for m in municipios})
    datas = {chave[-1] for chave in municipais} | {chave[-1] for chave in macros}
    inicio = min(datas).replace(month=1, day=1)
    fim = max(datas).replace(month=12, day=31)
    calendario = (
        (dia, dia.year, dia.month, dia.replace(day=1))
        for dia in (inicio + timedelta(days=i) for i in range((fim - inicio).days + 1))
    )
    dados = (
        ("dim_regiao", ("regiao_id", "nome", "sigla"), ("regiao_id",), regioes),
        ("dim_estado", ("uf_id", "regiao_id", "nome", "sigla"), ("uf_id",), estados),
        ("dim_regiao_imediata", ("regiao_imediata_id", "uf_id", "nome"), ("regiao_imediata_id",), imediatas),
        (
            "dim_municipio",
            ("municipio_id", "uf_id", "regiao_imediata_id", "nome", "na_rmbh",
             "resposta_localidade_id", "referencia_metropolitana"),
            ("municipio_id",), municipios,
        ),
        ("dim_calendario", ("data", "ano", "mes", "inicio_mes"), ("data",), calendario),
        (
            "fato_indicador_municipal",
            ("municipio_id", "indicador", "data_referencia", "valor", "unidade",
             "motivo_ausencia", "resposta_id"),
            ("municipio_id", "indicador", "data_referencia"),
            (chave + item for chave, item in municipais.items()),
        ),
        (
            "fato_indicador_macro",
            ("indicador", "data_referencia", "valor", "unidade", "motivo_ausencia", "resposta_id"),
            ("indicador", "data_referencia"),
            (chave + item for chave, item in macros.items()),
        ),
    )
    with conexao.cursor() as cursor:
        cursor.execute(DDL.read_text(encoding="utf-8"))
        for tabela, colunas, chave, registros in dados:
            atualizar(cursor, tabela, colunas, chave, registros)
    return execucao[0], len(municipios), len(municipais), len(macros)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        parser.error("defina DATABASE_URL no ambiente")
    with psycopg.connect(database_url) as conexao:
        execucao, municipios, municipais, macros = publicar(conexao)
    print(
        f"Silver publicada a partir de {execucao}: {municipios} municipios, "
        f"{municipais} fatos municipais e {macros} fatos macroeconomicos."
    )


if __name__ == "__main__":
    main()
