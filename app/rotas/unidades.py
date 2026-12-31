from flask import Blueprint, g, render_template, request

from ..servicos.indicadores import comparar_unidades
from ..servicos.permissoes import exige, unidade_ou_404

bp = Blueprint("unidades", __name__, url_prefix="/unidades")
MEDIDAS = [("posicoes", "Posições abertas", ""), ("atrasadas", "Vagas atrasadas", "x"), ("em_processo", "Candidatos em processo", ""),
           ("parados", "Processos parados", "x"), ("contratados", "Contratações no período", "c")]


@bp.get("/")
@exige("rh", "supervisor", "direcao")
def comparar():
    periodo = request.args.get("periodo", 90, type=int)
    periodo = periodo if periodo in (30, 90, 180) else 90
    return render_template("unidades/comparar.html", linhas=comparar_unidades(g.usuario, periodo), medidas=MEDIDAS, periodo=periodo)


@bp.get("/<int:id_>")
@exige("rh", "supervisor", "direcao")
def ver(id_):
    u = unidade_ou_404(g.usuario, id_)
    linha = next(x for x in comparar_unidades(g.usuario, 90) if x["id"] == id_)
    return render_template("unidades/ver.html", u=u, linha=linha, medidas=MEDIDAS)
