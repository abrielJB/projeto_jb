from flask import Blueprint, flash, g, redirect, render_template, request, url_for

from ..extensoes import db
from ..modelos import (FORMATOS_ENTREVISTA, ORIGENS, SITUACOES, SITUACOES_DOCUMENTO, TIPOS_ENTREVISTA, Candidato, Candidatura,
                       Etapa, Motivo, Vaga)
from ..servicos import documentos as docs
from ..servicos import entrevistas as ent
from ..servicos import fichas, processo
from ..servicos.permissoes import (candidatura_ou_404, candidaturas_visiveis, exige, unidades_visiveis, vaga_ou_404,
                                    vagas_visiveis)
from ..servicos.tempo import corte_parado

bp = Blueprint("processo", __name__)
ORDENS = {"recentes": Candidatura.inscrito_em.desc(), "parados": Candidatura.etapa_desde.asc(), "nome": Candidato.nome.asc()}


def _filtrar(consulta):
    a = request.args
    f = {"q": a.get("q", "").strip(), "unidade": a.get("unidade", type=int), "vaga": a.get("vaga", type=int),
         "etapa": a.get("etapa", type=int), "situacao": a.get("situacao", "em_processo"),
         "parados": a.get("parados") == "1", "ordem": a.get("ordem", "parados")}
    if f["q"]:
        consulta = consulta.where(Candidato.nome.icontains(f["q"], autoescape=True)
                                  | Vaga.cargo.icontains(f["q"], autoescape=True))
    if f["unidade"]:
        consulta = consulta.where(Vaga.unidade_id == f["unidade"])
    if f["vaga"]:
        consulta = consulta.where(Candidatura.vaga_id == f["vaga"])
    if f["etapa"]:
        consulta = consulta.where(Candidatura.etapa_id == f["etapa"])
    return consulta, f


def _opcoes():
    return {"unidades": db.session.scalars(unidades_visiveis(g.usuario)).all(), "etapas": Etapa.todas(),
            "vagas": db.session.scalars(vagas_visiveis(g.usuario).where(Vaga.situacao == "aberta").order_by(Vaga.cargo)).all()}


@bp.get("/processo")
@exige("rh", "supervisor")
def quadro():
    consulta, f = _filtrar(candidaturas_visiveis(g.usuario))
    itens = db.session.scalars(consulta.where(Candidatura.situacao == "em_processo", Vaga.situacao == "aberta")
                               .order_by(Candidatura.etapa_desde)
                               .options(db.contains_eager(Candidatura.vaga), db.contains_eager(Candidatura.candidato))).all()
    return render_template("processo/quadro.html", itens=itens, f=f, **_opcoes())


@bp.get("/candidatos")
@exige("rh", "supervisor")
def lista():
    consulta, f = _filtrar(candidaturas_visiveis(g.usuario))
    if f["parados"]:
        f["situacao"] = "em_processo"
        consulta = consulta.where(Vaga.situacao == "aberta", db.or_(*(
            db.and_(Candidatura.etapa_id == e.id, Candidatura.etapa_desde < corte_parado(e.limite_dias))
            for e in Etapa.todas())))
    if f["situacao"] in SITUACOES:
        consulta = consulta.where(Candidatura.situacao == f["situacao"])
    consulta = consulta.order_by(ORDENS.get(f["ordem"], ORDENS["parados"]), Candidatura.id).options(
        db.contains_eager(Candidatura.vaga), db.contains_eager(Candidatura.candidato))
    return render_template("processo/lista.html", pagina=db.paginate(consulta, per_page=20, max_per_page=20), f=f,
                           situacoes=SITUACOES, **_opcoes())


@bp.route("/candidatos/novo", methods=["GET", "POST"])
@exige("rh")
def novo():
    if request.method == "POST":
        f = request.form
        vaga = vaga_ou_404(g.usuario, f.get("vaga", 0, type=int))
        origem = f.get("origem") if f.get("origem") in ORIGENS else "Outra"
        try:
            c, reaproveitou = processo.inscrever(vaga, f.get("nome"), f.get("telefone"), f.get("email"), origem, g.usuario)
            nome = c.candidato.nome
            antigo = fichas.trocar_curriculo(c.candidato, request.files.get("curriculo"))
            db.session.commit()
            docs.apagar_arquivo(antigo)
        except processo.RegraErro as e:
            db.session.rollback()
            flash(str(e), "erro")
            return render_template("processo/novo.html", origens=ORIGENS, f=f, **_opcoes()), 400
        flash(f"Já havia um cadastro com esse contato ({nome}). A inscrição usou o cadastro existente."
              if reaproveitou else "Candidato inscrito.")
        return redirect(url_for("processo.ver", id_=c.id))
    return render_template("processo/novo.html", origens=ORIGENS, f=request.args, **_opcoes())


@bp.get("/candidatos/<int:id_>")
@exige("rh", "supervisor")
def ver(id_):
    c = candidatura_ou_404(g.usuario, id_)
    rh = g.usuario.eh_rh
    # Documentos nem chegam à tela de quem não é do RH.
    return render_template("processo/ver.html", c=c, etapas=Etapa.todas(), situacoes=SITUACOES, tipos=TIPOS_ENTREVISTA,
                           entrevistadores=ent.entrevistadores(c.vaga) if rh else [],
                           pode_registrar=lambda e: ent.pode_registrar(g.usuario, e),
                           documentos=docs.situacao_por_tipo(c) if rh and docs.liberado(c) else None,
                           faltando=docs.faltando(c) if rh and docs.liberado(c) else [],
                           situacoes_documento=SITUACOES_DOCUMENTO, formatos=FORMATOS_ENTREVISTA,
                           motivos=db.session.scalars(db.select(Motivo).filter_by(ativo=True).order_by(Motivo.id)).all())


@bp.route("/candidatos/<int:id_>/editar", methods=["GET", "POST"])
@exige("rh")
def editar(id_):
    c = candidatura_ou_404(g.usuario, id_)
    if request.method == "GET":
        return render_template("processo/editar.html", c=c, f=c.candidato)
    try:
        with db.session.no_autoflush:
            antigo = fichas.editar(c.candidato, request.form, request.files.get("curriculo"))
        db.session.commit()
        docs.apagar_arquivo(antigo)
    except processo.RegraErro as e:
        db.session.rollback()
        flash(str(e), "erro")
        return render_template("processo/editar.html", c=c, f=request.form), 400
    flash("Ficha salva.")
    return redirect(url_for("processo.ver", id_=id_))


@bp.post("/candidatos/<int:id_>/<acao>")
@exige("rh")
def agir(id_, acao):
    candidatura_ou_404(g.usuario, id_)
    f = request.form
    try:
        if acao == "mover":
            c = processo.mover(id_, f.get("etapa", 0, type=int), g.usuario, f.get("observacao"))
            db.session.flush()
            db.session.refresh(c)
            mensagem = f"{c.candidato.nome} está em {c.etapa.nome}."
        elif acao == "encerrar":
            processo.encerrar(id_, f.get("motivo", type=int), f.get("detalhe"), g.usuario)
            mensagem = "Processo encerrado."
        elif acao == "contratar":
            _, cheia = processo.contratar(id_, g.usuario)
            mensagem = "Contratação registrada." + (" A vaga foi marcada como preenchida." if cheia else "")
        elif acao == "reabrir":
            processo.reabrir(id_, g.usuario)
            mensagem = "Processo reaberto."
        else:
            raise processo.RegraErro("Ação desconhecida.")
        db.session.commit()
        flash(mensagem)
    except processo.RegraErro as e:
        db.session.rollback()
        flash(str(e), "erro")
    if f.get("voltar") == "quadro":
        return redirect(url_for("processo.quadro", unidade=f.get("unidade") or None, vaga=f.get("vaga") or None))
    return redirect(url_for("processo.ver", id_=id_))
