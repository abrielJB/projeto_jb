from ..extensoes import DataHora, agora, db

PERFIS = {"admin": "Administrador", "rh": "RH", "supervisor": "Supervisor", "direcao": "Direção"}

usuario_unidades = db.Table(
    "usuario_unidades",
    db.Column("usuario_id", db.ForeignKey("usuarios.id", ondelete="CASCADE"), primary_key=True),
    db.Column("unidade_id", db.ForeignKey("unidades.id"), primary_key=True),
)


class Usuario(db.Model):
    __tablename__ = "usuarios"
    __table_args__ = (
        db.CheckConstraint("perfil IN ('admin','rh','supervisor','direcao')", name="perfil"),
        db.CheckConstraint("email = lower(email)", name="email_minusculo"),
    )
    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(160), nullable=False, unique=True)
    senha_hash = db.Column(db.String(255), nullable=False)
    perfil = db.Column(db.String(20), nullable=False)
    ativo = db.Column(db.Boolean, nullable=False, default=True)
    trocar_senha = db.Column(db.Boolean, nullable=False, default=True)
    tentativas = db.Column(db.Integer, nullable=False, default=0)
    bloqueado_ate = db.Column(DataHora)
    criado_em = db.Column(DataHora, nullable=False, default=agora)
    unidades = db.relationship("Unidade", secondary=usuario_unidades, order_by="Unidade.nome", backref="usuarios")

    @property
    def perfil_nome(self):
        return PERFIS[self.perfil]

    @property
    def eh_rh(self):
        """O administrador vê e faz tudo o que o RH faz."""
        return self.perfil in ("rh", "admin")


class Sessao(db.Model):
    """Sessão guardada no servidor: pode ser encerrada a qualquer momento."""
    __tablename__ = "sessoes"
    id = db.Column(db.Integer, primary_key=True)
    token_hash = db.Column(db.String(64), nullable=False, unique=True)
    usuario_id = db.Column(db.ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, index=True)
    expira_em = db.Column(DataHora, nullable=False)
    usuario = db.relationship("Usuario")
