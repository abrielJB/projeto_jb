from ..extensoes import DataHora, agora, db


class Auditoria(db.Model):
    __tablename__ = "auditoria"
    id = db.Column(db.BigInteger().with_variant(db.Integer, "sqlite"), primary_key=True)
    usuario_id = db.Column(db.ForeignKey("usuarios.id"))
    acao = db.Column(db.String(60), nullable=False)
    entidade = db.Column(db.String(40), nullable=False)
    entidade_id = db.Column(db.BigInteger)
    detalhe = db.Column(db.JSON)
    em = db.Column(DataHora, nullable=False, default=agora, index=True)
    usuario = db.relationship("Usuario")
