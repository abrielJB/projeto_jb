from datetime import date, timedelta
from io import BytesIO

from flask import Blueprint, abort, current_app, flash, g, render_template, request, send_file

from ..extensoes import db
from ..modelos import SITUACOES, Etapa, Usuario, Vaga
from ..servicos import exportar, relatorios
from ..servicos.auditoria import registrar
from ..servicos.permissoes import exige, unidade_ou_404, unidades_visiveis, vaga_ou_404, vagas_visiveis
from ..servicos.tempo import hoje

bp = Blueprint("relatorios", __name__, url_prefix="/relatorios")
FORMATOS = {"xlsx": (exportar.excel, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
            "pdf": (exportar.pdf, "application/pdf")}


def _data(campo, padrao):
    try:
        return date.fromisoformat(request.args.get(campo, ""))
    except ValueError:
        return padrao


def _filtros():
    a = request.args
    f = {"de": _data("de", hoje() - timedelta(days=90)), "ate": _data("ate", hoje())}
    f.update({k: a.get(k, type=int) for k in ("unidade", "vaga", "responsavel", "etapa")}, situacao=a.get("situacao") or None)
    if f["de"] > f["ate"]:
        flash("A data inicial é maior que a final. Mostrando os últimos 90 dias.", "erro")
        f["de"], f["ate"] = hoje() - timedelta(days=90), hoje()
    if f["unidade"]:
        unidade_ou_404(g.usuario, f["unidade"])
    if f["vaga"]:
        vaga_ou_404(g.usuario, f["vaga"])
    return f


@bp.get("/")
@exige("rh", "supervisor", "direcao")
def ver():
    f = _filtros()
    return render_template("relatorios/ver.html", r=relatorios.gerar(g.usuario, **f), f=f, etapas=Etapa.todas(),
                           situacoes=SITUACOES, unidades=db.session.scalars(unidades_visiveis(g.usuario)).all(),
                           vagas=db.session.scalars(vagas_visiveis(g.usuario).order_by(Vaga.cargo)).all(),
                           responsaveis=db.session.scalars(db.select(Usuario).where(Usuario.perfil.in_(("rh", "admin"))).order_by(Usuario.nome)).all())


@bp.get("/baixar.<formato>")
@exige("rh", "supervisor", "direcao")
def baixar(formato):
    if formato not in FORMATOS:
        abort(404)
    f = _filtros()
    montar, mime = FORMATOS[formato]
    aviso = None if current_app.config["PRODUCAO"] else "DADOS FICTÍCIOS: ambiente de teste"
    conteudo = montar(relatorios.gerar(g.usuario, **f), aviso)
    registrar("relatorio_baixado", "relatorio", formato=formato, de=str(f["de"]), ate=str(f["ate"]))
    db.session.commit()
    return send_file(BytesIO(conteudo), mimetype=mime, as_attachment=True, download_name=f"recrutamento-jb-{f['de']}-a-{f['ate']}.{formato}")
