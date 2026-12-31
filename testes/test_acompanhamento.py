import io
from datetime import timedelta

import pytest
from openpyxl import load_workbook
from pypdf import PdfReader

from app.extensoes import agora, db
from app.modelos import Auditoria, Candidatura, Documento, Entrevista, Etapa, TipoDocumento, Usuario, Vaga
from app.servicos import alertas, descarte
from app.servicos.indicadores import calcular
from app.servicos.relatorios import gerar
from app.servicos.tempo import FUSO, hoje
from test_recrutamento import base  # noqa: F401

PDF = b"%PDF-1.4 teste"


def pessoa(perfil):
    return db.session.scalar(db.select(Usuario).filter_by(perfil=perfil))


def futuro(dias=1):
    return (agora().astimezone(FUSO) + timedelta(days=dias)).strftime("%Y-%m-%dT%H:%M")


def levar(app, cid, etapa):
    with app.app_context():
        c = db.session.get(Candidatura, cid)
        c.etapa_id = db.session.scalar(db.select(Etapa.id).filter_by(nome=etapa))
        db.session.commit()


# ---------- Critério de pronto da etapa 4 ----------
def test_parado_aparece_para_a_pessoa_certa(app, nav, base):  # noqa: F811
    with app.app_context():
        grupos = {t: [c.candidato.nome for c in i] for t, tipo, i in alertas.calcular(pessoa("rh")) if tipo == "candidatura"}
        assert set(grupos) == {"Parados com o supervisor"} and len(grupos["Parados com o supervisor"]) == 2
        grupos = {t: [c.candidato.nome for c in i] for t, tipo, i in alertas.calcular(pessoa("supervisor"))}
        assert grupos == {"Parados esperando você": ["Pessoa Arapiraca"]}
        assert alertas.calcular(pessoa("direcao")) == []
    levar(app, base["Arapiraca"][1], "Triagem")
    assert "Nada pendente" in nav("supervisor").get("/avisos").text
    assert "Parados com o RH" in nav("rh").get("/avisos").text


def test_entrevista_do_agendamento_a_avaliacao(app, nav, base):  # noqa: F811
    rh, sup, cid = nav("rh"), nav("supervisor"), base["Arapiraca"][1]
    url = f"/candidatos/{cid}"
    with app.app_context():
        sid, did = pessoa("supervisor").id, pessoa("direcao").id
    dados = {"tipo": "supervisor", "entrevistador": sid, "quando": futuro()}
    for ruim in ({"quando": futuro(-1)}, {"quando": "x"}, {"entrevistador": did}, {"tipo": "?"}):
        rh.post(url + "/entrevistas", {**dados, **ruim}, pagina=url)
    with app.app_context():
        assert not db.session.scalar(db.select(Entrevista.id))
    rh.post(url + "/entrevistas", dados, pagina=url)
    with app.app_context():
        e = db.session.scalar(db.select(Entrevista))
        eid = e.id
    assert "Entrevistas de hoje e amanhã" in sup.get("/avisos").text
    ok = {"situacao": "realizada", "nota": 4, "parecer": "Bom perfil"}
    assert "ainda não aconteceu" in sup.post(f"/entrevistas/{eid}/resultado", ok, pagina=url, follow_redirects=True).text
    with app.app_context():
        db.session.get(Entrevista, eid).marcada_para = agora() - timedelta(hours=1)
        db.session.commit()
    assert "sem resultado" in sup.get("/avisos").text
    assert sup.post(f"/entrevistas/{eid}/resultado", ok, pagina=url).status_code == 302
    assert "Bom perfil" in rh.get(url).text
    assert "já foi registrado" in sup.post(f"/entrevistas/{eid}/resultado", ok, pagina="/painel", follow_redirects=True).text


def test_supervisor_nao_avalia_entrevista_de_outro(app, nav, base):  # noqa: F811
    with app.app_context():
        ids = []
        for nome in ("Arapiraca", "Maceió"):
            e = Entrevista(candidatura_id=base[nome][1], tipo="inicial", entrevistador_id=pessoa("rh").id, marcada_para=agora())
            db.session.add(e)
            db.session.flush()
            ids.append(e.id)
        db.session.commit()
    sup, d = nav("supervisor"), {"situacao": "faltou"}
    assert sup.post(f"/entrevistas/{ids[0]}/resultado", d, pagina="/painel").status_code == 403
    assert sup.post(f"/entrevistas/{ids[1]}/resultado", d, pagina="/painel").status_code == 404


def test_encerrar_cancela_entrevista(app, nav, base):  # noqa: F811
    rh, url = nav("rh"), f"/candidatos/{base['Maceió'][1]}"
    with app.app_context():
        rid = pessoa("rh").id
    rh.post(url + "/entrevistas", {"tipo": "inicial", "entrevistador": rid, "quando": futuro()}, pagina=url)
    rh.post(url + "/encerrar", {"motivo": 3}, pagina=url)
    with app.app_context():
        assert db.session.scalar(db.select(Entrevista)).situacao == "cancelada"


# ---------- Critério de pronto da etapa 5 ----------
def _enviar(rh, cid, tipo, conteudo, situacao="pendente"):
    url = f"/candidatos/{cid}"
    return rh.post(f"{url}/documentos/{tipo}", {"situacao": situacao, "arquivo": (io.BytesIO(conteudo), "../../x.pdf")},
                   pagina=url, content_type="multipart/form-data", follow_redirects=True).text


def test_so_rh_abre_arquivo_e_fica_registrado(app, nav, base, tmp_path):  # noqa: F811
    cid, rh = base["Arapiraca"][1], nav("rh")
    assert "a partir da etapa Documentação" in _enviar(rh, cid, 1, PDF)
    levar(app, cid, "Documentação")
    assert "Documento atualizado" in _enviar(rh, cid, 1, PDF)
    with app.app_context():
        d = db.session.scalar(db.select(Documento))
        did, primeiro = d.id, d.arquivo
        assert d.situacao == "recebido" and ".." not in primeiro
    for perfil in ("supervisor", "direcao"):
        n = nav(perfil)
        assert n.get(f"/documentos/{did}").status_code == 403
        assert n.post(f"/candidatos/{cid}/documentos/1", {"situacao": "aprovado"}, pagina="/minha-senha").status_code == 403
    assert "Documentos de admissão" not in nav("supervisor").get(f"/candidatos/{cid}").text
    assert nav("admin").get(f"/documentos/{did}").data == PDF
    r = rh.get(f"/documentos/{did}")
    assert r.data == PDF and r.headers["Content-Disposition"].startswith("attachment")
    with app.app_context():
        assert db.session.scalar(db.select(db.func.count()).select_from(Auditoria).filter_by(acao="documento_aberto")) == 2
    _enviar(rh, cid, 1, PDF + b"2")
    assert [p.name for p in (tmp_path / "docs").iterdir()] != [primeiro] and len(list((tmp_path / "docs").iterdir())) == 1


def test_arquivos_recusados(app, nav, base, tmp_path):  # noqa: F811
    cid, rh = base["Maceió"][1], nav("rh")
    levar(app, cid, "Documentação")
    assert "PDF, JPG ou PNG" in _enviar(rh, cid, 1, b"<html><script>")
    assert "passa de 5 MB" in _enviar(rh, cid, 1, PDF + b"0" * (5 * 1024 * 1024))
    with app.app_context():
        exame = db.session.scalar(db.select(TipoDocumento.id).filter_by(aceita_arquivo=False))
    assert "não aceita arquivo" in _enviar(rh, cid, exame, PDF)
    assert not (tmp_path / "docs").exists() or not list((tmp_path / "docs").iterdir())


# ---------- Critério de pronto da etapa 6 ----------
def test_relatorio_bate_com_o_painel(app):
    app.test_cli_runner().invoke(args=["dados-demo"])
    with app.app_context():
        for perfil in ("rh", "supervisor", "direcao"):
            u = pessoa(perfil)
            resumo, painel = dict(gerar(u, hoje() - timedelta(days=90), hoje())["resumo"]), calcular(u, None, 90)["numeros"]
            assert resumo["Em processo hoje"] == painel["Em processo"]
            for k in ("Contratados", "Reprovados", "Desistências", "Taxa de conversão", "Dias até contratar (média)"):
                assert resumo[k] == painel[k], (perfil, k)


def test_excel_e_pdf(app, nav, base):  # noqa: F811
    with app.app_context():
        db.session.get(Candidatura, base["Arapiraca"][1]).candidato.nome = "=1+1<b>"
        db.session.commit()
    abas = lambda r: load_workbook(io.BytesIO(r.data))
    livro = abas(nav("rh").get("/relatorios/baixar.xlsx"))
    cel = next(c for c in livro["Candidatos"]["A"] if c.value == "=1+1<b>")
    assert cel.data_type == "s"
    sup = abas(nav("supervisor").get("/relatorios/baixar.xlsx"))
    assert "Pessoa Maceió" not in [c.value for c in sup["Candidatos"]["A"]]
    direcao = nav("direcao")
    assert "Candidatos" not in abas(direcao.get("/relatorios/baixar.xlsx")).sheetnames
    texto = "".join(p.extract_text() for p in PdfReader(io.BytesIO(direcao.get("/relatorios/baixar.pdf").data)).pages)
    assert "Cargo Maceió" in texto and "Pessoa" not in texto and "FICTÍCIOS" in texto
    texto = "".join(p.extract_text() for p in PdfReader(io.BytesIO(nav("rh").get("/relatorios/baixar.pdf").data)).pages)
    assert "Pessoa Maceió" in " ".join(texto.split())


def test_filtros_do_relatorio(app, nav, base):  # noqa: F811
    sup = nav("supervisor")
    assert sup.get(f"/relatorios/?unidade={base['Maceió_unidade']}").status_code == 404
    assert sup.get(f"/relatorios/baixar.pdf?vaga={base['Maceió'][0]}").status_code == 404
    assert "maior que a final" in sup.get("/relatorios/?de=2026-12-01&ate=2026-01-01").text
    with app.app_context():
        r = lambda **k: len(gerar(pessoa("rh"), hoje() - timedelta(days=30), hoje(), **k)["candidatos"])
        assert (r(), r(situacao="contratado"), r(vaga=base["Maceió"][0])) == (2, 0, 1)


# ---------- Descarte (LGPD) ----------
def test_descarte_so_atinge_quem_venceu(app, nav, base, tmp_path):  # noqa: F811
    a, m = base["Arapiraca"][1], base["Maceió"][1]
    levar(app, m, "Documentação")
    _enviar(nav("rh"), m, 1, PDF)
    with app.app_context():
        for cid in (a, m):
            db.session.get(Candidatura, cid).candidato.descartar_em = hoje() - timedelta(days=1)
        db.session.commit()
        assert descarte.vencidos() == []  # ambos em processo
        c = db.session.get(Candidatura, m)
        c.situacao, c.encerrado_em, c.motivo = "reprovado", agora(), "motivo"
        db.session.commit()
        assert "Nada foi apagado" in app.test_cli_runner().invoke(args=["descartar-dados"]).output
        db.session.expire_all()
        assert db.session.get(Candidatura, m).candidato.nome == "Pessoa Maceió"
        app.test_cli_runner().invoke(args=["descartar-dados", "--confirmar"])
        db.session.expire_all()
        c = db.session.get(Candidatura, m)
        assert (c.candidato.nome, c.candidato.telefone, c.motivo) == ("Dados removidos", None, None)
        assert db.session.get(Candidatura, a).candidato.nome == "Pessoa Arapiraca"
    assert not list((tmp_path / "docs").iterdir())


def test_refazer_exemplo_so_admin_e_so_local(app, nav, base):  # noqa: F811
    assert nav("rh").post("/admin/refazer-exemplo", pagina="/minha-senha").status_code == 403
    adm = nav("admin")
    adm.post("/admin/refazer-exemplo", pagina="/admin/prazos")
    with app.app_context():
        assert not db.session.scalar(db.select(Vaga.id).filter_by(cargo="Cargo Maceió"))
        assert db.session.scalar(db.select(db.func.count(Vaga.id)).filter_by(situacao="aberta")) == 11
    app.config["PRODUCAO"] = True
    assert adm.post("/admin/refazer-exemplo", pagina="/admin/unidades").status_code == 404


def test_relatorio_semanal(app, tmp_path):
    app.instance_path = str(tmp_path)
    r = app.test_cli_runner().invoke(args=["relatorio-semanal"])
    assert r.exit_code == 0 and len(list((tmp_path / "relatorios").iterdir())) == 2


@pytest.mark.parametrize("perfil", ["rh", "supervisor"])
def test_telas_com_dados_demo(app, nav, perfil):
    app.test_cli_runner().invoke(args=["dados-demo"])
    n = nav(perfil)
    for url in ("/avisos", "/entrevistas", "/relatorios/", "/processo", "/candidatos", "/vagas/"):
        assert n.get(url).status_code == 200, url
    with app.app_context():
        ids = db.session.scalars(db.select(Candidatura.id).join(Vaga).where(Vaga.unidade.has(nome="Arapiraca"))).all()
    assert all(n.get(f"/candidatos/{i}").status_code == 200 for i in ids)
