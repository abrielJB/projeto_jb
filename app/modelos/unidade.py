from ..extensoes import db


class Unidade(db.Model):
    __tablename__ = "unidades"
    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(80), nullable=False, unique=True)
    ativa = db.Column(db.Boolean, nullable=False, default=True)
