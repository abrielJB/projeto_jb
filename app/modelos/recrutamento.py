from datetime import date

from ..extensoes import DataHora, agora, db

SITUACOES_VAGA = {"aberta": "Aberta", "suspensa": "Suspensa", "preenchida": "Preenchida", "cancelada": "Cancelada"}
SITUACOES = {"em_processo": "Em processo", "contratado": "Contratado", "reprovado": "Reprovado", "desistiu": "Desistiu"}
ORIGENS = ["Sólides", "Tráfego Pago", "Indicação Interna", "LinkedIn/Gupy", "Instagram Orgânico", "Outra"]
SETORES = ["Comercial", "Operações", "Financeiro", "TI", "Administrativo", "Outro"]


def _lista(valores):
    return "(" + ",".join(f"'{v}'" for v in valores) + ")"


class Configuracao(db.Model):
    __tablename__ = "configuracoes"
    PADRAO = {"meta_mes": 3, "prazo_vaga": 30, "retencao_dias": 180}
    chave = db.Column(db.String(40), primary_key=True)
    valor = db.Column(db.Integer, nullable=False)

    @classmethod
    def ler(cls, chave):
        linha = db.session.get(cls, chave)
        return linha.valor if linha else cls.PADRAO[chave]


class Etapa(db.Model):
    __tablename__ = "etapas"
    __table_args__ = (db.CheckConstraint("limite_dias > 0", name="limite"),
                      db.CheckConstraint("dono IN ('rh','supervisor')", name="dono"))
    # Limites PROVISÓRIOS até a JB definir os oficiais.
    PADRAO = [("Inscrição", 2, "rh"), ("Triagem", 3, "rh"), ("Entrevista inicial", 4, "rh"),
              ("Entrevista com supervisor", 5, "supervisor"), ("Avaliação", 3, "supervisor"),
              ("Aprovação", 2, "rh"), ("Documentação", 7, "rh"), ("Admissão", 3, "rh")]
    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(60), nullable=False, unique=True)
    ordem = db.Column(db.Integer, nullable=False, unique=True)
    limite_dias = db.Column(db.Integer, nullable=False)
    dono = db.Column(db.String(20), nullable=False)

    @classmethod
    def todas(cls):
        return db.session.scalars(db.select(cls).order_by(cls.ordem)).all()


class Vaga(db.Model):
    __tablename__ = "vagas"
    __table_args__ = (
        db.CheckConstraint(f"situacao IN {_lista(SITUACOES_VAGA)}", name="situacao"),
        db.CheckConstraint("quantidade > 0 AND prazo_dias > 0 AND minimo_candidatos > 0", name="positivos"),
        db.CheckConstraint("(situacao IN ('preenchida','cancelada')) = (encerrada_em IS NOT NULL)", name="encerramento"),
        db.CheckConstraint("encerrada_em >= aberta_em", name="datas"),
        db.Index("ix_vagas_unidade_situacao", "unidade_id", "situacao"),
    )
    id = db.Column(db.Integer, primary_key=True)
    cargo = db.Column(db.String(120), nullable=False)
    setor = db.Column(db.String(80), nullable=False)
    unidade_id = db.Column(db.ForeignKey("unidades.id"), nullable=False)
    quantidade = db.Column(db.Integer, nullable=False, default=1)
    requisitos = db.Column(db.Text)
    responsavel_rh_id = db.Column(db.ForeignKey("usuarios.id"), nullable=False)
    supervisor_id = db.Column(db.ForeignKey("usuarios.id"))
    aberta_em = db.Column(db.Date, nullable=False, default=date.today)
    prazo_dias = db.Column(db.Integer, nullable=False)
    minimo_candidatos = db.Column(db.Integer, nullable=False, default=1)
    situacao = db.Column(db.String(20), nullable=False, default="aberta")
    encerrada_em = db.Column(db.Date)
    unidade = db.relationship("Unidade")
    responsavel_rh = db.relationship("Usuario", foreign_keys=responsavel_rh_id)
    supervisor = db.relationship("Usuario", foreign_keys=supervisor_id)
    candidaturas = db.relationship("Candidatura", back_populates="vaga")

    @property
    def situacao_nome(self):
        return SITUACOES_VAGA[self.situacao]


class Motivo(db.Model):
    """Por que um processo terminou. Lista fechada, para dar para contar."""
    __tablename__ = "motivos"
    __table_args__ = (db.UniqueConstraint("situacao", "nome"),
                      db.CheckConstraint("situacao IN ('reprovado','desistiu')", name="situacao"))
    id = db.Column(db.Integer, primary_key=True)
    situacao = db.Column(db.String(20), nullable=False)
    nome = db.Column(db.String(80), nullable=False)
    ativo = db.Column(db.Boolean, nullable=False, default=True)


class Candidato(db.Model):
    __tablename__ = "candidatos"
    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(120), nullable=False)
    telefone = db.Column(db.String(20), index=True)
    email = db.Column(db.String(160), index=True)
    formacao = db.Column(db.Text)
    experiencia = db.Column(db.Text)
    curriculo = db.Column(db.String(80))  # nome do arquivo na pasta privada
    criado_em = db.Column(DataHora, nullable=False, default=agora)
    descartar_em = db.Column(db.Date, nullable=False)
    anonimizado_em = db.Column(DataHora)


class Candidatura(db.Model):
    """Participação de uma pessoa em uma vaga."""
    __tablename__ = "candidaturas"
    __table_args__ = (
        db.UniqueConstraint("candidato_id", "vaga_id"),
        db.CheckConstraint(f"situacao IN {_lista(SITUACOES)}", name="situacao"),
        db.CheckConstraint("(situacao = 'em_processo') = (encerrado_em IS NULL)", name="encerramento"),
        db.Index("ix_candidaturas_vaga_situacao", "vaga_id", "situacao"),
    )
    id = db.Column(db.Integer, primary_key=True)
    candidato_id = db.Column(db.ForeignKey("candidatos.id"), nullable=False)
    vaga_id = db.Column(db.ForeignKey("vagas.id"), nullable=False)
    origem = db.Column(db.String(60), nullable=False)
    responsavel_id = db.Column(db.ForeignKey("usuarios.id"), nullable=False)
    etapa_id = db.Column(db.ForeignKey("etapas.id"), nullable=False)
    etapa_desde = db.Column(DataHora, nullable=False, default=agora)
    situacao = db.Column(db.String(20), nullable=False, default="em_processo")
    inscrito_em = db.Column(DataHora, nullable=False, default=agora)
    encerrado_em = db.Column(DataHora)
    motivo_id = db.Column(db.ForeignKey("motivos.id"))
    motivo = db.Column(db.Text)  # detalhe opcional
    candidato = db.relationship("Candidato")
    vaga = db.relationship("Vaga", back_populates="candidaturas")
    etapa = db.relationship("Etapa")
    motivo_padrao = db.relationship("Motivo")
    responsavel = db.relationship("Usuario")
    movimentacoes = db.relationship("Movimentacao", order_by="Movimentacao.entrou_em, Movimentacao.id")

    @property
    def situacao_nome(self):
        return SITUACOES[self.situacao]


class Movimentacao(db.Model):
    """Uma linha por acontecimento no processo. Nunca é editada."""
    __tablename__ = "movimentacoes"
    id = db.Column(db.Integer, primary_key=True)
    candidatura_id = db.Column(db.ForeignKey("candidaturas.id"), nullable=False, index=True)
    etapa_id = db.Column(db.ForeignKey("etapas.id"), nullable=False)
    usuario_id = db.Column(db.ForeignKey("usuarios.id"), nullable=False)
    entrou_em = db.Column(DataHora, nullable=False, default=agora)
    evento = db.Column(db.String(20), nullable=False, default="etapa")  # etapa, reaberto ou a situação final
    observacao = db.Column(db.Text)
    etapa = db.relationship("Etapa")
    usuario = db.relationship("Usuario")
