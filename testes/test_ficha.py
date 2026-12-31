import io
import re
from datetime import datetime, timedelta

from app.extensoes import db
from app.modelos import Candidatura, Entrevista, Motivo, Usuario
from app.servicos.indicadores import calcular, comparar_unidades
from app.servicos.relatorios import gerar
from app.servicos.tempo import FUSO, hoje
from test_recrutamento import base  # noqa: F401

PDF = b"%PDF-1.4 curriculo"


def ficha(n, cid, arquivo=None, **dados):
    corpo = {"nome": "Novo Nome", "email": "novo@x.test", "formacao": "Técnico", "experiencia": "3 anos", **dados}
    if arquivo:
        corpo["curriculo"] = (io.BytesIO(arquivo), "cv.pdf")
    url = f"/candidatos/{cid}/editar"
    return n.post(url, corpo, content_type="multipart/form-data")


def test_editar_ficha_e_curriculo(app, nav, base, tmp_path):  # noqa: F811
    rh, cid = nav("rh"), base["Arapiraca"][1]
    assert ficha(rh, cid, PDF).status_code == 302
    r = rh.get(f"/candidatos/{cid}/curriculo")
    assert r.data == PDF and r.headers["Content-Disposition"].startswith("attachment")
    ficha(rh, cid, PDF + b"2")
    assert len(list((tmp_path / "docs").iterdir())) == 1  # o antigo foi apagado
    assert ficha(rh, cid, b"<html>").status_code == 400
    sup = nav("supervisor")
    html = sup.get(f"/candidatos/{cid}").text
    assert "Técnico" in html and "novo@x.test" not in html and "/curriculo" not in html
    assert sup.get(f"/candidatos/{cid}/curriculo").status_code == 403 == ficha_403(sup, cid)
    assert nav("direcao").get(f"/candidatos/{cid}/curriculo").status_code == 403


def ficha_403(n, cid):
    return n.get(f"/candidatos/{cid}/editar").status_code


def test_editar_nao_aceita_contato_de_outra_pessoa(nav, base):  # noqa: F811
    rh = nav("rh")
    ficha(rh, base["Arapiraca"][1])
    r = ficha(rh, base["Maceió"][1])
    assert r.status_code == 400 and "já está no cadastro de Novo Nome" in r.text
    assert ficha(rh, base["Arapiraca"][1], nome="").status_code == 400


def test_curriculo_na_inscricao(app, nav, base):  # noqa: F811
    rh = nav("rh")
    r = rh.post("/candidatos/novo", {"vaga": base["Maceió"][0], "nome": "C", "email": "c@x.test", "curriculo": (io.BytesIO(PDF), "a.pdf")},
                content_type="multipart/form-data")
    assert rh.get(r.location + "/curriculo").data == PDF


def test_motivo_define_situacao_e_entra_no_relatorio(app, nav, base):  # noqa: F811
    rh = nav("rh")
    for nome, motivo in (("Arapiraca", 1), ("Maceió", 3)):
        url = f"/candidatos/{base[nome][1]}"
        rh.post(url + "/encerrar", {"motivo": motivo, "detalhe": "sigiloso"}, pagina=url)
    with app.app_context():
        assert db.session.get(Candidatura, base["Maceió"][1]).situacao == "desistiu"
        u = db.session.scalar(db.select(Usuario).filter_by(perfil="rh"))
        assert gerar(u, hoje(), hoje())["motivos"] == [{"situacao": "Desistiu", "motivo": "Perfil", "n": 1},
                                                      {"situacao": "Reprovado", "motivo": "Perfil", "n": 1}]
    html = nav("supervisor").get(f"/candidatos/{base['Arapiraca'][1]}").text
    assert "Motivo do encerramento" in html and "sigiloso" not in html


def test_motivo_desativado_sai_da_lista(app, nav, base):  # noqa: F811
    nav("admin").post("/admin/motivos", {"id": 1, "nome": "Perfil"})
    with app.app_context():
        assert not db.session.get(Motivo, 1).ativo
    rh, url = nav("rh"), f"/candidatos/{base['Maceió'][1]}"
    rh.post(url + "/encerrar", {"motivo": 1}, pagina=url)
    assert "Escolha o motivo" in rh.get(url).text


def test_unidades_batem_com_o_painel(app, nav, base):  # noqa: F811
    with app.app_context():
        u = db.session.scalar(db.select(Usuario).filter_by(perfil="direcao"))
        linhas, total = comparar_unidades(u), calcular(u)
        assert sum(x["posicoes"] for x in linhas) == total["numeros"]["Posições abertas"] == 2
        assert sum(x["parados"] for x in linhas) == total["parados"] == 2
        assert {x["nome"]: x["atrasadas"] for x in linhas} == {"Arapiraca": 1, "Maceió": 0}
    assert "Maceió" in nav("direcao").get("/unidades/").text
    assert "Maceió" not in nav("supervisor").get("/unidades/").text


def test_calendario(app, nav, base):  # noqa: F811
    with app.app_context():
        rid = db.session.scalar(db.select(Usuario.id).filter_by(perfil="rh"))
        # 23h50 do último dia do mês em Alagoas já é o mês seguinte em UTC
        for nome, quando in (("Arapiraca", datetime(2027, 1, 31, 23, 50, tzinfo=FUSO)), ("Maceió", datetime(2027, 1, 13, 9, tzinfo=FUSO))):
            db.session.add(Entrevista(candidatura_id=base[nome][1], tipo="inicial", entrevistador_id=rid, marcada_para=quando))
        db.session.commit()
    rh = nav("rh")
    ve = lambda **q: re.findall(r'class="evento[^>]*>.*?</b> (Pessoa [^<\s]+)<', rh.get("/entrevistas", query_string=q).text)
    assert ve(ver="mes", data="2027-01-05") == ["Pessoa Maceió", "Pessoa Arapiraca"]
    assert ve(ver="dia", data="2027-01-31") == ["Pessoa Arapiraca"] and ve(ver="dia", data="2027-02-01") == []
    assert ve(ver="semana", data="2027-01-17") == ["Pessoa Maceió"] and ve(ver="semana", data="2027-01-18") == []
    assert ve(ver="mes", data="2027-01-05", unidade=base["Maceió_unidade"]) == ["Pessoa Maceió"]
    assert rh.get("/entrevistas?ver=x&data=lixo").status_code == 200
    sup = nav("supervisor")
    assert "Pessoa Maceió" not in sup.get("/entrevistas?ver=mes&data=2027-01-05").text
    assert sup.get(f"/entrevistas?unidade={base['Maceió_unidade']}").status_code == 404


def test_formato_da_entrevista(app, nav, base):  # noqa: F811
    rh, url = nav("rh"), f"/candidatos/{base['Maceió'][1]}"
    with app.app_context():
        rid = db.session.scalar(db.select(Usuario.id).filter_by(perfil="rh"))
    amanha = (datetime.now(FUSO) + timedelta(days=1)).strftime("%Y-%m-%dT%H:%M")
    d = {"tipo": "inicial", "entrevistador": rid, "quando": amanha, "formato": "online", "local": "Sala 2"}
    rh.post(url + "/entrevistas", {**d, "formato": "?"}, pagina=url)
    rh.post(url + "/entrevistas", d, pagina=url)
    with app.app_context():
        e = db.session.scalars(db.select(Entrevista)).all()
        assert [(x.formato, x.local) for x in e] == [("online", "Sala 2")]
