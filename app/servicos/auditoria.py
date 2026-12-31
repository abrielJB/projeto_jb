from flask import g

from ..extensoes import db
from ..modelos import Auditoria
from .cache import marcar_mudanca

# Não mudam nenhum dado mostrado nas telas
SO_LEITURA = {"login", "login_recusado", "logout", "conta_bloqueada", "documento_aberto", "curriculo_aberto", "relatorio_baixado"}


def registrar(acao, entidade, entidade_id=None, usuario_id=None, **detalhe):
    """Entra na mesma transação da ação. Não passe senha nem dado de candidato."""
    atual = getattr(g, "usuario", None)
    if acao not in SO_LEITURA:
        marcar_mudanca()
    db.session.add(Auditoria(
        usuario_id=usuario_id or (atual.id if atual else None),
        acao=acao, entidade=entidade, entidade_id=entidade_id, detalhe=detalhe or None,
    ))
