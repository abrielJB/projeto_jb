import os
import secrets
from datetime import timedelta
from pathlib import Path


def carregar(instancia: str) -> dict:
    """Produção exige chave e banco explícitos; local usa SQLite e chave gerada."""
    producao = os.environ.get("AMBIENTE", "local") == "producao"
    chave, banco = os.environ.get("SECRET_KEY"), os.environ.get("DATABASE_URL")
    if producao and not (chave and banco):
        raise RuntimeError("Defina SECRET_KEY e DATABASE_URL no arquivo .env.")
    pasta = Path(instancia)
    if not producao:
        pasta.mkdir(parents=True, exist_ok=True)
        arquivo = pasta / "chave-local.txt"
        if not chave:
            if not arquivo.exists():
                arquivo.write_text(secrets.token_hex(32), encoding="ascii")
            chave = arquivo.read_text(encoding="ascii").strip()
        banco = banco or "sqlite:///" + (pasta / "local.db").as_posix()
    return {
        "PRODUCAO": producao,
        "TEMPLATES_AUTO_RELOAD": not producao,
        "SECRET_KEY": chave,
        "SQLALCHEMY_DATABASE_URI": banco,
        # Confere a conexão antes de usar: evita erro depois de o banco reiniciar.
        "SQLALCHEMY_ENGINE_OPTIONS": {"pool_pre_ping": True},
        "SESSION_COOKIE_HTTPONLY": True,
        "SESSION_COOKIE_SAMESITE": "Lax",
        "SESSION_COOKIE_SECURE": producao,
        "MAX_CONTENT_LENGTH": 6 * 1024 * 1024,
        "PASTA_DOCUMENTOS": os.environ.get("PASTA_DOCUMENTOS") or str(pasta / "documentos"),
        "DURACAO_SESSAO": timedelta(hours=8),
        # No teste local não há bloqueio; no servidor ele é obrigatório.
        "BLOQUEAR_LOGIN": producao,
        "MAX_TENTATIVAS": 5,
        "TEMPO_BLOQUEIO": timedelta(minutes=15),
    }
