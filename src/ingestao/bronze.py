"""Captura as fontes oficiais da carga inicial do Radar."""

import argparse
import hashlib
import json
import logging
import os
from datetime import datetime, timedelta
from urllib.parse import urlsplit
from uuid import uuid4
from zoneinfo import ZoneInfo

import psycopg
import requests
from psycopg.types.json import Jsonb
from requests.adapters import HTTPAdapter
from urllib3.util import Retry

IBGE = "https://servicodados.ibge.gov.br"
BCB = "https://api.bcb.gov.br"
UF = 31
TAMANHO_LOTE = 100
LOCK_BRONZE = 3106579
ERROS_DE_VOLUME = {400, 413, 414, 422, 504}
LOGGER = logging.getLogger(__name__)


def criar_sessao():
    sessao = requests.Session()
    sessao.mount(
        "https://",
        HTTPAdapter(
            max_retries=Retry(
                total=3,
                backoff_factor=1,
                status_forcelist=(429, 500, 502, 503, 504),
                allowed_methods={"GET"},
                backoff_max=15,
                retry_after_max=30,
                raise_on_status=False,
            )
        ),
    )
    return sessao


def capturar(conexao, sessao, execucao_id, fonte, endpoint, parametros=None, *, arquivo=False):
    LOGGER.info("Coletando %s %s %s", fonte, endpoint, parametros or {})
    resposta = sessao.get(
        endpoint,
        params=None if arquivo else parametros,
        timeout=(10, 60),
    )
    tipo_conteudo = resposta.headers.get("Content-Type", "")
    resposta.raise_for_status()
    conteudo = resposta.content
    if not conteudo:
        raise ValueError(f"Resposta vazia de {endpoint}")
    if arquivo and ("html" in tipo_conteudo.lower() or not conteudo.startswith(b"PK")):
        raise ValueError(f"O arquivo oficial deve ser XLSX ou ZIP: {endpoint}")

    texto_json = None if arquivo else conteudo.decode("utf-8-sig")
    dados = None if arquivo else json.loads(texto_json)
    if not arquivo and not isinstance(dados, list):
        raise ValueError(f"Formato JSON inesperado em {endpoint}: esperava uma lista")

    conexao.execute(
        """
        INSERT INTO bronze.resposta_fonte
            (execucao_id, fonte, endpoint, parametros, sha256, tipo_conteudo,
             payload_json, payload_original)
        VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb, %s)
        """,
        (
            execucao_id,
            fonte,
            endpoint,
            Jsonb(parametros or {}),
            hashlib.sha256(conteudo).hexdigest(),
            tipo_conteudo or None,
            texto_json,
            conteudo,
        ),
    )
    return dados


def coletar_municipios(consulta, agregado, ano, variavel, municipios):
    rota = f"/api/v3/agregados/{agregado}/periodos/{ano}/variaveis/{variavel}"
    try:
        dados = consulta(rota, {"localidades": f"N6[N3[{UF}]]"})
        if dados:
            return
        LOGGER.warning("Consulta estadual vazia em %s. Dividindo por município.", rota)
    except requests.HTTPError as erro:
        if erro.response is None or erro.response.status_code not in ERROS_DE_VOLUME:
            raise
        LOGGER.warning("Consulta estadual rejeitada em %s. Dividindo por município.", rota)

    for inicio in range(0, len(municipios), TAMANHO_LOTE):
        lote = ",".join(municipios[inicio : inicio + TAMANHO_LOTE])
        dados = consulta(rota, {"localidades": f"N6[{lote}]"})
        if not dados:
            raise ValueError(f"Lote sem observações em {rota}: {lote}")


def coletar_carga_inicial(conexao, sessao, execucao_id, referencia, arquivos):
    def ibge(rota, parametros=None):
        return capturar(conexao, sessao, execucao_id, "IBGE", IBGE + rota, parametros)

    for rota in ("regioes", "estados", f"estados/{UF}/regioes-imediatas"):
        ibge(f"/api/v1/localidades/{rota}")
    localidades = ibge(f"/api/v1/localidades/estados/{UF}/municipios")
    municipios = sorted({str(municipio["id"]) for municipio in localidades})
    if not municipios:
        raise ValueError(f"IBGE não retornou municípios para a UF {UF}")

    anos_pop = sorted(int(p["id"]) for p in ibge("/api/v3/agregados/6579/periodos"))
    ano_recente = anos_pop[-1]
    candidatos = [ano for ano in anos_pop if ano >= ano_recente - 5]
    for ano in candidatos:
        coletar_municipios(ibge, "6579", ano, "9324", municipios)

    ano_pib = max(int(p["id"]) for p in ibge("/api/v3/agregados/5938/periodos"))
    coletar_municipios(ibge, "5938", ano_pib, "37", municipios)

    meses_disponiveis = {int(p["id"]) for p in ibge("/api/v3/agregados/7060/periodos")}
    mes = referencia.replace(day=1)
    for _ in range(12):
        mes_anterior = mes - timedelta(days=1)
        ultimo_dia = min(
            (mes.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1),
            referencia,
        )
        periodo = mes.year * 100 + mes.month
        if periodo in meses_disponiveis:
            ibge(
                f"/api/v3/agregados/7060/periodos/{periodo}/variaveis/63",
                {"localidades": "N1[all]", "classificacao": "315[7169]"},
            )
        parametros = {
            "formato": "json",
            "dataInicial": mes.strftime("%d/%m/%Y"),
            "dataFinal": ultimo_dia.strftime("%d/%m/%Y"),
        }
        for codigo in (432, 10813):
            capturar(
                conexao, sessao, execucao_id, "BCB",
                f"{BCB}/dados/serie/bcdata.sgs.{codigo}/dados", parametros,
            )
        mes = mes_anterior.replace(day=1)

    for conjunto, url in arquivos.items():
        capturar(
            conexao, sessao, execucao_id, "IBGE", url,
            {"conjunto": conjunto}, arquivo=True,
        )


def url_ibge(url):
    origem = urlsplit(url)
    if origem.scheme != "https" or origem.hostname not in {
        "ftp.ibge.gov.br", "www.ibge.gov.br", "geoftp.ibge.gov.br"
    } or origem.username or origem.password:
        raise argparse.ArgumentTypeError("use uma URL HTTPS de um arquivo oficial do IBGE")
    return url


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arquivo-pib", type=url_ibge, help="URL oficial do XLSX ou ZIP do PIB")
    parser.add_argument("--arquivo-rmbh", type=url_ibge, help="URL oficial do XLSX da composição metropolitana")
    args = parser.parse_args()
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        parser.error("defina DATABASE_URL no ambiente")

    arquivos = {
        nome: url for nome, url in {
            "pib_municipal": args.arquivo_pib,
            "composicao_metropolitana": args.arquivo_rmbh,
        }.items() if url
    }
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    if len(arquivos) < 2:
        LOGGER.warning("A carga incluirá os arquivos oficiais somente quando suas URLs forem informadas.")
    execucao_id = uuid4()
    referencia = datetime.now(ZoneInfo("America/Sao_Paulo")).date()
    with psycopg.connect(database_url, autocommit=True) as conexao, criar_sessao() as sessao:
        bloqueio = conexao.execute("SELECT pg_try_advisory_lock(%s)", (LOCK_BRONZE,)).fetchone()
        if not bloqueio[0]:
            parser.exit(1, "Já existe uma carga bronze em execução.\n")
        conexao.execute("INSERT INTO bronze.execucao (execucao_id) VALUES (%s)", (execucao_id,))
        try:
            coletar_carga_inicial(conexao, sessao, execucao_id, referencia, arquivos)
        except (Exception, KeyboardInterrupt) as erro:
            conexao.execute(
                """
                UPDATE bronze.execucao
                   SET status = 'falha', concluida_em = clock_timestamp(), erro = %s
                 WHERE execucao_id = %s
                """,
                (str(erro)[:1000] or type(erro).__name__, execucao_id),
            )
            raise
        conexao.execute(
            """
            UPDATE bronze.execucao SET status = 'concluida', concluida_em = clock_timestamp()
             WHERE execucao_id = %s
            """,
            (execucao_id,),
        )
    LOGGER.info("Carga concluída: %s", execucao_id)


if __name__ == "__main__":
    main()
