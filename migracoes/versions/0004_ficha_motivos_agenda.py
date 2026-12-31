"""ficha do candidato, motivos de encerramento e formato da entrevista

Revision ID: 0004
Revises: 0003
"""
from alembic import op
import sqlalchemy as sa

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

# Lista provisória, editável em Administração > Motivos
MOTIVOS = [("reprovado", "Perfil diferente do que a vaga pede"), ("reprovado", "Resultado da entrevista"),
           ("reprovado", "Faltou à entrevista"), ("reprovado", "Pendência na documentação"), ("reprovado", "Outro"),
           ("desistiu", "Salário ou benefícios"), ("desistiu", "Aceitou outra proposta"),
           ("desistiu", "Distância ou horário"), ("desistiu", "Parou de responder"), ("desistiu", "Outro")]


def upgrade():
    op.create_table(
        "motivos",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("situacao", sa.String(20), nullable=False),
        sa.Column("nome", sa.String(80), nullable=False),
        sa.Column("ativo", sa.Boolean(), nullable=False),
        sa.CheckConstraint("situacao IN ('reprovado','desistiu')", name=op.f("ck_motivos_situacao")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_motivos")),
        sa.UniqueConstraint("situacao", "nome", name=op.f("uq_motivos_situacao")),
    )
    op.bulk_insert(sa.table("motivos", sa.column("situacao", sa.String), sa.column("nome", sa.String), sa.column("ativo", sa.Boolean)),
                   [{"situacao": s, "nome": n, "ativo": True} for s, n in MOTIVOS])
    op.add_column("candidatos", sa.Column("formacao", sa.Text()))
    op.add_column("candidatos", sa.Column("experiencia", sa.Text()))
    op.add_column("candidatos", sa.Column("curriculo", sa.String(80)))
    # SQL direto: o mesmo comando vale no SQLite e no PostgreSQL, sem recriar a tabela.
    op.execute("ALTER TABLE candidaturas ADD COLUMN motivo_id INTEGER CONSTRAINT fk_candidaturas_motivo_id REFERENCES motivos (id)")
    op.execute("ALTER TABLE entrevistas ADD COLUMN formato VARCHAR(20) DEFAULT 'presencial' NOT NULL "
               "CONSTRAINT ck_entrevistas_formato CHECK (formato IN ('presencial','online','telefone'))")
    op.add_column("entrevistas", sa.Column("local", sa.String(200)))


def downgrade():
    for tabela, coluna in (("entrevistas", "local"), ("entrevistas", "formato"), ("candidaturas", "motivo_id"),
                           ("candidatos", "curriculo"), ("candidatos", "experiencia"), ("candidatos", "formacao")):
        op.drop_column(tabela, coluna)
    op.drop_table("motivos")
