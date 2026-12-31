"""Fim do prazo de retenção: apaga a identificação e os arquivos e mantém só os números."""
from ..extensoes import agora, db
from ..modelos import Candidato, Candidatura
from .auditoria import registrar
from .documentos import apagar_arquivo
from .tempo import hoje


def vencidos():
    """Quem está em processo ou foi contratado não entra: contratado segue outra regra de guarda."""
    mantidos = db.select(Candidatura.candidato_id).where(Candidatura.situacao.in_(("em_processo", "contratado")))
    return db.session.scalars(db.select(Candidato).where(
        Candidato.descartar_em < hoje(), Candidato.anonimizado_em.is_(None), Candidato.id.not_in(mantidos))).all()


def descartar():
    arquivos, lista = [], vencidos()
    for p in lista:
        arquivos.append(p.curriculo)
        p.formacao = p.experiencia = p.curriculo = None
        p.nome, p.telefone, p.email, p.anonimizado_em = "Dados removidos", None, None, agora()
        for c in db.session.scalars(db.select(Candidatura).filter_by(candidato_id=p.id)):
            c.motivo = None
            for m in c.movimentacoes:
                m.observacao = None
            for e in c.entrevistas:
                e.parecer = None
            for d in c.documentos:
                arquivos.append(d.arquivo)
                d.arquivo = None
        registrar("dados_descartados", "candidato", p.id)
    db.session.commit()
    for nome in arquivos:
        apagar_arquivo(nome)
    return len(lista)
