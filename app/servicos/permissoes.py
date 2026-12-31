"""Único lugar que decide quem vê o quê. Os próximos módulos devem usar estas funções."""
from functools import wraps

from flask import abort, g

from ..extensoes import db
from ..modelos import Candidatura, Unidade, Vaga, usuario_unidades


def publico(rota):
    rota.publica = True
    return rota


def exige(*perfis):
    def decorar(rota):
        @wraps(rota)
        def interna(*args, **kwargs):
            # O administrador entra em tudo
            if g.usuario.perfil not in (*perfis, "admin"):
                abort(403)
            return rota(*args, **kwargs)
        return interna
    return decorar


def unidades_visiveis(usuario):
    """Consulta com as unidades que o usuário pode ver."""
    consulta = db.select(Unidade).order_by(Unidade.nome)
    if usuario.perfil in ("admin", "rh", "direcao"):
        return consulta.where(Unidade.ativa)
    if usuario.perfil == "supervisor":
        return consulta.where(Unidade.ativa).join(usuario_unidades).where(
            usuario_unidades.c.usuario_id == usuario.id)
    return consulta.where(db.false())


def unidade_ou_404(usuario, unidade_id):
    """404, e não 403: não confirma que a unidade existe."""
    unidade = db.session.scalar(unidades_visiveis(usuario).where(Unidade.id == unidade_id))
    return unidade or abort(404)


def _ids_visiveis(usuario):
    return unidades_visiveis(usuario).with_only_columns(Unidade.id).order_by(None)


def vagas_visiveis(usuario):
    return db.select(Vaga).where(Vaga.unidade_id.in_(_ids_visiveis(usuario)))


def candidaturas_visiveis(usuario):
    """A direção não vê candidatos, só números consolidados."""
    consulta = db.select(Candidatura).join(Candidatura.vaga).join(Candidatura.candidato)
    if usuario.perfil not in ("admin", "rh", "supervisor"):
        return consulta.where(db.false())
    return consulta.where(Vaga.unidade_id.in_(_ids_visiveis(usuario)))


def vaga_ou_404(usuario, id_):
    return db.session.scalar(vagas_visiveis(usuario).where(Vaga.id == id_)) or abort(404)


def candidatura_ou_404(usuario, id_):
    return db.session.scalar(candidaturas_visiveis(usuario).where(Candidatura.id == id_)) or abort(404)
