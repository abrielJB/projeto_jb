"""Dados dos relatórios. Usa as mesmas definições do painel."""
from collections import Counter

from ..extensoes import db
from ..modelos import SITUACOES, Candidatura, Etapa, Vaga
from .indicadores import media
from .permissoes import vagas_visiveis
from .tempo import dia, dias_desde


def gerar(usuario, de, ate, unidade=None, vaga=None, responsavel=None, etapa=None, situacao=None):
    """Processos que estiveram em andamento em algum momento entre `de` e `ate`."""
    consulta = vagas_visiveis(usuario)
    if unidade:
        consulta = consulta.where(Vaga.unidade_id == unidade)
    if vaga:
        consulta = consulta.where(Vaga.id == vaga)
    vagas = db.session.scalars(consulta.order_by(Vaga.aberta_em)).all()
    busca = db.select(Candidatura).where(Candidatura.vaga_id.in_(consulta.with_only_columns(Vaga.id)))
    if responsavel:
        busca = busca.where(Candidatura.responsavel_id == responsavel)
    if etapa:
        busca = busca.where(Candidatura.etapa_id == etapa)
    if situacao in SITUACOES:
        busca = busca.where(Candidatura.situacao == situacao)
    cands = [c for c in db.session.scalars(busca.order_by(Candidatura.inscrito_em).options(
        db.selectinload(Candidatura.movimentacoes), db.joinedload(Candidatura.candidato), db.joinedload(Candidatura.vaga)))
        if dia(c.inscrito_em) <= ate and (not c.encerrado_em or dia(c.encerrado_em) >= de)]
    encerradas = [c for c in cands if c.encerrado_em and dia(c.encerrado_em) <= ate]
    n = Counter(c.situacao for c in encerradas)
    tempo = media((dia(c.encerrado_em) - dia(c.inscrito_em)).days for c in encerradas if c.situacao == "contratado")
    resumo = [
        ("Inscritos no período", sum(dia(c.inscrito_em) >= de for c in cands)),
        ("Em processo hoje", sum(c.situacao == "em_processo" and c.vaga.situacao == "aberta" for c in cands)),
        ("Contratados", n["contratado"]), ("Reprovados", n["reprovado"]), ("Desistências", n["desistiu"]),
        ("Taxa de conversão", f"{round(n['contratado'] / len(encerradas) * 100)}%" if encerradas else "–"),
        ("Dias até contratar (média)", "–" if tempo is None else round(tempo)),
    ]
    por_vaga = Counter((c.vaga_id, c.situacao) for c in cands)
    filtrado = bool(responsavel or etapa or situacao)
    com_dados = {c.vaga_id for c in cands}
    return {
        "de": de, "ate": ate, "resumo": resumo, "etapas": conversao_por_etapa(cands),
        "motivos": _motivos(encerradas),
        "vagas": [{"cargo": v.cargo, "unidade": v.unidade.nome, "situacao": v.situacao_nome, "aberta_em": v.aberta_em,
                   "posicoes": v.quantidade, **{s: por_vaga[v.id, s] for s in SITUACOES}}
                  for v in vagas if v.id in com_dados or (not filtrado and v.situacao == "aberta" and v.aberta_em <= ate)],
        # A direção recebe só números consolidados.
        "candidatos": None if usuario.perfil == "direcao" else [
            {"nome": c.candidato.nome, "vaga": c.vaga.cargo, "unidade": c.vaga.unidade.nome, "origem": c.origem,
             "responsavel": c.responsavel.nome, "etapa": c.etapa.nome, "situacao": c.situacao_nome,
             "motivo": c.motivo_padrao.nome if c.motivo_padrao else None,
             "inscrito": dia(c.inscrito_em), "encerrado": dia(c.encerrado_em) if c.encerrado_em else None,
             "dias": (dia(c.encerrado_em) - dia(c.inscrito_em)).days if c.encerrado_em else dias_desde(c.inscrito_em)}
            for c in cands],
    }


def _motivos(encerradas):
    n = Counter((c.situacao, c.motivo_padrao.nome if c.motivo_padrao else "Não informado")
                for c in encerradas if c.situacao in ("reprovado", "desistiu"))
    return [{"situacao": SITUACOES[s], "motivo": m, "n": q} for (s, m), q in sorted(n.items(), key=lambda x: (-x[1], x[0]))]


def conversao_por_etapa(cands):
    etapas = Etapa.todas()
    ordem = {e.id: e.ordem for e in etapas}
    chegaram, sairam, avancaram = Counter(), Counter(), Counter()
    for c in cands:
        passou = {ordem[m.etapa_id] for m in c.movimentacoes if m.evento == "etapa"}
        for o in passou:
            chegaram[o] += 1
            avancou = max(passou) > o or c.situacao == "contratado"
            avancaram[o] += avancou
            sairam[o] += avancou or c.situacao != "em_processo"
    return [{"nome": e.nome, "chegaram": chegaram[e.ordem], "sairam": sairam[e.ordem], "avancaram": avancaram[e.ordem],
             "taxa": round(avancaram[e.ordem] / sairam[e.ordem] * 100) if sairam[e.ordem] else None} for e in etapas]
