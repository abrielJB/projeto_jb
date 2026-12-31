from datetime import timedelta

import pytest

from app.extensoes import agora, db
from app.modelos import Candidato, Candidatura, Etapa, Movimentacao, Unidade, Usuario, Vaga
from app.servicos.indicadores import calcular
from app.servicos.tempo import hoje


@pytest.fixture
def base(app):
    """Uma vaga em cada unidade, com um candidato em cada."""
    with app.app_context():
        rh = db.session.scalar(db.select(Usuario).filter_by(perfil="rh"))
        ids = {}
        for nome, dias in (("Arapiraca", 40), ("Maceió", 10)):
            u = db.session.scalar(db.select(Unidade).filter_by(nome=nome))
            v = Vaga(cargo=f"Cargo {nome}", setor="TI", unidade_id=u.id, responsavel_rh_id=rh.id, prazo_dias=30,
                     aberta_em=hoje() - timedelta(days=dias))
            db.session.add(v)
            db.session.flush()
            ids[nome] = (v.id, _candidato(v, rh, f"Pessoa {nome}", 4, 9))
            ids[nome + "_unidade"] = u.id
        db.session.commit()
        return ids


def _candidato(v, rh, nome, ordem, ha, situacao="em_processo", fim=None):
    p = Candidato(nome=nome, telefone=f"8299{abs(hash(nome)) % 10**7:07}", descartar_em=hoje())
    e = db.session.scalar(db.select(Etapa).filter_by(ordem=ordem))
    db.session.add(p)
    db.session.flush()
    t = agora() - timedelta(days=ha)
    c = Candidatura(candidato_id=p.id, vaga_id=v.id, origem="Sólides", responsavel_id=rh.id, etapa_id=e.id, etapa_desde=t,
                    inscrito_em=t, situacao=situacao, encerrado_em=None if fim is None else agora() - timedelta(days=fim))
    db.session.add(c)
    db.session.flush()
    return c.id


# ---------- Critério de pronto da etapa 2 ----------
def test_da_inscricao_a_contratacao(app, nav, base):
    n, vaga = nav("rh"), base["Maceió"][0]
    r = n.post("/candidatos/novo", {"vaga": vaga, "nome": "Teste", "telefone": "(82) 98888-7777", "origem": "Sólides"})
    url = r.location
    with app.app_context():
        etapas = [e.id for e in Etapa.todas()]
    n.post(url + "/contratar", pagina=url)
    assert "Só é possível contratar" in n.get(url).text
    for e in etapas[1:]:
        assert n.post(url + "/mover", {"etapa": e}, pagina=url).status_code == 302
    n.post(url + "/contratar", pagina=url)
    with app.app_context():
        c = db.session.get(Candidatura, int(url.rsplit("/", 1)[1]))
        assert (c.situacao, c.vaga.situacao, c.vaga.encerrada_em) == ("contratado", "preenchida", hoje())
        assert [m.evento for m in c.movimentacoes] == ["etapa"] * 8 + ["contratado"]
    n.post(url + "/reabrir", pagina=url)
    with app.app_context():
        assert db.session.get(Vaga, vaga).situacao == "aberta"


def test_encerrado_nao_se_move_e_motivo_e_obrigatorio(app, nav, base):
    n, cid = nav("rh"), base["Maceió"][1]
    url = f"/candidatos/{cid}"
    n.post(url + "/encerrar", {"motivo": 999}, pagina=url)
    assert "Escolha o motivo" in n.get(url).text
    n.post(url + "/encerrar", {"motivo": 1, "detalhe": "x"}, pagina=url)
    n.post(url + "/mover", {"etapa": 1}, pagina=url)
    assert "já foi encerrado" in n.get(url).text


def test_mesmo_contato_nao_duplica(app, nav, base):
    n = nav("rh")
    dados = {"vaga": base["Maceió"][0], "nome": "A", "email": "a@x.test", "telefone": "82988887777"}
    n.post("/candidatos/novo", dados)
    assert n.post("/candidatos/novo", dados).status_code == 400
    n.post("/candidatos/novo", {**dados, "vaga": base["Arapiraca"][0], "telefone": ""})
    with app.app_context():
        assert db.session.scalar(db.select(db.func.count(Candidato.id)).filter_by(email="a@x.test")) == 1


# ---------- Quem vê o quê ----------
def test_supervisor_so_ve_e_nao_altera(app, nav, base):
    n = nav("supervisor")
    vaga, cid = base["Arapiraca"]
    outra, outro = base["Maceió"]
    assert n.get(f"/vagas/{outra}").status_code == n.get(f"/candidatos/{outro}").status_code == 404
    for url in ("/processo", "/candidatos", "/vagas/", f"/processo?unidade={base['Maceió_unidade']}"):
        assert "Pessoa Maceió" not in n.get(url).text and "Cargo Maceió" not in n.get(url).text
    html = n.get(f"/candidatos/{cid}").text
    with app.app_context():
        telefone = db.session.get(Candidatura, cid).candidato.telefone
    assert "Pessoa Arapiraca" in html and telefone not in html
    assert telefone in nav("rh").get(f"/candidatos/{cid}").text
    for acao in ("mover", "encerrar", "contratar", "reabrir"):
        assert n.post(f"/candidatos/{cid}/{acao}", {"etapa": 1}, pagina="/painel").status_code == 403
    for url in ("/vagas/nova", f"/vagas/{vaga}/editar", "/candidatos/novo"):
        assert n.get(url).status_code == 403


def test_direcao_nao_ve_candidatos(nav, base):
    n = nav("direcao")
    assert "Cargo Arapiraca" in n.get("/painel").text and "Pessoa" not in n.get("/painel").text
    for url in ("/processo", "/candidatos", f"/candidatos/{base['Maceió'][1]}", "/vagas/", f"/vagas/{base['Maceió'][0]}"):
        assert n.get(url).status_code == 403


# ---------- Critério de pronto da etapa 3 ----------
def test_painel_bate_com_contagem_manual(app, base):
    with app.app_context():
        rh = db.session.scalar(db.select(Usuario).filter_by(perfil="rh"))
        v = db.session.get(Vaga, base["Maceió"][0])
        v.quantidade = 3
        _candidato(v, rh, "B", 2, 1)
        _candidato(v, rh, "C", 4, 4)
        _candidato(v, rh, "D", 8, 20, "contratado", 0)
        _candidato(v, rh, "E", 2, 20, "reprovado", 5)
        _candidato(v, rh, "F", 2, 120, "desistiu", 100)  # fora do período de 90 dias
        db.session.commit()
        d = calcular(rh)
        assert [(x["cargo"], x["excesso"]) for x in d["abertas"]] == [("Cargo Arapiraca", 10), ("Cargo Maceió", -20)]
        assert len(d["atrasadas"]) == 1
        # Entrevista com supervisor: 9, 9 e 4 dias
        assert d["gargalo"]["nome"] == "Entrevista com supervisor" and d["gargalo"]["media"] == pytest.approx(22 / 3)
        assert d["numeros"] == {
            "Candidatos cadastrados": 7, "Em processo": 4, "Posições abertas": 3, "Contratados": 1, "Reprovados": 1,
            "Desistências": 0, "Vagas preenchidas": 0, "Dias até contratar (média)": 20, "Taxa de conversão": "50%"}
        assert d["meses"][-1]["n"] == 1 and d["meta"] == 3
        sup = db.session.scalar(db.select(Usuario).filter_by(perfil="supervisor"))
        assert calcular(sup)["numeros"]["Candidatos cadastrados"] == 1


def test_filtro_de_parados_usa_o_limite_da_etapa(app, nav, base):
    n = nav("rh")
    assert "Pessoa Maceió" in n.get("/candidatos?parados=1").text
    with app.app_context():
        c = db.session.get(Candidatura, base["Maceió"][1])
        c.etapa_desde = agora() - timedelta(days=5)  # exatamente no limite
        db.session.commit()
    assert "Pessoa Maceió" not in n.get("/candidatos?parados=1").text


def test_mudar_prazo_muda_o_painel(app, nav, base):
    adm, direcao = nav("admin"), nav("direcao")
    assert "O maior gargalo é" in direcao.get("/painel").text
    with app.app_context():
        dados = {f"etapa_{e.id}": 50 for e in Etapa.todas()}
    adm.post("/admin/prazos", {**dados, "meta_mes": 9, "prazo_vaga": 45, "retencao_dias": 90})
    html = direcao.get("/painel").text
    assert "Nenhuma etapa passou do limite" in html and "Meta: 9" in html
    adm.post("/admin/prazos", {**dados, "meta_mes": 0, "prazo_vaga": 45, "retencao_dias": 90})
    assert "Meta: 9" in direcao.get("/painel").text


def test_vaga_regras(app, nav, base):
    n = nav("rh")
    ok = {"cargo": "X", "setor": "TI", "unidade": base["Maceió_unidade"], "quantidade": 1, "prazo_dias": 30, "minimo_candidatos": 1}
    assert n.post("/vagas/nova", ok).status_code == 302
    for ruim in ({"quantidade": 0}, {"unidade": 999}, {"setor": "?"}, {"cargo": ""}):
        assert n.post("/vagas/nova", {**ok, **ruim}).status_code == 400
    with app.app_context():
        sup = db.session.scalar(db.select(Usuario).filter_by(perfil="supervisor")).id
    assert n.post("/vagas/nova", {**ok, "supervisor": sup}).status_code == 400  # supervisor de Arapiraca
    assert n.post(f"/vagas/{base['Maceió'][0]}/editar", {**ok, "situacao": "preenchida"}).status_code == 400


def test_dados_demo(app):
    r = app.test_cli_runner()
    for args in (["dados-demo"], ["dados-demo", "--refazer"]):
        assert r.invoke(args=args).exit_code == 0
    with app.app_context():
        assert db.session.scalar(db.select(db.func.count(Candidatura.id))) == 34
        assert db.session.scalar(db.select(db.func.count(Movimentacao.id))) > 100
        direcao = db.session.scalar(db.select(Usuario).filter_by(perfil="direcao"))
        d = calcular(direcao)
        assert (len(d["abertas"]), len(d["atrasadas"]), d["gargalo"]["nome"]) == (11, 4, "Entrevista com supervisor")
