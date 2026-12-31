from flask import Blueprint, flash, g, redirect, render_template, request, url_for

from ..extensoes import db
from ..modelos import SETORES, SITUACOES_VAGA, Candidatura, Configuracao, Unidade, Usuario, Vaga
from ..servicos.auditoria import registrar
from ..servicos.permissoes import exige, unidades_visiveis, vaga_ou_404, vagas_visiveis
from ..servicos.processo import contratados
from ..servicos.tempo import hoje

bp = Blueprint("vagas", __name__, url_prefix="/vagas")


@bp.get("/")
@exige("rh", "supervisor")
def lista():
    a = request.args
    q, situacao, unidade = a.get("q", "").strip(), a.get("situacao", "aberta"), a.get("unidade", type=int)
    consulta = vagas_visiveis(g.usuario).order_by(Vaga.aberta_em, Vaga.id)
    if q:
        consulta = consulta.where(Vaga.cargo.icontains(q, autoescape=True))
    if situacao in SITUACOES_VAGA:
        consulta = consulta.where(Vaga.situacao == situacao)
    if unidade:
        consulta = consulta.where(Vaga.unidade_id == unidade)
    pagina = db.paginate(consulta, per_page=20, max_per_page=20)
    ativos = dict(db.session.execute(db.select(Candidatura.vaga_id, db.func.count()).where(
        Candidatura.vaga_id.in_([v.id for v in pagina.items]), Candidatura.situacao == "em_processo"
    ).group_by(Candidatura.vaga_id)).all())
    return render_template("vagas/lista.html", pagina=pagina, ativos=ativos, hoje=hoje(), situacoes=SITUACOES_VAGA,
                           unidades=db.session.scalars(unidades_visiveis(g.usuario)).all(),
                           filtros={"q": q, "situacao": situacao, "unidade": unidade})


def _supervisores():
    return db.session.scalars(db.select(Usuario).filter_by(perfil="supervisor", ativo=True).order_by(Usuario.nome)).all()


def _formulario(v, status=200):
    return render_template("vagas/formulario.html", v=v, setores=SETORES, supervisores=_supervisores(),
                           situacoes=SITUACOES_VAGA, unidades=db.session.scalars(unidades_visiveis(g.usuario)).all()), status


def _preencher(v):
    f = request.form
    v.cargo, v.setor = f.get("cargo", "").strip(), f.get("setor", "")
    v.requisitos = f.get("requisitos", "").strip()[:4000] or None
    v.unidade_id, v.supervisor_id = f.get("unidade", type=int), f.get("supervisor", type=int)
    numeros = {k: f.get(k, type=int) for k in ("quantidade", "prazo_dias", "minimo_candidatos")}
    for k, n in numeros.items():
        setattr(v, k, n)
    if not v.cargo or len(v.cargo) > 120:
        return "Informe o cargo, com até 120 letras."
    if v.setor not in SETORES:
        return "Escolha o setor."
    if any(n is None or not 1 <= n <= 999 for n in numeros.values()):
        return "Quantidade, prazo e mínimo de candidatos precisam ser de 1 a 999."
    if not db.session.scalar(unidades_visiveis(g.usuario).where(Unidade.id == v.unidade_id)):
        return "Escolha a unidade."
    if v.supervisor_id:
        s = db.session.get(Usuario, v.supervisor_id)
        if not s or s.perfil != "supervisor" or v.unidade_id not in [u.id for u in s.unidades]:
            return "Este supervisor não responde pela unidade escolhida."
    if v.id and v.quantidade < contratados(v.id):
        return "A quantidade é menor que o número de contratados."
    return None


def _mudar_situacao(v):
    nova = request.form.get("situacao", v.situacao)
    if nova not in SITUACOES_VAGA:
        return "Situação inválida."
    if nova == "aberta" and contratados(v.id) >= v.quantidade:
        return "Todas as posições já foram preenchidas. Aumente a quantidade para reabrir."
    if nova == "preenchida" and contratados(v.id) == 0:
        return "Não é possível marcar como preenchida sem nenhum contratado."
    if nova != v.situacao:
        v.situacao, v.encerrada_em = nova, (hoje() if nova in ("preenchida", "cancelada") else None)
    return None


@bp.route("/nova", methods=["GET", "POST"])
@exige("rh")
def nova():
    v = Vaga(cargo="", setor="", quantidade=1, minimo_candidatos=3, prazo_dias=Configuracao.ler("prazo_vaga"), situacao="aberta")
    if request.method == "GET":
        return _formulario(v)
    erro = _preencher(v)
    if erro:
        flash(erro, "erro")
        return _formulario(v, 400)
    v.responsavel_rh_id, v.aberta_em = g.usuario.id, hoje()
    db.session.add(v)
    db.session.flush()
    registrar("vaga_criada", "vaga", v.id)
    db.session.commit()
    flash("Vaga criada.")
    return redirect(url_for("vagas.ver", id_=v.id))


@bp.route("/<int:id_>/editar", methods=["GET", "POST"])
@exige("rh")
def editar(id_):
    v = vaga_ou_404(g.usuario, id_)
    if request.method == "GET":
        return _formulario(v)
    with db.session.no_autoflush:
        erro = _preencher(v) or _mudar_situacao(v)
        if erro:
            flash(erro, "erro")
            resposta = _formulario(v, 400)
            db.session.rollback()
            return resposta
    registrar("vaga_editada", "vaga", v.id, situacao=v.situacao)
    db.session.commit()
    flash("Vaga salva.")
    return redirect(url_for("vagas.ver", id_=v.id))


@bp.get("/<int:id_>")
@exige("rh", "supervisor")
def ver(id_):
    v = vaga_ou_404(g.usuario, id_)
    ordem = {"em_processo": 0, "contratado": 1}
    lista = sorted(v.candidaturas, key=lambda c: (ordem.get(c.situacao, 2), -c.etapa.ordem, c.etapa_desde))
    return render_template("vagas/ver.html", v=v, lista=lista, feitos=contratados(v.id), idade=(hoje() - v.aberta_em).days)
