"""Dados FICTÍCIOS para teste local, com datas contadas a partir de hoje."""
from datetime import timedelta

from .extensoes import agora, db
from .modelos import (Candidato, Candidatura, Documento, Entrevista, Etapa, Motivo, Movimentacao, TipoDocumento, Unidade, Usuario,
                      Vaga)
from .servicos.documentos import apagar_arquivo
from .servicos.tempo import hoje

VAGAS = [  # cargo, setor, unidade, aberta há quantos dias, posições
    ("Consultor Comercial", "Comercial", "Aracaju", 47, 2), ("Analista de Suporte", "TI", "Maceió", 41, 1),
    ("Analista de Sinistros", "Operações", "Arapiraca", 38, 1), ("Executivo de Contas", "Comercial", "Aracaju", 34, 1),
    ("Desenvolvedor Júnior", "TI", "Arapiraca", 24, 1), ("Recepcionista", "Administrativo", "Maceió", 21, 1),
    ("Assistente Administrativo", "Administrativo", "Arapiraca", 18, 1), ("Analista Financeiro", "Financeiro", "Maceió", 15, 1),
    ("Consultor Pós-Venda", "Operações", "Arapiraca", 12, 2), ("Assistente de Cobrança", "Financeiro", "Arapiraca", 9, 1),
    ("Consultor Comercial", "Comercial", "Maceió", 6, 3)]
SO, TP, IN, LI, IG = "Sólides", "Tráfego Pago", "Indicação Interna", "LinkedIn/Gupy", "Instagram Orgânico"
CANDIDATOS = [  # vaga, origem, dias desde a entrada em cada etapa, desfecho, dias desde o desfecho
    (0, TP, [30, 28, 25, 13]), (0, SO, [26, 25, 22, 10]), (0, TP, [33, 31], "reprovado", 29),
    (1, LI, [31, 30, 24, 11]), (1, LI, [28, 26, 22], "desistiu", 15), (2, SO, [27, 25, 20, 16, 12, 10, 8]),
    (2, SO, [30, 29], "reprovado", 26), (3, TP, [25, 23, 19], "reprovado", 14), (3, IN, [9, 7, 5]),
    (4, LI, [17, 15, 10, 5]), (4, LI, [14, 13], "reprovado", 11), (5, IG, [8, 2]), (5, IG, [3, 1]), (6, IN, [12, 10, 3]),
    (6, SO, [11, 9, 6, 4, 1]), (7, SO, [10, 9, 6, 3]), (8, IG, [1]), (8, SO, [5, 4]), (9, IN, [2]), (10, TP, [2]), (10, SO, [0])]
HISTORICO = [(28, 3, SO), (40, 10, IN), (62, 33, IN), (70, 38, TP), (75, 45, SO), (96, 64, SO), (101, 72, LI),
             (124, 95, IN), (131, 100, SO), (139, 106, TP), (160, 127, IN), (168, 135, SO), (190, 158, IG)]


def limpar():
    for nome in [*db.session.scalars(db.select(Documento.arquivo)), *db.session.scalars(db.select(Candidato.curriculo))]:
        apagar_arquivo(nome)
    for modelo in (Documento, Entrevista, Movimentacao, Candidatura, Candidato, Vaga):
        db.session.execute(db.delete(modelo))


def complementar():
    """Entrevistas e documentos fictícios para os candidatos fictícios em andamento."""
    motivos = db.session.scalars(db.select(Motivo).order_by(Motivo.id)).all()
    sem_motivo = db.session.scalars(db.select(Candidatura).where(
        Candidatura.situacao.in_(("reprovado", "desistiu")), Candidatura.motivo_id.is_(None), Candidatura.motivo == "Motivo fictício"))
    for i, c in enumerate(sem_motivo.all()):
        opcoes = [m for m in motivos if m.situacao == c.situacao]
        c.motivo_padrao = opcoes[i % 2] if len(opcoes) > 1 else None
    for p in db.session.scalars(db.select(Candidato).where(Candidato.email.endswith("@exemplo.test"), Candidato.formacao.is_(None))):
        p.formacao, p.experiencia = "Ensino médio completo (fictício).", "2 anos em função parecida (fictício)."
    if db.session.scalar(db.select(Entrevista.id).limit(1)):
        return
    ativos = db.session.scalars(db.select(Candidatura).join(Candidatura.candidato).join(Candidatura.etapa).where(
        Candidatura.situacao == "em_processo", Candidato.email.endswith("@exemplo.test")).order_by(Candidatura.id)).all()
    rh = db.session.scalar(db.select(Usuario).filter_by(perfil="rh", ativo=True).limit(1))
    base = agora().replace(minute=0, second=0, microsecond=0)
    # Dias a partir de hoje: duas vencidas sem resultado, uma amanhã, o resto mais adiante.
    dias = iter([-3, 1, -1, 2, 4])
    for c in ativos:
        if c.etapa.ordem >= 4 and rh:
            db.session.add(Entrevista(candidatura_id=c.id, tipo="inicial", entrevistador_id=rh.id, situacao="realizada", nota=4,
                                      parecer="Parecer fictício.", marcada_para=c.etapa_desde - timedelta(days=1)))
        if c.etapa.ordem == 4 and c.vaga.supervisor_id:
            db.session.add(Entrevista(candidatura_id=c.id, tipo="supervisor", entrevistador_id=c.vaga.supervisor_id,
                                      marcada_para=base + timedelta(days=next(dias, 5)), formato="online" if c.id % 2 else "presencial"))
        if c.etapa.nome == "Documentação":
            tipos = db.session.scalars(db.select(TipoDocumento).order_by(TipoDocumento.id)).all()
            for t, s in zip(tipos, ("aprovado", "aprovado", "em_analise", "recebido")):
                db.session.add(Documento(candidatura_id=c.id, tipo_id=t.id, situacao=s, atualizado_por=rh.id if rh else None))


def criar():
    if db.session.scalar(db.select(Vaga.id).limit(1)):
        return False
    rh = db.session.scalar(db.select(Usuario).filter_by(perfil="rh", ativo=True).limit(1))
    if not rh:
        return False
    unidades = {}
    for nome in {v[2] for v in VAGAS}:
        unidades[nome] = db.session.scalar(db.select(Unidade).filter_by(nome=nome)) or Unidade(nome=nome)
        db.session.add(unidades[nome])
    db.session.flush()
    etapas, momento, numero = Etapa.todas(), agora(), 0

    def vaga(cargo, setor, unidade, aberta, posicoes, fechada=None):
        u = unidades[unidade]
        sup = next((x for x in u.usuarios if x.perfil == "supervisor" and x.ativo), None)
        v = Vaga(cargo=cargo, setor=setor, unidade_id=u.id, quantidade=posicoes, responsavel_rh_id=rh.id,
                 supervisor_id=sup.id if sup else None, aberta_em=hoje() - timedelta(days=aberta), prazo_dias=30,
                 minimo_candidatos=2, situacao="aberta" if fechada is None else "preenchida",
                 encerrada_em=None if fechada is None else hoje() - timedelta(days=fechada))
        db.session.add(v)
        db.session.flush()
        return v

    def candidato(v, origem, dias, desfecho=None, fim=None):
        nonlocal numero
        numero += 1
        p = Candidato(nome=f"Candidato Fictício {numero:02}", email=f"candidato{numero:02}@exemplo.test",
                      descartar_em=hoje() + timedelta(days=180))
        db.session.add(p)
        db.session.flush()
        quando = [momento - timedelta(days=d) for d in dias]
        c = Candidatura(candidato_id=p.id, vaga_id=v.id, origem=origem, responsavel_id=rh.id,
                        etapa_id=etapas[len(dias) - 1].id, etapa_desde=quando[-1], inscrito_em=quando[0],
                        situacao=desfecho or "em_processo", motivo="Motivo fictício" if desfecho in ("reprovado", "desistiu") else None,
                        encerrado_em=momento - timedelta(days=fim) if desfecho else None)
        db.session.add(c)
        db.session.flush()
        for etapa, q in zip(etapas, quando):
            db.session.add(Movimentacao(candidatura_id=c.id, etapa_id=etapa.id, usuario_id=rh.id, entrou_em=q))
        if desfecho:
            db.session.add(Movimentacao(candidatura_id=c.id, etapa_id=c.etapa_id, usuario_id=rh.id,
                                        entrou_em=c.encerrado_em, evento=desfecho, observacao=c.motivo))

    vagas = [vaga(*v) for v in VAGAS]
    for i, origem, dias, *fim in CANDIDATOS:
        candidato(vagas[i], origem, dias, *fim)
    for i, (abertura, fim, origem) in enumerate(HISTORICO):
        cargo, setor, unidade, *_ = VAGAS[i % len(VAGAS)]
        g = abertura - fim
        candidato(vaga(cargo, setor, unidade, abertura, 1, fim), origem,
                  [fim + round(g * p) for p in (.8, .72, .6, .45, .32, .25, .2, .05)], "contratado", fim)
    return True
