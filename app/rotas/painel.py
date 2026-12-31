from flask import Blueprint, g, redirect, render_template, request, url_for

from ..extensoes import db
from ..servicos.indicadores import calcular
from ..servicos.permissoes import exige, unidade_ou_404, unidades_visiveis

bp = Blueprint("painel", __name__)


@bp.get("/")
def inicio():
    return redirect(url_for("painel.painel"))


@bp.get("/painel")
@exige("rh", "supervisor", "direcao")
def painel():
    unidade = request.args.get("unidade", type=int)
    if unidade:
        unidade_ou_404(g.usuario, unidade)
    periodo = request.args.get("periodo", 90, type=int)
    periodo = periodo if periodo in (30, 90, 180) else 90
    return render_template("inicio.html", d=calcular(g.usuario, unidade, periodo), unidade=unidade, periodo=periodo,
                           origem=request.args.get("ver") == "origem",
                           unidades=db.session.scalars(unidades_visiveis(g.usuario)).all())

