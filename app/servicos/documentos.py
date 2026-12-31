"""Arquivos ficam em pasta privada, fora da área pública, com nome sorteado."""
import secrets
from pathlib import Path

from flask import current_app

from ..extensoes import db
from ..modelos import SITUACOES_DOCUMENTO, Documento, Etapa, TipoDocumento
from .auditoria import registrar
from .erros import RegraErro

ASSINATURAS = {b"%PDF-": ("pdf", "application/pdf"), b"\xff\xd8\xff": ("jpg", "image/jpeg"),
               b"\x89PNG\r\n\x1a\n": ("png", "image/png")}
TIPOS_MIME = dict(ASSINATURAS.values())
LIMITE = 5 * 1024 * 1024


def pasta():
    p = Path(current_app.config["PASTA_DOCUMENTOS"])
    p.mkdir(parents=True, exist_ok=True)
    return p


def liberado(c):
    """Documento pessoal só é pedido depois da aprovação."""
    etapa = db.session.scalar(db.select(Etapa).filter_by(nome="Documentação"))
    return c.situacao == "contratado" or bool(etapa and c.situacao == "em_processo" and c.etapa.ordem >= etapa.ordem)


def situacao_por_tipo(c):
    """[(tipo, documento ou None)], incluindo tipos desativados que já têm registro."""
    feitos = {d.tipo_id: d for d in c.documentos}
    tipos = db.session.scalars(db.select(TipoDocumento).order_by(TipoDocumento.id)).all()
    return [(t, feitos.get(t.id)) for t in tipos if t.ativo or t.id in feitos]


def faltando(c):
    return [t.nome for t, d in situacao_por_tipo(c) if t.ativo and t.obrigatorio and (not d or d.situacao != "aprovado")]


def guardar(envio):
    """Confere tamanho e tipo real do arquivo e devolve o nome sorteado."""
    dados = envio.read(LIMITE + 1)
    if len(dados) > LIMITE:
        raise RegraErro("O arquivo passa de 5 MB.")
    extensao = next((ext for inicio, (ext, _) in ASSINATURAS.items() if dados.startswith(inicio)), None)
    if not extensao:
        raise RegraErro("Envie um arquivo PDF, JPG ou PNG.")
    nome = f"{secrets.token_hex(16)}.{extensao}"
    (pasta() / nome).write_bytes(dados)
    return nome


def atualizar(c, tipo, situacao, envio, usuario):
    """Devolve o nome do arquivo antigo, para apagar depois de confirmar a gravação."""
    if not liberado(c):
        raise RegraErro("Documentos só podem ser registrados a partir da etapa Documentação.")
    if situacao not in SITUACOES_DOCUMENTO:
        raise RegraErro("Situação inválida.")
    d = db.session.scalar(db.select(Documento).filter_by(candidatura_id=c.id, tipo_id=tipo.id).with_for_update())
    if not d:
        d = Documento(candidatura_id=c.id, tipo_id=tipo.id)
        db.session.add(d)
    antigo = None
    if envio and envio.filename:
        if not tipo.aceita_arquivo:
            raise RegraErro("Este item não aceita arquivo: registre só a situação.")
        antigo, d.arquivo = d.arquivo, guardar(envio)
        if situacao == "pendente":
            situacao = "recebido"
    d.situacao, d.atualizado_por = situacao, usuario.id
    db.session.flush()
    registrar("documento_atualizado", "documento", d.id, candidatura=c.id, tipo=tipo.id, situacao=situacao,
              arquivo=bool(envio and envio.filename))
    return antigo


def apagar_arquivo(nome):
    if nome:
        (pasta() / Path(nome).name).unlink(missing_ok=True)
