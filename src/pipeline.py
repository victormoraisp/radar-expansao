"""Atualiza a bronze e publica as camadas silver e gold."""

import argparse
import json
import logging
import os
import re
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4
from zoneinfo import ZoneInfo

import psycopg

from src.ingestao.bronze import IBGE, LOCK_BRONZE, capturar, coletar_carga_inicial, criar_sessao
from src.transformacao import gold, silver

DDL = Path(__file__).resolve().parents[1] / "sql" / "004_bronze_reuso.sql"
FUSO = ZoneInfo("America/Sao_Paulo")
PERIODO_API = re.compile(r"/api/v3/agregados/(\d+)/periodos/(\d+)/variaveis/\d+$")


class AtualizacaoEmCurso(RuntimeError):
    """Outra conexão já tem o lock de publicação."""


def chave_captura(endpoint, parametros):
    return endpoint, json.dumps(parametros or {}, sort_keys=True, ensure_ascii=False)


class CapturasIncrementais:
    def __init__(self, anteriores, hoje):
        self.anteriores = {
            chave_captura(endpoint, parametros): (resposta_id, dados)
            for resposta_id, endpoint, parametros, dados in anteriores
        }
        self.manifestos = {}
        self.mes_anterior = (hoje.replace(day=1) - timedelta(days=1)).replace(day=1)
        self.periodo_anterior = int(self.mes_anterior.strftime("%Y%m"))

    def edicao_mudou(self, agregado, periodo):
        url = f"{IBGE}/api/v3/agregados/{agregado}/periodos"
        armazenado = self.anteriores.get(chave_captura(url, {}))
        atual = self.manifestos.get(url, [])
        if not armazenado:
            return True
        registro_atual = {str(p["id"]): p.get("modificacao") for p in atual}
        registro_anterior = {str(p["id"]): p.get("modificacao") for p in armazenado[1]}
        if periodo:
            return periodo not in registro_anterior or registro_atual.get(periodo) != registro_anterior[periodo]
        if not registro_atual:
            return True
        return any(
            registro_anterior.get(ano) != registro_atual[ano] or ano not in registro_anterior
            for ano in sorted(registro_atual)[-2:]
        )

    def reutilizavel(self, endpoint, parametros):
        rota = urlsplit(endpoint).path
        if rota.startswith("/dados/serie/"):
            inicio = datetime.strptime(parametros["dataInicial"], "%d/%m/%Y").date()
            return inicio < self.mes_anterior
        if rota.startswith("/api/v1/pesquisas/38/indicadores/47001/"):
            return not self.edicao_mudou("5938", None)
        periodo = PERIODO_API.fullmatch(rota)
        if periodo:
            agregado, referencia = periodo.groups()
            if agregado == "7060" and int(referencia) >= self.periodo_anterior:
                return False
            return not self.edicao_mudou(agregado, referencia)
        return False

    def capturar_fonte(self, conexao, sessao, execucao_id, fonte, endpoint, parametros=None, *, arquivo=False):
        parametros = parametros or {}
        anterior = self.anteriores.get(chave_captura(endpoint, parametros))
        if anterior and self.reutilizavel(endpoint, parametros):
            resposta_id, dados = anterior
            conexao.execute(
                """
                INSERT INTO bronze.reuso_resposta (execucao_id, resposta_id)
                VALUES (%s, %s) ON CONFLICT DO NOTHING
                """,
                (execucao_id, resposta_id),
            )
            return dados
        dados = capturar(conexao, sessao, execucao_id, fonte, endpoint, parametros, arquivo=arquivo)
        if endpoint.startswith(f"{IBGE}/api/v3/agregados/") and endpoint.endswith("/periodos"):
            self.manifestos[endpoint] = dados
        return dados


def executar(database_url, *, carga_inicial=False):
    execucao_id = uuid4()
    referencia = datetime.now(FUSO).date()
    with psycopg.connect(database_url, autocommit=True) as conexao, criar_sessao() as sessao:
        if not conexao.execute("SELECT pg_try_advisory_lock(%s)", (LOCK_BRONZE,)).fetchone()[0]:
            raise AtualizacaoEmCurso("Já existe uma atualização do Radar em andamento.")
        conexao.execute(DDL.read_text(encoding="utf-8"))
        anteriores = []
        if not carga_inicial:
            anteriores = conexao.execute(
                """
                SELECT r.resposta_id, r.endpoint, r.parametros, r.payload_json
                FROM bronze.respostas_execucao er
                JOIN bronze.resposta_fonte r USING (resposta_id)
                WHERE er.execucao_id = (
                    SELECT execucao_id FROM bronze.execucao WHERE status = 'concluida'
                    ORDER BY iniciada_em DESC, execucao_id DESC LIMIT 1
                ) AND r.payload_json IS NOT NULL
                ORDER BY r.resposta_id
                """
            ).fetchall()
        incremental = CapturasIncrementais(anteriores, referencia)
        conexao.execute("INSERT INTO bronze.execucao (execucao_id) VALUES (%s)", (execucao_id,))
        try:
            coletar_carga_inicial(
                conexao, sessao, execucao_id, referencia, {},
                capturar_fonte=incremental.capturar_fonte,
            )
            with conexao.transaction():
                conexao.execute(
                    """
                    UPDATE bronze.execucao SET status = 'concluida', concluida_em = clock_timestamp()
                     WHERE execucao_id = %s
                    """,
                    (execucao_id,),
                )
                _, municipios, fatos_municipais, fatos_macro = silver.publicar(conexao)
                _, _, candidatas, meses_macro = gold.publicar(conexao)
        except (Exception, KeyboardInterrupt) as erro:
            conexao.execute(
                """
                UPDATE bronze.execucao SET status = 'falha', concluida_em = clock_timestamp(), erro = %s
                 WHERE execucao_id = %s
                """,
                (str(erro)[:1000] or type(erro).__name__, execucao_id),
            )
            raise
    return {
        "execucao_id": str(execucao_id),
        "municipios": municipios,
        "fatos_municipais": fatos_municipais,
        "fatos_macro": fatos_macro,
        "candidatas": candidatas,
        "linhas_contexto_macro": meses_macro,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--carga-inicial", action="store_true", help="Consulta todas as fontes novamente")
    args = parser.parse_args()
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        parser.error("defina DATABASE_URL no ambiente")
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    print(json.dumps(executar(database_url, carga_inicial=args.carga_inicial), ensure_ascii=False))


if __name__ == "__main__":
    main()
