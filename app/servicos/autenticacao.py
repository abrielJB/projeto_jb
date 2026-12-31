import hashlib
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from flask import current_app, session

from ..extensoes import agora, db
from ..modelos import Sessao, Usuario
from .auditoria import registrar

_hasher = PasswordHasher()
# Comparado quando o e-mail não existe, para o tempo de resposta não revelar isso.
_HASH_FALSO = _hasher.hash(secrets.token_hex(16))
TAMANHO_MINIMO = 8
OBVIAS = {"12345678", "123456789", "1234567890", "87654321", "01234567", "senha123", "password", "qwertyui"}


def gerar_hash(senha):
    return _hasher.hash(senha)


def senha_confere(hash_, senha):
    try:
        return _hasher.verify(hash_, senha)
    except (VerificationError, InvalidHashError):
        return False


def senha_temporaria():
    return secrets.token_urlsafe(12)


def problema_na_senha(senha, usuario):
    if len(senha) < TAMANHO_MINIMO:
        return f"A senha precisa ter pelo menos {TAMANHO_MINIMO} caracteres."
    if len(senha) > 200:
        return "A senha é longa demais."
    if senha.lower() in OBVIAS or len(set(senha)) < 3:
        return "Essa senha é fácil demais de adivinhar."
    if usuario.email.split("@")[0] in senha.lower():
        return "A senha não pode conter o seu e-mail."
    if senha_confere(usuario.senha_hash, senha):
        return "A nova senha precisa ser diferente da atual."
    return None


def entrar(email, senha):
    """Devolve o usuário ou None. Quem chama mostra sempre a mesma mensagem."""
    usuario = db.session.scalar(
        db.select(Usuario).filter_by(email=email.strip().lower()).with_for_update())
    confere = senha_confere(usuario.senha_hash if usuario else _HASH_FALSO, senha[:200])
    if not usuario:
        registrar("login_recusado", "usuario")
        db.session.commit()
        return None
    bloquear = current_app.config["BLOQUEAR_LOGIN"]
    bloqueado = bloquear and usuario.bloqueado_ate and usuario.bloqueado_ate > agora()
    if bloqueado or not usuario.ativo or not confere:
        if bloquear and not bloqueado and not confere:
            usuario.tentativas += 1
            if usuario.tentativas >= current_app.config["MAX_TENTATIVAS"]:
                usuario.bloqueado_ate = agora() + current_app.config["TEMPO_BLOQUEIO"]
                usuario.tentativas = 0
                registrar("conta_bloqueada", "usuario", usuario.id)
        registrar("login_recusado", "usuario", usuario.id)
        db.session.commit()
        return None
    usuario.tentativas, usuario.bloqueado_ate = 0, None
    abrir_sessao(usuario)
    registrar("login", "usuario", usuario.id, usuario_id=usuario.id)
    db.session.commit()
    return usuario


def _resumo(token):
    return hashlib.sha256(token.encode()).hexdigest()


def abrir_sessao(usuario):
    db.session.execute(db.delete(Sessao).where(Sessao.expira_em < agora()))
    token = secrets.token_urlsafe(32)
    db.session.add(Sessao(token_hash=_resumo(token), usuario_id=usuario.id,
                          expira_em=agora() + current_app.config["DURACAO_SESSAO"]))
    session.clear()
    session["token"] = token


def usuario_da_sessao():
    token = session.get("token")
    if not token:
        return None
    s = db.session.scalar(db.select(Sessao).filter_by(token_hash=_resumo(token)))
    if not s or s.expira_em <= agora() or not s.usuario.ativo:
        return None
    return s.usuario


def encerrar_sessao():
    token = session.pop("token", None)
    if token:
        db.session.execute(db.delete(Sessao).where(Sessao.token_hash == _resumo(token)))
    session.clear()


def encerrar_todas(usuario):
    db.session.execute(db.delete(Sessao).where(Sessao.usuario_id == usuario.id))


def definir_senha(usuario, senha, temporaria):
    usuario.senha_hash = gerar_hash(senha)
    usuario.trocar_senha = temporaria
    usuario.tentativas, usuario.bloqueado_ate = 0, None
    encerrar_todas(usuario)
