"""Avisos calculados na hora. Cada um vai para quem precisa agir."""
from datetime import timedelta

from ..extensoes import agora, db
from ..modelos import Candidatura, Entrevista, Etapa, Vaga
from .cache import lembrar
from .documentos import faltando
from .entrevistas import entrevistas_visiveis
from .permissoes import candidaturas_visiveis, vagas_visiveis
from .tempo import corte_parado, hoje, inicio_do_dia


def _parados(usuario):
    consulta = candidaturas_visiveis(usuario).where(
        Candidatura.situacao == "em_processo", Vaga.situacao == "aberta",
        db.or_(*(db.and_(Candidatura.etapa_id == e.id, Candidatura.etapa_desde < corte_parado(e.limite_dias))
                 for e in Etapa.todas())))
    return db.session.scalars(consulta.order_by(Candidatura.etapa_desde)).all()


def calcular(usuario):
    """[(título, tipo, itens)]. Só devolve grupos com itens."""
    if usuario.perfil not in ("admin", "rh", "supervisor"):
        return []
    rh = usuario.eh_rh
    parados = _parados(usuario)
    do_supervisor = [c for c in parados if c.etapa.dono == "supervisor"]
    entrevistas = entrevistas_visiveis(usuario).where(Entrevista.situacao == "marcada").order_by(Entrevista.marcada_para)
    if not rh:
        entrevistas = entrevistas.where(Entrevista.entrevistador_id == usuario.id)
    amanha = inicio_do_dia(hoje() + timedelta(days=2))
    grupos = [
        ("Entrevistas sem resultado registrado", "entrevista",
         db.session.scalars(entrevistas.where(Entrevista.marcada_para < agora())).all()),
        ("Entrevistas de hoje e amanhã", "entrevista",
         db.session.scalars(entrevistas.where(Entrevista.marcada_para >= agora(), Entrevista.marcada_para < amanha)).all()),
    ]
    if rh:
        grupos += [
            ("Parados com o RH", "candidatura", [c for c in parados if c.etapa.dono == "rh"]),
            ("Parados com o supervisor", "candidatura", do_supervisor),
            ("Documentos faltando", "documento", _sem_documentos(usuario)),
            ("Vagas com poucos candidatos", "vaga", _poucos(usuario)),
        ]
    else:
        # Vaga sem supervisor definido aparece para todos os supervisores da unidade.
        grupos.append(("Parados esperando você", "candidatura",
                       [c for c in do_supervisor if c.vaga.supervisor_id in (usuario.id, None)]))
    return [g for g in grupos if g[2]]


def _sem_documentos(usuario):
    etapa = db.session.scalar(db.select(Etapa).filter_by(nome="Documentação"))
    if not etapa:
        return []
    lista = db.session.scalars(candidaturas_visiveis(usuario).join(Candidatura.etapa).where(
        Candidatura.situacao == "em_processo", Etapa.ordem >= etapa.ordem)).all()
    return [(c, f) for c in lista if (f := faltando(c))]


def _poucos(usuario):
    ativos = (db.select(db.func.count(Candidatura.id)).where(
        Candidatura.vaga_id == Vaga.id, Candidatura.situacao == "em_processo").correlate(Vaga).scalar_subquery())
    linhas = db.session.execute(vagas_visiveis(usuario).add_columns(ativos).where(
        Vaga.situacao == "aberta", ativos < Vaga.minimo_candidatos).order_by(Vaga.aberta_em)).all()
    return [(v, n) for v, n in linhas]


def quantidade(usuario):
    """Aparece no menu de toda página. Vale por 1 minuto porque o horário das entrevistas também conta."""
    return lembrar("avisos", usuario, lambda: sum(len(itens) for _, _, itens in calcular(usuario)), segundos=60)
