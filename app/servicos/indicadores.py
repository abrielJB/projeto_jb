"""Cálculos do painel. Nada aqui devolve nome ou contato de candidato."""
from collections import Counter, defaultdict
from datetime import date, timedelta

from ..extensoes import db
from ..modelos import Candidatura, Configuracao, Etapa, Vaga
from .cache import lembrar
from .permissoes import unidades_visiveis, vagas_visiveis
from .tempo import dia, dias_desde, hoje

MESES = "jan fev mar abr mai jun jul ago set out nov dez".split()


def media(valores):
    valores = list(valores)
    return sum(valores) / len(valores) if valores else None


def _ultimos_meses(n):
    a, m = hoje().year, hoje().month
    lista = []
    for _ in range(n):
        lista.append((a, m))
        a, m = (a, m - 1) if m > 1 else (a - 1, 12)
    return lista[::-1]


def calcular(usuario, unidade_id=None, periodo=90):
    return lembrar("painel", usuario, lambda: _calcular(usuario, unidade_id, periodo), unidade_id, periodo)


def _calcular(usuario, unidade_id, periodo):
    consulta = vagas_visiveis(usuario)
    if unidade_id:
        consulta = consulta.where(Vaga.unidade_id == unidade_id)
    vagas = db.session.scalars(consulta.options(db.joinedload(Vaga.unidade), db.joinedload(Vaga.supervisor))).all()
    por_id = {v.id: v for v in vagas}
    ids = consulta.with_only_columns(Vaga.id)
    cands = db.session.scalars(db.select(Candidatura).where(Candidatura.vaga_id.in_(ids))).all()
    etapas = {e.id: e for e in Etapa.todas()}
    ativos = [c for c in cands if c.situacao == "em_processo" and por_id[c.vaga_id].situacao == "aberta"]
    inicio = hoje() - timedelta(days=periodo)
    encerradas = [c for c in cands if c.encerrado_em and dia(c.encerrado_em) >= inicio]
    contagem = Counter(c.situacao for c in encerradas)
    feitos = Counter(c.vaga_id for c in cands if c.situacao == "contratado")

    ativos_da_vaga, encerrados_da_vaga = defaultdict(list), defaultdict(list)
    for c in ativos:
        ativos_da_vaga[c.vaga_id].append(c)
    for c in cands:
        if c.encerrado_em:
            encerrados_da_vaga[c.vaga_id].append(c)

    linhas_etapa = []
    for e in etapas.values():
        tempos = [dias_desde(c.etapa_desde) for c in ativos if c.etapa_id == e.id]
        linhas_etapa.append({"nome": e.nome, "limite": e.limite_dias, "n": len(tempos), "media": media(tempos)})
    fora = [e for e in linhas_etapa if e["n"] and e["media"] > e["limite"]]
    gargalo = max(fora, key=lambda e: e["media"] / e["limite"], default=None)

    abertas = [_vaga_aberta(v, ativos_da_vaga[v.id], etapas, feitos[v.id], encerrados_da_vaga[v.id])
               for v in vagas if v.situacao == "aberta"]
    abertas.sort(key=lambda v: -v["excesso"])

    contratacoes = Counter((dia(c.encerrado_em).year, dia(c.encerrado_em).month) for c in cands if c.situacao == "contratado")
    preenchidas = [v for v in vagas if v.situacao == "preenchida" and v.encerrada_em >= inicio]
    return {
        "abertas": abertas,
        "atrasadas": [v for v in abertas if v["excesso"] > 0],
        "etapas": linhas_etapa,
        "gargalo": gargalo,
        "parados": sum(dias_desde(c.etapa_desde) > etapas[c.etapa_id].limite_dias for c in ativos),
        "meses": [{"nome": MESES[m - 1], "n": contratacoes[(a, m)]} for a, m in _ultimos_meses(6)],
        # A meta é da empresa toda: não aparece para um recorte.
        "meta": None if unidade_id or usuario.perfil == "supervisor" else Configuracao.ler("meta_mes"),
        "origens": _origens(cands, inicio),
        "numeros": {
            "Candidatos cadastrados": len({c.candidato_id for c in cands}),
            "Em processo": len(ativos),
            "Posições abertas": sum(v["faltam"] for v in abertas),
            "Contratados": contagem["contratado"],
            "Reprovados": contagem["reprovado"],
            "Desistências": contagem["desistiu"],
            "Vagas preenchidas": len(preenchidas),
            "Dias até contratar (média)": _arredondar(media((dia(c.encerrado_em) - dia(c.inscrito_em)).days
                                                    for c in encerradas if c.situacao == "contratado")),
            "Taxa de conversão": f"{round(contagem['contratado'] / len(encerradas) * 100)}%" if encerradas else "–",
        },
    }


def comparar_unidades(usuario, periodo=90):
    """Uma linha por unidade, com as mesmas contas do painel."""
    linhas = []
    for u in db.session.scalars(unidades_visiveis(usuario)).all():
        d = calcular(usuario, u.id, periodo)
        linhas.append({"id": u.id, "nome": u.nome, "posicoes": d["numeros"]["Posições abertas"], "atrasadas": len(d["atrasadas"]),
                       "em_processo": d["numeros"]["Em processo"], "parados": d["parados"], "contratados": d["numeros"]["Contratados"],
                       "supervisores": sorted(x.nome for x in u.usuarios if x.perfil == "supervisor" and x.ativo)})
    return linhas


def _arredondar(n):
    return "–" if n is None else round(n)


def _vaga_aberta(v, ativos, etapas, feitos, encerrados):
    idade = (hoje() - v.aberta_em).days
    if ativos:
        etapa = max((etapas[c.etapa_id] for c in ativos), key=lambda e: e.ordem)
        parado = max(dias_desde(c.etapa_desde) for c in ativos if c.etapa_id == etapa.id)
        nome = etapa.nome
        dono = "RH" if etapa.dono == "rh" else (v.supervisor.nome if v.supervisor else "Supervisor não definido")
    else:
        ultimo = max([v.aberta_em, *(dia(c.encerrado_em) for c in encerrados)])
        parado, nome, dono = (hoje() - ultimo).days, "Sem candidatos", "RH: buscar candidatos"
    return {"id": v.id, "cargo": v.cargo, "unidade": v.unidade.nome, "idade": idade, "prazo": v.prazo_dias,
            "excesso": idade - v.prazo_dias, "etapa": nome, "parado": parado, "dono": dono,
            "faltam": v.quantidade - feitos, "poucos": len(ativos) < v.minimo_candidatos}


def _origens(cands, inicio: date):
    """Candidatos inscritos no período e quantos deles já foram contratados."""
    recentes = [c for c in cands if dia(c.inscrito_em) >= inicio]
    total = Counter(c.origem for c in recentes)
    certos = Counter(c.origem for c in recentes if c.situacao == "contratado")
    return sorted(({"nome": o, "n": n, "contratados": certos[o]} for o, n in total.items()),
                  key=lambda x: (-x["contratados"], -x["n"], x["nome"]))
