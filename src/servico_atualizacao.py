"""Recebe o disparo interno do n8n para atualizar o Radar."""

import json
import logging
import os
from hmac import compare_digest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from src.pipeline import AtualizacaoEmCurso, executar

LOGGER = logging.getLogger(__name__)


class AtualizacaoHandler(BaseHTTPRequestHandler):
    def enviar(self, status, dados):
        corpo = json.dumps(dados, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def do_GET(self):
        if self.path == "/healthz":
            self.enviar(200, {"status": "ok"})
            return
        self.enviar(404, {"erro": "Rota inexistente"})

    def do_POST(self):
        if self.path != "/atualizar":
            self.enviar(404, {"erro": "Rota inexistente"})
            return
        recebido = self.headers.get("Authorization", "").encode("utf-8")
        esperado = f"Bearer {self.server.token}".encode("utf-8")
        if not compare_digest(recebido, esperado):
            self.enviar(401, {"erro": "Credencial inválida"})
            return
        try:
            resultado = executar(self.server.database_url)
        except AtualizacaoEmCurso as erro:
            self.enviar(409, {"erro": str(erro)})
        except Exception:
            LOGGER.exception("Falha na publicação do Radar.")
            self.enviar(500, {"erro": "Falha na atualização. Consulte os logs do Radar."})
        else:
            self.enviar(200, {"status": "concluida", **resultado})


def main():
    token = os.environ.get("RADAR_TRIGGER_TOKEN", "")
    database_url = os.environ.get("DATABASE_URL")
    if len(token) < 32 or not database_url:
        raise SystemExit("Defina DATABASE_URL e um RADAR_TRIGGER_TOKEN de pelo menos 32 caracteres.")
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    with ThreadingHTTPServer(("0.0.0.0", 8080), AtualizacaoHandler) as servidor:
        servidor.token = token
        servidor.database_url = database_url
        servidor.serve_forever()


if __name__ == "__main__":
    main()
