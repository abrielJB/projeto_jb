import os
import re

import pytest

from app import create_app
from app.extensoes import db
from app.modelos import Etapa, Motivo, TipoDocumento, Unidade, Usuario
from app.servicos import cache
from app.servicos.autenticacao import gerar_hash

SENHA = "senha-de-teste-123"


@pytest.fixture
def app(tmp_path):
    app = create_app({"TESTING": True, "PRODUCAO": False, "BLOQUEAR_LOGIN": True, "SECRET_KEY": "teste", "PASTA_DOCUMENTOS": str(tmp_path / "docs"),
                      "SQLALCHEMY_DATABASE_URI": os.environ.get("BANCO_TESTE", "sqlite://")})
    cache.limpar()
    with app.app_context():
        db.drop_all()
        db.create_all()
        a, m = Unidade(nome="Arapiraca"), Unidade(nome="Maceió")
        db.session.add_all([a, m])
        for login, unidades in [("admin", []), ("rh", []), ("direcao", []), ("supervisor", [a])]:
            db.session.add(Usuario(nome=login.title(), email=f"{login}@x.test", perfil=login,
                                   senha_hash=gerar_hash(SENHA), trocar_senha=False, unidades=unidades))
        db.session.add_all(Etapa(nome=n, ordem=i, limite_dias=l, dono=d) for i, (n, l, d) in enumerate(Etapa.PADRAO, 1))
        db.session.add_all(Motivo(situacao=s, nome=n) for s in ("reprovado", "desistiu") for n in ("Perfil", "Outro"))
        db.session.add_all(TipoDocumento(nome=n, aceita_arquivo=a) for n, a in TipoDocumento.PADRAO)
        db.session.commit()
    yield app
    with app.app_context():
        db.session.remove()
        db.drop_all()
        db.engine.dispose()


class Navegador:
    """Cliente que envia o token CSRF como um navegador faria."""
    def __init__(self, app):
        self.c = app.test_client()

    def get(self, url, **k):
        return self.c.get(url, **k)

    def post(self, url, dados=None, pagina=None, **k):
        html = self.c.get(pagina or url, follow_redirects=True).text
        token = re.search(r'name="csrf_token" value="([^"]+)"', html).group(1)
        return self.c.post(url, data={**(dados or {}), "csrf_token": token}, **k)

    def entrar(self, login, senha=SENHA):
        return self.post("/entrar", {"email": f"{login}@x.test", "senha": senha})


@pytest.fixture
def nav(app):
    return lambda login=None: _novo(app, login)


def _novo(app, login):
    n = Navegador(app)
    if login:
        assert n.entrar(login).status_code == 302
    return n
