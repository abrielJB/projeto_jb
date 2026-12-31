from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from ..extensoes import agora, db
from ..modelos import Entrevista
from ..servicos import agenda as cal
from ..servicos import alertas as alt
from ..servicos import entrevistas as ent
from ..servicos.erros import RegraErro
from ..servicos.permissoes import candidatura_ou_404, exige, unidade_ou_404, unidades_visiveis

bp = Blueprint("entrevistas", __name__)


@bp.get("/entrevistas")
@exige("rh", "supervisor")
def agenda():
    ver = request.args.get("ver") if request.args.get("ver") in ("dia", "semana", "mes") else "semana"
    base, unidade = cal.ler_data(request.args.get("data")), request.args.get("unidade", type=int)
    if unidade:
        unidade_ou_404(g.usuario, unidade)
    return render_template("entrevistas/agenda.html", a=cal.montar(g.usuario, ver, base, unidade), ver=ver, base=base, unidade=unidade,
                           agora=agora(), unidades=db.session.scalars(unidades_visiveis(g.usuario)).all())


@bp.get("/avisos")
@exige("rh", "supervisor")
def avisos():
    return render_template("entrevistas/avisos.html", grupos=alt.calcular(g.usuario))


@bp.post("/candidatos/<int:id_>/entrevistas")
@exige("rh")
def marcar(id_):
    c, f = candidatura_ou_404(g.usuario, id_), request.form
    try:
        ent.marcar(c, f.get("tipo"), f.get("entrevistador", type=int), f.get("quando"), g.usuario,
                   f.get("formato", "presencial"), f.get("local"))
        db.session.commit()
        flash("Entrevista marcada.")
    except RegraErro as e:
        db.session.rollback()
        flash(str(e), "erro")
    return redirect(url_for("processo.ver", id_=id_, _anchor="entrevistas"))


@bp.post("/entrevistas/<int:id_>/resultado")
@exige("rh", "supervisor")
def resultado(id_):
    e = db.session.scalar(ent.entrevistas_visiveis(g.usuario).where(Entrevista.id == id_)) or abort(404)
    if not ent.pode_registrar(g.usuario, e):
        abort(403)
    candidatura, f = e.candidatura_id, request.form
    try:
        ent.resultado(e, f.get("situacao"), f.get("nota", type=int), f.get("parecer"), g.usuario)
        db.session.commit()
        flash("Resultado registrado.")
    except RegraErro as erro:
        db.session.rollback()
        flash(str(erro), "erro")
    return redirect(url_for("processo.ver", id_=candidatura, _anchor="entrevistas"))
