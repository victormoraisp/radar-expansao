"""Captura as fontes oficiais da carga inicial do Radar."""

import argparse
import hashlib
import json
import logging
import os
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit
from uuid import UUID, uuid4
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
REFERENCIA_RMBH = Path(__file__).resolve().parents[2] / "referencias" / "rmbh.json"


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
    parametros = Jsonb(parametros or {})
    captura = conexao.execute(
        """
        SELECT payload_json FROM bronze.resposta_fonte
         WHERE execucao_id = %s AND fonte = %s AND endpoint = %s AND parametros = %s
         ORDER BY resposta_id DESC LIMIT 1
        """,
        (execucao_id, fonte, endpoint, parametros),
    ).fetchone()
    if captura is not None:
        return captura[0]

    LOGGER.info("Coletando %s %s %s", fonte, endpoint, parametros.obj)
    resposta = sessao.get(
        endpoint,
        params=None if arquivo else parametros.obj,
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
            parametros,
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


def coletar_pib_per_capita(consulta, municipios):
    for inicio in range(0, len(municipios), TAMANHO_LOTE):
        lote = municipios[inicio : inicio + TAMANHO_LOTE]
        codigos = "|".join(lote)
        rota = f"/api/v1/pesquisas/38/indicadores/47001/resultados/{codigos}"
        dados = consulta(rota)
        observados = {
            str(item["localidade"])[:6]
            for indicador in dados if indicador["id"] == 47001
            for item in indicador["res"]
        }
        esperados = {codigo[:6] for codigo in lote}
        if observados != esperados:
            raise ValueError(f"Cobertura incompleta do PIB per capita no lote iniciado em {lote[0]}")


def carregar_rmbh(localidades):
    referencia = json.loads(REFERENCIA_RMBH.read_text(encoding="utf-8"))
    membros = referencia["municipios"]
    cadastro = {str(municipio["id"]): municipio["nome"] for municipio in localidades}
    divergentes = [codigo for codigo, nome in membros.items() if cadastro.get(codigo) != nome]
    if len(membros) != 34 or divergentes:
        raise ValueError(f"Verifique a composição legal da RMBH e os códigos do IBGE: {divergentes}")
    return membros


def coletar_carga_inicial(conexao, sessao, execucao_id, referencia, arquivos, *, capturar_fonte=capturar):
    def ibge(rota, parametros=None):
        return capturar_fonte(conexao, sessao, execucao_id, "IBGE", IBGE + rota, parametros)

    for rota in ("regioes", "estados", f"estados/{UF}/regioes-imediatas"):
        ibge(f"/api/v1/localidades/{rota}")
    localidades = ibge(f"/api/v1/localidades/estados/{UF}/municipios")
    municipios = sorted({str(municipio["id"]) for municipio in localidades})
    if not municipios:
        raise ValueError(f"IBGE não retornou municípios para a UF {UF}")
    if "composicao_metropolitana" not in arquivos:
        membros = carregar_rmbh(localidades)
        LOGGER.info("Composição legal da RMBH conferida com o cadastro do IBGE: %s municípios.", len(membros))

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
            capturar_fonte(
                conexao, sessao, execucao_id, "BCB",
                f"{BCB}/dados/serie/bcdata.sgs.{codigo}/dados", parametros,
            )
        mes = mes_anterior.replace(day=1)

    if "pib_municipal" not in arquivos:
        coletar_pib_per_capita(ibge, municipios)

    for conjunto, url in arquivos.items():
        capturar_fonte(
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
    parser.add_argument("--retomar", type=UUID, help="Reaproveita as respostas de uma execução com falha")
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
    execucao_id = args.retomar or uuid4()
    fuso = ZoneInfo("America/Sao_Paulo")
    referencia = datetime.now(fuso).date()
    with psycopg.connect(database_url, autocommit=True) as conexao, criar_sessao() as sessao:
        bloqueio = conexao.execute("SELECT pg_try_advisory_lock(%s)", (LOCK_BRONZE,)).fetchone()
        if not bloqueio[0]:
            parser.exit(1, "Já existe uma carga bronze em execução.\n")
        if args.retomar:
            original = conexao.execute(
                """
                UPDATE bronze.execucao
                   SET status = 'em_andamento', concluida_em = NULL, erro = NULL
                 WHERE execucao_id = %s AND status = 'falha'
                 RETURNING iniciada_em
                """,
                (execucao_id,),
            ).fetchone()
            if original is None:
                parser.exit(1, "Informe o identificador de uma execução com falha.\n")
            referencia = original[0].astimezone(fuso).date()
        else:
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
