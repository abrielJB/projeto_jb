"""Calendário de entrevistas: dia, semana (a partir de segunda) e mês."""
from calendar import Calendar
from collections import defaultdict
from datetime import date, timedelta

from ..extensoes import db
from ..modelos import Candidatura, Entrevista, Vaga
from .entrevistas import entrevistas_visiveis
from .tempo import dia, hoje, inicio_do_dia

MESES = "janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro dezembro".split()
SEMANA = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]


def montar(usuario, ver, base, unidade=None):
    if ver == "dia":
        dias, titulo = [base], f"{SEMANA[base.weekday()]}, {base.day} de {MESES[base.month - 1]} de {base.year}"
        antes, depois = base - timedelta(days=1), base + timedelta(days=1)
    elif ver == "mes":
        dias = [d for d in Calendar().itermonthdates(base.year, base.month)]
        titulo = f"{MESES[base.month - 1]} de {base.year}"
        antes = (base.replace(day=1) - timedelta(days=1)).replace(day=1)
        depois = (base.replace(day=28) + timedelta(days=4)).replace(day=1)
    else:
        inicio = base - timedelta(days=base.weekday())
        dias, antes, depois = [inicio + timedelta(days=i) for i in range(7)], base - timedelta(days=7), base + timedelta(days=7)
        titulo = f"{dias[0]:%d/%m} a {dias[-1]:%d/%m/%Y}"
    consulta = entrevistas_visiveis(usuario).where(
        Entrevista.marcada_para >= inicio_do_dia(dias[0]), Entrevista.marcada_para < inicio_do_dia(dias[-1] + timedelta(days=1)))
    if unidade:
        consulta = consulta.join(Entrevista.candidatura).join(Candidatura.vaga).where(Vaga.unidade_id == unidade)
    por_dia = defaultdict(list)
    for e in db.session.scalars(consulta.order_by(Entrevista.marcada_para)):
        por_dia[dia(e.marcada_para)].append(e)
    return {"titulo": titulo, "antes": antes, "depois": depois,
            "dias": [{"data": d, "semana": SEMANA[d.weekday()], "hoje": d == hoje(), "fora": ver == "mes" and d.month != base.month,
                      "itens": por_dia[d]} for d in dias]}


def ler_data(texto):
    try:
        d = date.fromisoformat(texto or "")
        return d if 2000 <= d.year <= 2100 else hoje()
    except ValueError:
        return hoje()
