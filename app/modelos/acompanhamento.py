from ..extensoes import DataHora, agora, db
from .recrutamento import _lista

SITUACOES_ENTREVISTA = {"marcada": "Marcada", "realizada": "Realizada", "faltou": "Faltou", "cancelada": "Cancelada"}
TIPOS_ENTREVISTA = {"inicial": "Entrevista inicial", "supervisor": "Entrevista com supervisor"}
FORMATOS_ENTREVISTA = {"presencial": "Presencial", "online": "On-line", "telefone": "Telefone"}
SITUACOES_DOCUMENTO = {"pendente": "Pendente", "recebido": "Recebido", "em_analise": "Em análise",
                       "aprovado": "Aprovado", "recusado": "Recusado"}


class Entrevista(db.Model):
    __tablename__ = "entrevistas"
    __table_args__ = (db.CheckConstraint(f"tipo IN {_lista(TIPOS_ENTREVISTA)}", name="tipo"),
                      db.CheckConstraint(f"situacao IN {_lista(SITUACOES_ENTREVISTA)}", name="situacao"),
                      db.CheckConstraint(f"formato IN {_lista(FORMATOS_ENTREVISTA)}", name="formato"),
                      db.CheckConstraint("nota BETWEEN 1 AND 5", name="nota"),
                      db.Index("ix_entrevistas_situacao_data", "situacao", "marcada_para"))
    id = db.Column(db.Integer, primary_key=True)
    candidatura_id = db.Column(db.ForeignKey("candidaturas.id"), nullable=False, index=True)
    tipo = db.Column(db.String(20), nullable=False)
    entrevistador_id = db.Column(db.ForeignKey("usuarios.id"), nullable=False)
    marcada_para = db.Column(DataHora, nullable=False)
    formato = db.Column(db.String(20), nullable=False, default="presencial", server_default="presencial")
    local = db.Column(db.String(200))  # endereço, sala ou link
    situacao = db.Column(db.String(20), nullable=False, default="marcada")
    nota = db.Column(db.Integer)
    parecer = db.Column(db.Text)
    candidatura = db.relationship("Candidatura", backref=db.backref("entrevistas", order_by="Entrevista.marcada_para.desc()"))
    entrevistador = db.relationship("Usuario")

    @property
    def formato_nome(self):
        return FORMATOS_ENTREVISTA[self.formato]

    @property
    def tipo_nome(self):
        return TIPOS_ENTREVISTA[self.tipo]

    @property
    def situacao_nome(self):
        return SITUACOES_ENTREVISTA[self.situacao]


class TipoDocumento(db.Model):
    __tablename__ = "tipos_documento"
    # Lista PROVISÓRIA. Exame é dado de saúde: guarda-se só a situação, nunca o arquivo.
    PADRAO = [("RG", True), ("CPF", True), ("Comprovante de residência", True), ("Carteira de trabalho", True),
              ("Exame admissional (só apto ou inapto)", False)]
    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(80), nullable=False, unique=True)
    obrigatorio = db.Column(db.Boolean, nullable=False, default=True)
    aceita_arquivo = db.Column(db.Boolean, nullable=False, default=True)
    ativo = db.Column(db.Boolean, nullable=False, default=True)


class Documento(db.Model):
    __tablename__ = "documentos"
    __table_args__ = (db.UniqueConstraint("candidatura_id", "tipo_id"),
                      db.CheckConstraint(f"situacao IN {_lista(SITUACOES_DOCUMENTO)}", name="situacao"))
    id = db.Column(db.Integer, primary_key=True)
    candidatura_id = db.Column(db.ForeignKey("candidaturas.id"), nullable=False)
    tipo_id = db.Column(db.ForeignKey("tipos_documento.id"), nullable=False)
    situacao = db.Column(db.String(20), nullable=False, default="pendente")
    arquivo = db.Column(db.String(80))
    atualizado_por = db.Column(db.ForeignKey("usuarios.id"))
    atualizado_em = db.Column(DataHora, nullable=False, default=agora, onupdate=agora)
    tipo = db.relationship("TipoDocumento")
    conferente = db.relationship("Usuario")
    candidatura = db.relationship("Candidatura", backref="documentos")
