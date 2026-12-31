from flask import Blueprint, abort, flash, g, redirect, request, send_file, url_for

from ..extensoes import db
from ..modelos import Documento, TipoDocumento
from ..servicos import documentos as docs
from ..servicos.auditoria import registrar
from ..servicos.erros import RegraErro
from ..servicos.permissoes import candidatura_ou_404, exige

bp = Blueprint("documentos", __name__)


@bp.post("/candidatos/<int:id_>/documentos/<int:tipo_id>")
@exige("rh")
def atualizar(id_, tipo_id):
    c = candidatura_ou_404(g.usuario, id_)
    tipo = db.session.get(TipoDocumento, tipo_id) or abort(404)
    try:
        antigo = docs.atualizar(c, tipo, request.form.get("situacao"), request.files.get("arquivo"), g.usuario)
        db.session.commit()
        docs.apagar_arquivo(antigo)
        flash("Documento atualizado.")
    except RegraErro as e:
        db.session.rollback()
        flash(str(e), "erro")
    return redirect(url_for("processo.ver", id_=id_, _anchor="documentos"))


def _enviar(nome, download):
    caminho = docs.pasta() / (nome or "")
    if not nome or not caminho.is_file():
        abort(404)
    extensao = caminho.suffix[1:]
    return send_file(caminho, mimetype=docs.TIPOS_MIME[extensao], as_attachment=True, download_name=f"{download}.{extensao}")


@bp.get("/candidatos/<int:id_>/curriculo")
@exige("rh")
def curriculo(id_):
    pessoa = candidatura_ou_404(g.usuario, id_).candidato
    resposta = _enviar(pessoa.curriculo, f"curriculo-{pessoa.id}")
    registrar("curriculo_aberto", "candidato", pessoa.id)
    db.session.commit()
    return resposta


@bp.get("/documentos/<int:id_>")
@exige("rh")
def abrir(id_):
    d = db.session.get(Documento, id_) or abort(404)
    candidatura_ou_404(g.usuario, d.candidatura_id)
    resposta = _enviar(d.arquivo, f"candidatura-{d.candidatura_id}-documento-{d.id}")
    registrar("documento_aberto", "documento", d.id, candidatura=d.candidatura_id)
    db.session.commit()
    return resposta
