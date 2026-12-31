from datetime import datetime

from ..extensoes import agora, db
from ..modelos import FORMATOS_ENTREVISTA, TIPOS_ENTREVISTA, Candidatura, Entrevista, Usuario
from .auditoria import registrar
from .erros import RegraErro
from .permissoes import candidaturas_visiveis
from .tempo import FUSO, dia, hoje


def entrevistadores(vaga):
    """RH e os supervisores da unidade da vaga."""
    todos = db.session.scalars(db.select(Usuario).where(Usuario.ativo, Usuario.perfil.in_(("rh", "supervisor")))
                               .order_by(Usuario.nome)).all()
    return [u for u in todos if u.perfil == "rh" or vaga.unidade_id in [x.id for x in u.unidades]]


def entrevistas_visiveis(usuario):
    ids = candidaturas_visiveis(usuario).with_only_columns(Candidatura.id)
    return db.select(Entrevista).where(Entrevista.candidatura_id.in_(ids))


def pode_registrar(usuario, e):
    return usuario.eh_rh or (usuario.perfil == "supervisor" and e.entrevistador_id == usuario.id)


def marcar(c, tipo, entrevistador_id, quando, usuario, formato="presencial", local=None):
    if c.situacao != "em_processo":
        raise RegraErro("Este processo já foi encerrado.")
    if tipo not in TIPOS_ENTREVISTA:
        raise RegraErro("Escolha o tipo de entrevista.")
    if formato not in FORMATOS_ENTREVISTA:
        raise RegraErro("Escolha o formato.")
    if entrevistador_id not in [u.id for u in entrevistadores(c.vaga)]:
        raise RegraErro("Escolha quem vai entrevistar.")
    try:
        momento = datetime.fromisoformat(quando or "").replace(tzinfo=FUSO)
    except ValueError:
        raise RegraErro("Informe a data e a hora.") from None
    if momento < agora():
        raise RegraErro("Escolha uma data e hora no futuro.")
    e = Entrevista(candidatura_id=c.id, tipo=tipo, entrevistador_id=entrevistador_id, marcada_para=momento,
                   formato=formato, local=(local or "").strip()[:200] or None)
    db.session.add(e)
    db.session.flush()
    registrar("entrevista_marcada", "entrevista", e.id, candidatura=c.id)
    return e


def resultado(e, situacao, nota, parecer, usuario):
    if e.situacao != "marcada" and not usuario.eh_rh:
        raise RegraErro("O resultado já foi registrado. Peça ao RH para corrigir.")
    if situacao not in ("realizada", "faltou", "cancelada"):
        raise RegraErro("Escolha o resultado.")
    if situacao != "cancelada" and dia(e.marcada_para) > hoje():
        raise RegraErro("A entrevista ainda não aconteceu.")
    if situacao == "realizada" and nota not in range(1, 6):
        raise RegraErro("Dê uma nota de 1 a 5.")
    e.situacao, e.nota = situacao, nota if situacao == "realizada" else None
    e.parecer = (parecer or "").strip()[:2000] or None
    registrar("entrevista_" + situacao, "entrevista", e.id, candidatura=e.candidatura_id)
