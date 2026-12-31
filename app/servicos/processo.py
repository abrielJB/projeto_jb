"""Regras do processo seletivo. Nenhuma função aprova ou reprova alguém sozinha."""
from datetime import timedelta

from ..extensoes import agora, db
from ..modelos import Candidato, Candidatura, Configuracao, Entrevista, Etapa, Motivo, Movimentacao, Vaga
from .auditoria import registrar
from .erros import RegraErro
from .fichas import mesmo_contato, validar_contato
from .tempo import hoje


def _travar(modelo, id_):
    return db.session.scalar(db.select(modelo).where(modelo.id == id_).with_for_update()
                             .execution_options(populate_existing=True))


def _anotar(c, usuario, evento, observacao=None):
    db.session.add(Movimentacao(candidatura_id=c.id, etapa_id=c.etapa_id, usuario_id=usuario.id, evento=evento,
                                entrou_em=agora(), observacao=(observacao or "").strip()[:1000] or None))


def inscrever(vaga, nome, telefone, email, origem, usuario):
    """Devolve (candidatura, reaproveitou). O mesmo contato não vira dois cadastros."""
    nome, telefone, email = validar_contato(nome, telefone, email)
    if vaga.situacao != "aberta":
        raise RegraErro("Esta vaga não está aberta.")
    pessoa = mesmo_contato(telefone, email)
    descartar = hoje() + timedelta(days=Configuracao.ler("retencao_dias"))
    reaproveitou = pessoa is not None
    if pessoa:
        if db.session.scalar(db.select(Candidatura.id).filter_by(candidato_id=pessoa.id, vaga_id=vaga.id)):
            raise RegraErro(f"{pessoa.nome} já está inscrito nesta vaga.")
        pessoa.descartar_em = max(pessoa.descartar_em, descartar)
    else:
        pessoa = Candidato(nome=nome, telefone=telefone, email=email, descartar_em=descartar)
        db.session.add(pessoa)
        db.session.flush()
    momento = agora()
    c = Candidatura(candidato_id=pessoa.id, vaga_id=vaga.id, origem=origem, responsavel_id=usuario.id,
                    etapa_id=Etapa.todas()[0].id, etapa_desde=momento, inscrito_em=momento)
    db.session.add(c)
    db.session.flush()
    _anotar(c, usuario, "etapa")
    registrar("candidatura_criada", "candidatura", c.id, vaga=vaga.id)
    return c, reaproveitou


def _em_processo(id_):
    c = _travar(Candidatura, id_)
    if c.situacao != "em_processo":
        raise RegraErro("Este processo já foi encerrado.")
    return c


def _cancelar_entrevistas(c):
    db.session.execute(db.update(Entrevista).where(Entrevista.candidatura_id == c.id, Entrevista.situacao == "marcada")
                       .values(situacao="cancelada"))


def mover(id_, etapa_id, usuario, observacao=None):
    c = _em_processo(id_)
    etapa = db.session.get(Etapa, etapa_id)
    if not etapa:
        raise RegraErro("Etapa inválida.")
    if c.vaga.situacao != "aberta":
        raise RegraErro("A vaga não está aberta.")
    if etapa.id == c.etapa_id:
        return c
    anterior, c.etapa_id, c.etapa_desde = c.etapa_id, etapa.id, agora()
    _anotar(c, usuario, "etapa", observacao)
    registrar("etapa_alterada", "candidatura", c.id, de=anterior, para=etapa.id)
    return c


def encerrar(id_, motivo_id, detalhe, usuario):
    """O motivo escolhido já diz se foi reprovação ou desistência."""
    motivo = db.session.get(Motivo, motivo_id or 0)
    if not motivo or not motivo.ativo:
        raise RegraErro("Escolha o motivo.")
    c = _em_processo(id_)
    c.situacao, c.encerrado_em = motivo.situacao, agora()
    c.motivo_id, c.motivo = motivo.id, (detalhe or "").strip()[:1000] or None
    _cancelar_entrevistas(c)
    _anotar(c, usuario, motivo.situacao, ": ".join(x for x in (motivo.nome, c.motivo) if x))
    registrar(motivo.situacao, "candidatura", c.id, motivo=motivo.id)
    return c


def contratados(vaga_id):
    return db.session.scalar(db.select(db.func.count(Candidatura.id)).filter_by(vaga_id=vaga_id, situacao="contratado"))


def contratar(id_, usuario):
    """Devolve (candidatura, vaga_preenchida)."""
    vaga = _travar(Vaga, db.session.get(Candidatura, id_).vaga_id)
    c = _em_processo(id_)
    if c.etapa_id != Etapa.todas()[-1].id:
        raise RegraErro("Só é possível contratar quem está na última etapa.")
    if vaga.situacao != "aberta":
        raise RegraErro("A vaga não está aberta.")
    c.situacao, c.encerrado_em = "contratado", agora()
    _cancelar_entrevistas(c)
    _anotar(c, usuario, "contratado")
    registrar("contratado", "candidatura", c.id)
    db.session.flush()
    cheia = contratados(vaga.id) >= vaga.quantidade
    if cheia:
        vaga.situacao, vaga.encerrada_em = "preenchida", hoje()
        registrar("vaga_preenchida", "vaga", vaga.id)
    return c, cheia


def reabrir(id_, usuario):
    """Corrige um encerramento feito por engano. Reabre a vaga se ela tinha sido preenchida por esta pessoa."""
    vaga = _travar(Vaga, db.session.get(Candidatura, id_).vaga_id)
    c = _travar(Candidatura, id_)
    if c.situacao == "em_processo":
        raise RegraErro("Este processo já está aberto.")
    if vaga.situacao == "preenchida" and c.situacao == "contratado":
        vaga.situacao, vaga.encerrada_em = "aberta", None
    elif vaga.situacao != "aberta":
        raise RegraErro("Reabra a vaga antes de reabrir o candidato.")
    c.situacao, c.encerrado_em, c.motivo, c.motivo_id, c.etapa_desde = "em_processo", None, None, None, agora()
    _anotar(c, usuario, "reaberto")
    registrar("processo_reaberto", "candidatura", c.id)
    return c
