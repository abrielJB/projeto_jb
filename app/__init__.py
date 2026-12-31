import hashlib
import os
import sqlite3
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, g, redirect, render_template, request, url_for
from flask_migrate import upgrade
from flask_wtf.csrf import CSRFError
from sqlalchemy import event
from sqlalchemy.engine import Engine
from werkzeug.middleware.proxy_fix import ProxyFix

from .config import carregar
from .extensoes import csrf, db, migrate

RAIZ = Path(__file__).resolve().parent.parent


@event.listens_for(Engine, "connect")
def _chaves_estrangeiras(conexao, _):
    if isinstance(conexao, sqlite3.Connection):
        conexao.execute("PRAGMA foreign_keys=ON")


def create_app(ajustes=None):
    load_dotenv(RAIZ / ".env")
    app = Flask(__name__, instance_path=str(RAIZ / "instance"))
    app.config.update(carregar(app.instance_path) | (ajustes or {}))
    if app.config["PRODUCAO"]:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    from . import modelos  # noqa: F401
    db.init_app(app)
    migrate.init_app(app, db, directory=str(RAIZ / "migracoes"))
    csrf.init_app(app)

    from .comandos import registrar_comandos
    from .rotas import administracao, documentos, entrevistas, login, painel, processo, relatorios, unidades, vagas
    from .servicos.alertas import quantidade
    from .servicos.tempo import FUSO, dias_desde, texto_dias
    for modulo in (login, administracao, painel, processo, vagas, unidades, entrevistas, documentos, relatorios):
        app.register_blueprint(modulo.bp)
    registrar_comandos(app)
    _proteger(app)
    _versionar_arquivos(app)
    app.add_template_filter(lambda d: d.astimezone(FUSO).strftime("%d/%m/%Y %H:%M"), "data_hora")
    if not app.config["PRODUCAO"] and os.environ.get("WERKZEUG_RUN_MAIN"):
        with app.app_context():
            upgrade()  # no teste local, mudança no banco também entra sozinha
    app.add_template_filter(lambda d: d.astimezone(FUSO).strftime("%H:%M"), "hora")
    app.add_template_filter(dias_desde)
    app.add_template_global(lambda: quantidade(g.usuario), "quantidade_avisos")
    app.add_template_filter(texto_dias, "dias")
    return app


@lru_cache
def _resumo_arquivo(caminho, _modificado):
    return hashlib.sha256(Path(caminho).read_bytes()).hexdigest()[:12]


def _versionar_arquivos(app):
    """O endereço de CSS e JS muda com o conteúdo: o navegador guarda por 1 ano e só baixa de novo se mudar."""
    @app.url_defaults
    def versao(endpoint, valores):
        if endpoint == "static" and "filename" in valores:
            arquivo = Path(app.static_folder) / valores["filename"]
            if arquivo.is_file():
                valores["v"] = _resumo_arquivo(str(arquivo), arquivo.stat().st_mtime_ns)


def _proteger(app):
    from .servicos.autenticacao import usuario_da_sessao

    @app.before_request
    def exigir_login():
        """Toda rota exige login, a não ser que esteja marcada como pública."""
        g.usuario = None
        if request.endpoint == "static":
            return None
        g.usuario = usuario_da_sessao()
        rota = app.view_functions.get(request.endpoint)
        if getattr(rota, "publica", False):
            return None
        if not g.usuario:
            return redirect(url_for("acesso.entrar"))
        if g.usuario.trocar_senha and request.endpoint not in ("acesso.minha_senha", "acesso.sair"):
            return redirect(url_for("acesso.minha_senha"))
        return None

    @app.after_request
    def cabecalhos(r):
        r.headers["Content-Security-Policy"] = (
            "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'; object-src 'none'")
        r.headers["X-Content-Type-Options"] = "nosniff"
        r.headers["Referrer-Policy"] = "same-origin"
        if request.endpoint != "static":
            r.headers["Cache-Control"] = "no-store"  # páginas têm dados pessoais: nunca ficam no navegador
        elif ("v" in request.args or "/fontes/" in request.path) and r.status_code in (200, 304):
            r.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        if app.config["PRODUCAO"]:
            r.headers["Strict-Transport-Security"] = "max-age=31536000"
        return r

    def erro(codigo, titulo, texto):
        return lambda _e: (render_template("erro.html", titulo=titulo, texto=texto), codigo)

    app.register_error_handler(CSRFError, erro(400, "Página expirada", "Volte, recarregue a página e tente de novo."))
    app.register_error_handler(413, erro(413, "Arquivo grande demais", "O limite é de 5 MB. Volte e escolha um arquivo menor."))
    app.register_error_handler(403, erro(403, "Sem permissão", "O seu perfil não tem acesso a esta página."))
    app.register_error_handler(404, erro(404, "Não encontrado", "Esta página não existe ou você não tem acesso a ela."))
