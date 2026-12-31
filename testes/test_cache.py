import re

from app.extensoes import db
from app.modelos import Candidatura, Usuario
from app.servicos import indicadores
from test_recrutamento import base  # noqa: F401


def contar(monkeypatch):
    chamadas, original = [], indicadores._calcular
    monkeypatch.setattr(indicadores, "_calcular", lambda *a: chamadas.append(a) or original(*a))
    return chamadas


def test_reaproveita_e_refaz_quando_algo_muda(app, nav, base, monkeypatch):  # noqa: F811
    chamadas, direcao, rh = contar(monkeypatch), nav("direcao"), nav("rh")
    for _ in range(3):
        assert "maior gargalo é" in direcao.get("/painel").text
    nav("admin")  # login não invalida
    direcao.get("/painel")
    assert len(chamadas) == 1
    for nome in ("Arapiraca", "Maceió"):
        url = f"/candidatos/{base[nome][1]}"
        rh.post(url + "/mover", {"etapa": 1}, pagina=url)
    assert "Nenhuma etapa passou" in direcao.get("/painel").text
    assert len(chamadas) == 2


def test_gravacao_recusada_nao_invalida(nav, base, monkeypatch):  # noqa: F811
    chamadas, rh = contar(monkeypatch), nav("rh")
    rh.get("/painel")
    url = f"/candidatos/{base['Maceió'][1]}"
    rh.post(url + "/contratar", pagina=url)  # não está na última etapa
    rh.get("/painel")
    assert len(chamadas) == 1


def test_cada_perfil_tem_o_seu(app, nav, base):  # noqa: F811
    assert "Cargo Maceió" in nav("rh").get("/painel").text
    assert "Cargo Maceió" not in nav("supervisor").get("/painel").text
    assert "Cargo Maceió" in nav("direcao").get("/painel").text


def test_trocar_unidade_do_supervisor_vale_na_hora(app, nav, base):  # noqa: F811
    sup, adm = nav("supervisor"), nav("admin")
    assert "Cargo Arapiraca" in sup.get("/painel").text
    with app.app_context():
        id_ = db.session.scalar(db.select(Usuario.id).filter_by(perfil="supervisor"))
    adm.post(f"/admin/usuarios/{id_}", {"nome": "S", "email": "supervisor@x.test", "perfil": "supervisor", "ativo": "on",
                                       "unidades": base["Maceió_unidade"]})
    html = sup.get("/painel").text
    assert "Cargo Maceió" in html and "Cargo Arapiraca" not in html


def test_arquivos_visuais_ficam_no_navegador(nav):
    n = nav()
    pagina = n.get("/entrar")
    urls = re.findall(r'(?:href|src)="(/static/[^"]+)"', pagina.text)
    assert len(urls) == 3 and all("?v=" in u for u in urls)
    assert all("immutable" in n.get(u).headers["Cache-Control"] for u in urls)
    assert "immutable" not in n.get("/static/app.js").headers.get("Cache-Control", "")
    assert pagina.headers["Cache-Control"] == "no-store"


def test_consultas_por_pagina(app, nav):
    """Com cache quente, o número de consultas não cresce com a quantidade de dados."""
    from sqlalchemy import event
    app.test_cli_runner().invoke(args=["dados-demo"])
    n, total = nav("rh"), []
    n.get("/painel")
    with app.app_context():
        assert db.session.scalar(db.select(db.func.count(Candidatura.id))) == 34
        event.listen(db.engine, "before_cursor_execute", lambda *a: total.append(a[2]))
        n.get("/painel")
    assert len(total) <= 10
