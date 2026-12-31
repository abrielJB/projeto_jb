"""Guarda cálculos prontos na memória e refaz só quando algum dado muda.

O banco tem um contador (`versao_dados`) que sobe a cada gravação. Ele entra na chave, então todos os
processos do servidor deixam de usar o resultado antigo no mesmo instante, sem Redis nem limpeza manual.
"""
import time
from collections import OrderedDict
from threading import Lock

from sqlalchemy import event

from ..extensoes import db
from ..modelos import Configuracao
from .tempo import hoje

CHAVE = "versao_dados"
MAXIMO = 500
_guardados, _trava = OrderedDict(), Lock()


def marcar_mudanca():
    """Chamado pela auditoria. O contador sobe no fim da transação, para a trava durar o mínimo."""
    db.session.info["mudou"] = True


@event.listens_for(db.session, "before_commit")
def _subir_versao(sessao):
    if not sessao.info.pop("mudou", False):
        return
    sessao.flush()
    r = sessao.execute(db.update(Configuracao).where(Configuracao.chave == CHAVE).values(valor=Configuracao.valor + 1)
                       .execution_options(synchronize_session=False))
    if not r.rowcount:
        sessao.execute(db.insert(Configuracao).values(chave=CHAVE, valor=1))


@event.listens_for(db.session, "after_rollback")
def _esquecer(sessao):
    sessao.info.pop("mudou", None)


def _escopo(usuario):
    """Supervisor tem cache próprio: nunca recebe o resultado de outra pessoa."""
    return usuario.perfil, usuario.id if usuario.perfil == "supervisor" else None


def lembrar(nome, usuario, calcular, *parametros, segundos=600):
    """O resultado é compartilhado: quem recebe não deve alterá-lo."""
    versao = db.session.scalar(db.select(Configuracao.valor).filter_by(chave=CHAVE))
    chave = (str(db.engine.url), nome, _escopo(usuario), parametros, versao, hoje())
    agora = time.monotonic()
    with _trava:
        achado = _guardados.get(chave)
        if achado and achado[0] > agora:
            _guardados.move_to_end(chave)
            return achado[1]
    valor = calcular()
    with _trava:
        _guardados[chave] = (agora + segundos, valor)
        while len(_guardados) > MAXIMO:
            _guardados.popitem(last=False)
    return valor


def limpar():
    with _trava:
        _guardados.clear()
