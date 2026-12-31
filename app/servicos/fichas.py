"""Dados da pessoa: contato, formação, experiência e currículo."""
import re

from ..extensoes import db
from ..modelos import Candidato
from .auditoria import registrar
from .documentos import guardar
from .erros import RegraErro


def validar_contato(nome, telefone, email):
    telefone, email = re.sub(r"\D", "", telefone or "") or None, (email or "").strip().lower() or None
    nome = (nome or "").strip()
    if not nome or len(nome) > 120:
        raise RegraErro("Informe o nome, com até 120 letras.")
    if not telefone and not email:
        raise RegraErro("Informe telefone ou e-mail.")
    if telefone and not 10 <= len(telefone) <= 13:
        raise RegraErro("Informe o telefone com DDD.")
    if email and (len(email) > 160 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email)):
        raise RegraErro("Informe um e-mail válido.")
    return nome, telefone, email


def mesmo_contato(telefone, email, exceto=None):
    contatos = [x for x in (telefone and Candidato.telefone == telefone, email and Candidato.email == email) if x is not None]
    consulta = db.select(Candidato).where(db.or_(*contatos), Candidato.anonimizado_em.is_(None))
    if exceto:
        consulta = consulta.where(Candidato.id != exceto)
    return db.session.scalar(consulta.limit(1))


def trocar_curriculo(pessoa, envio):
    """Devolve o arquivo antigo, para apagar depois de confirmar a gravação."""
    if not envio or not envio.filename:
        return None
    antigo, pessoa.curriculo = pessoa.curriculo, guardar(envio)
    return antigo


def editar(pessoa, f, envio):
    if pessoa.anonimizado_em:
        raise RegraErro("Os dados desta pessoa já foram descartados.")
    nome, telefone, email = validar_contato(f.get("nome"), f.get("telefone"), f.get("email"))
    outro = mesmo_contato(telefone, email, exceto=pessoa.id)
    if outro:
        raise RegraErro(f"Esse contato já está no cadastro de {outro.nome}.")
    antigo = trocar_curriculo(pessoa, envio)
    pessoa.nome, pessoa.telefone, pessoa.email = nome, telefone, email
    pessoa.formacao = f.get("formacao", "").strip()[:4000] or None
    pessoa.experiencia = f.get("experiencia", "").strip()[:4000] or None
    registrar("ficha_editada", "candidato", pessoa.id, curriculo=bool(envio and envio.filename))
    return antigo
