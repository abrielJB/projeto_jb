import re
from datetime import timedelta

import pytest

from app.extensoes import agora, db
from app.modelos import Auditoria, Sessao, Unidade, Usuario
from conftest import SENHA


def usuario(login):
    return db.session.scalar(db.select(Usuario).filter_by(email=f"{login}@x.test"))


def id_de(app, modelo, **filtro):
    with app.app_context():
        return db.session.scalar(db.select(modelo).filter_by(**filtro)).id


# ---------- Critério de pronto da etapa 1 ----------
def test_supervisor_nao_abre_outra_unidade(app, nav):
    sup = nav("supervisor")
    assert sup.get(f"/unidades/{id_de(app, Unidade, nome='Arapiraca')}").status_code == 200
    assert sup.get(f"/unidades/{id_de(app, Unidade, nome='Maceió')}").status_code == 404
    assert sup.get(f"/painel?unidade={id_de(app, Unidade, nome='Maceió')}").status_code == 404
    assert "Maceió" not in sup.get("/painel").text


def test_rh_e_direcao_veem_todas(nav):
    for login in ("rh", "direcao"):
        html = nav(login).get("/painel").text
        assert "Arapiraca" in html and "Maceió" in html


def test_admin_ve_tudo(app, nav):
    n = nav("admin")
    for url in ("/painel", "/avisos", "/processo", "/candidatos", "/entrevistas", "/vagas/", "/vagas/nova", "/relatorios/", "/unidades/", "/admin/motivos",
                "/admin/usuarios", "/admin/auditoria", f"/unidades/{id_de(app, Unidade, nome='Maceió')}"):
        assert n.get(url).status_code == 200, url


def test_so_existe_um_admin(app, nav):
    adm = nav("admin")
    dados = {"nome": "X", "email": "x@x.test", "perfil": "admin", "ativo": "on"}
    assert adm.post("/admin/usuarios/novo", dados).status_code == 400
    assert adm.post(f"/admin/usuarios/{id_de(app, Usuario, email='rh@x.test')}", dados).status_code == 400
    assert 'value="admin"' not in adm.get("/admin/usuarios/novo").text


# ---------- Permissões ----------
@pytest.mark.parametrize("login", ["rh", "supervisor", "direcao"])
def test_so_admin_entra_na_administracao(nav, login):
    n = nav(login)
    for url in ("/admin/usuarios", "/admin/usuarios/novo", "/admin/usuarios/1", "/admin/unidades", "/admin/prazos", "/admin/documentos", "/admin/auditoria"):
        assert n.get(url).status_code == 403
    assert n.post("/admin/unidades", {"nome": "Invasora"}, pagina="/minha-senha").status_code == 403


def test_todas_as_rotas_exigem_login(app, nav):
    n = nav()
    for regra in app.url_map.iter_rules():
        if regra.endpoint in ("static", "acesso.entrar") or "GET" not in regra.methods:
            continue
        r = n.get(re.sub(r"<[^>]+>", "1", regra.rule))
        assert r.status_code == 302 and r.location == "/entrar", regra.rule


# ---------- Login ----------
def test_bloqueia_apos_cinco_erros_e_libera_depois(app, nav):
    n = nav()
    for _ in range(5):
        assert n.entrar("rh", "errada").status_code == 401
    assert n.entrar("rh").status_code == 401
    with app.app_context():
        usuario("rh").bloqueado_ate = agora() - timedelta(seconds=1)
        db.session.commit()
    assert n.entrar("rh").status_code == 302


def test_senhas_demo_tem_oito_numeros(app, nav, tmp_path):
    app.instance_path = str(tmp_path)
    r = app.test_cli_runner()
    with app.app_context():
        db.session.execute(db.update(Usuario).where(Usuario.email == "rh@x.test").values(email="rh@exemplo.test"))
        db.session.commit()
    assert r.invoke(args=["senhas-demo"]).exit_code == 0
    linha = (tmp_path / "acessos-demo.txt").read_text(encoding="utf-8").splitlines()[-1].split()
    assert linha[:2] == ["rh", "rh@exemplo.test"] and re.fullmatch(r"\d{8}", linha[2])
    r = nav().post("/entrar", {"email": linha[1], "senha": linha[2]})
    assert r.status_code == 302


def test_sem_bloqueio_no_teste_local(app, nav):
    app.config["BLOQUEAR_LOGIN"] = False
    n = nav()
    for _ in range(7):
        assert n.entrar("rh", "errada").status_code == 401
    assert n.entrar("rh").status_code == 302


def test_bloqueio_ligado_em_producao(monkeypatch, tmp_path):
    from app.config import carregar
    assert carregar(str(tmp_path))["BLOQUEAR_LOGIN"] is False
    for k, v in {"AMBIENTE": "producao", "SECRET_KEY": "x", "DATABASE_URL": "sqlite://"}.items():
        monkeypatch.setenv(k, v)
    assert carregar(str(tmp_path))["BLOQUEAR_LOGIN"] is True


def test_mesma_mensagem_para_email_inexistente(nav):
    corpo = lambda r: re.sub(r'value="[^"]+"', "", r.text)
    assert corpo(nav().entrar("ninguem", "x")) == corpo(nav().entrar("rh", "x"))


def test_post_sem_csrf_e_recusado(app):
    assert app.test_client().post("/entrar", data={"email": "rh@x.test", "senha": SENHA}).status_code == 400


def test_sair_invalida_o_cookie_antigo(nav):
    n = nav("rh")
    copia = n.c.get_cookie("session").value
    n.post("/sair", pagina="/painel")
    n.c.set_cookie("session", copia)
    assert n.get("/painel").location == "/entrar"


def test_sessao_expira(app, nav):
    n = nav("rh")
    with app.app_context():
        db.session.execute(db.update(Sessao).values(expira_em=agora() - timedelta(seconds=1)))
        db.session.commit()
    assert n.get("/painel").location == "/entrar"


# ---------- Usuários ----------
def test_ciclo_do_novo_usuario(app, nav):
    adm = nav("admin")
    r = adm.post("/admin/usuarios/novo", {"nome": "<b>Ana</b>", "email": "ANA@x.test", "perfil": "rh", "ativo": "on"})
    senha = re.search(r'class="senha">([^<]+)<', r.text).group(1)
    assert "<b>Ana</b>" not in r.text
    ana = nav()
    assert ana.entrar("ana", senha).status_code == 302
    assert ana.get("/").location == "/minha-senha"
    troca = lambda nova: ana.post("/minha-senha", {"atual": senha, "nova": nova, "repetir": nova})
    assert troca("curta").status_code == 400
    assert troca("12345678").status_code == 400
    assert troca("uma-senha-bem-melhor").status_code == 302
    assert ana.get("/painel").status_code == 200


def test_desativar_derruba_a_sessao(app, nav):
    rh, adm = nav("rh"), nav("admin")
    adm.post(f"/admin/usuarios/{id_de(app, Usuario, email='rh@x.test')}", {"nome": "Rh", "email": "rh@x.test", "perfil": "rh"})
    assert rh.get("/painel").location == "/entrar"
    assert rh.entrar("rh").status_code == 401


def test_validacoes_do_usuario(app, nav):
    adm, meu = nav("admin"), id_de(app, Usuario, email="admin@x.test")
    sem_unidade = {"nome": "S", "email": "s@x.test", "perfil": "supervisor", "ativo": "on"}
    assert adm.post("/admin/usuarios/novo", sem_unidade).status_code == 400
    assert adm.post(f"/admin/usuarios/{meu}", {"nome": "Admin", "email": "admin@x.test", "perfil": "rh", "ativo": "on"}).status_code == 400
    repetido = adm.post("/admin/usuarios/novo", {"nome": "R", "email": "rh@x.test", "perfil": "rh", "ativo": "on"}, follow_redirects=True)
    assert "Já existe um usuário" in repetido.text
    with app.app_context():
        assert usuario("admin").perfil == "admin"


def test_unidade_repetida(nav):
    r = nav("admin").post("/admin/unidades", {"nome": "Arapiraca"}, follow_redirects=True)
    assert "Já existe uma unidade" in r.text


# ---------- Auditoria e cabeçalhos ----------
def test_auditoria_registra_sem_expor_senha(app, nav):
    nav().entrar("rh", "segredo-digitado")
    adm = nav("admin")
    assert adm.get("/admin/auditoria").status_code == 200
    with app.app_context():
        linhas = db.session.scalars(db.select(Auditoria)).all()
        assert {"login", "login_recusado"} <= {x.acao for x in linhas}
        assert "segredo" not in str([x.detalhe for x in linhas])
        assert usuario("rh").senha_hash.startswith("$argon2id$")


def test_cabecalhos_de_seguranca(nav):
    h = nav().get("/entrar").headers
    assert "default-src 'self'" in h["Content-Security-Policy"] and h["Cache-Control"] == "no-store"
