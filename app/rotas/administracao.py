import re

from flask import Blueprint, abort, current_app, flash, g, redirect, render_template, request, url_for
from sqlalchemy.exc import IntegrityError

from .. import demonstracao
from ..extensoes import db
from ..modelos import PERFIS, Auditoria, Configuracao, Etapa, Motivo, TipoDocumento, Unidade, Usuario
from ..servicos import autenticacao as aut
from ..servicos.auditoria import registrar
from ..servicos.permissoes import exige

bp = Blueprint("admin", __name__, url_prefix="/admin")
EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


def _buscar(modelo, id_):
    return db.session.get(modelo, id_) or abort(404)


def _preencher_usuario(u):
    """Copia o formulário para o usuário e devolve o primeiro erro, se houver."""
    f = request.form
    ids = [int(x) for x in f.getlist("unidades") if x.isdigit()]
    unidades = db.session.scalars(db.select(Unidade).where(Unidade.id.in_(ids))).all()
    u.nome, u.email = f.get("nome", "").strip(), f.get("email", "").strip().lower()
    u.perfil, u.ativo = f.get("perfil", ""), "ativo" in f
    u.unidades = list(unidades) if u.perfil == "supervisor" else []
    if not u.nome or len(u.nome) > 120:
        return "Informe o nome, com até 120 letras."
    if not EMAIL.fullmatch(u.email) or len(u.email) > 160:
        return "Informe um e-mail válido."
    if u.perfil not in PERFIS:
        return "Escolha um perfil."
    if u.perfil == "supervisor" and not u.unidades:
        return "Escolha pelo menos uma unidade para o supervisor."
    if u.perfil == "admin" and u.id != g.usuario.id:
        return "O sistema tem um administrador só."
    if u.id == g.usuario.id and (u.perfil != "admin" or not u.ativo):
        return "Você não pode desativar nem mudar o perfil da sua própria conta."
    return None


def _form_usuario(u, status=200):
    todas = db.session.scalars(db.select(Unidade).order_by(Unidade.nome)).all()
    return render_template("acesso/usuario.html", u=u, unidades=todas,
                           perfis={k: n for k, n in PERFIS.items() if (k == "admin") == (u.id == g.usuario.id)},
                           marcadas={x.id for x in u.unidades}), status


@bp.get("/usuarios")
@exige("admin")
def usuarios():
    busca = request.args.get("q", "").strip()
    consulta = db.select(Usuario).order_by(Usuario.nome)
    if busca:
        consulta = consulta.where(Usuario.nome.icontains(busca, autoescape=True)
                                  | Usuario.email.icontains(busca, autoescape=True))
    return render_template("acesso/usuarios.html", lista=db.session.scalars(consulta).all(), busca=busca)


@bp.route("/usuarios/novo", methods=["GET", "POST"])
@exige("admin")
def novo_usuario():
    u = Usuario(nome="", email="", perfil="", ativo=True)
    if request.method == "GET":
        return _form_usuario(u)
    with db.session.no_autoflush:
        erro = _preencher_usuario(u)
    if erro:
        flash(erro, "erro")
        return _form_usuario(u, 400)
    senha = aut.senha_temporaria()
    u.senha_hash = aut.gerar_hash(senha)
    db.session.add(u)
    return _gravar(u, "usuario_criado") or render_template("acesso/senha_gerada.html", u=u, senha=senha)


@bp.route("/usuarios/<int:id_>", methods=["GET", "POST"])
@exige("admin")
def editar_usuario(id_):
    u = _buscar(Usuario, id_)
    if request.method == "GET":
        return _form_usuario(u)
    with db.session.no_autoflush:
        antes = (u.perfil, u.ativo)
        erro = _preencher_usuario(u)
        if erro:
            flash(erro, "erro")
            resposta = _form_usuario(u, 400)
            db.session.rollback()
            return resposta
        if (u.perfil, u.ativo) != antes:
            aut.encerrar_todas(u) if u.id != g.usuario.id else None
    falha = _gravar(u, "usuario_editado")
    if falha:
        return falha
    flash("Usuário salvo.")
    return redirect(url_for("admin.usuarios"))


def _gravar(u, acao):
    try:
        db.session.flush()
        registrar(acao, "usuario", u.id, perfil=u.perfil, ativo=u.ativo, unidades=[x.id for x in u.unidades])
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        flash("Já existe um usuário com esse e-mail.", "erro")
        return redirect(request.url)
    return None


@bp.post("/usuarios/<int:id_>/senha")
@exige("admin")
def nova_senha(id_):
    u = _buscar(Usuario, id_)
    if u.id == g.usuario.id:
        abort(400)
    senha = aut.senha_temporaria()
    aut.definir_senha(u, senha, temporaria=True)
    registrar("senha_redefinida", "usuario", u.id)
    db.session.commit()
    return render_template("acesso/senha_gerada.html", u=u, senha=senha)


@bp.route("/unidades", methods=["GET", "POST"])
@exige("admin")
def unidades():
    if request.method == "POST":
        id_ = request.form.get("id", type=int)
        u = _buscar(Unidade, id_) if id_ else Unidade()
        nome = request.form.get("nome", "").strip()
        if not nome or len(nome) > 80:
            flash("Informe o nome da unidade, com até 80 letras.", "erro")
            return redirect(url_for("admin.unidades"))
        u.nome, u.ativa = nome, (not id_ or "ativa" in request.form)
        db.session.add(u)
        try:
            db.session.flush()
            registrar("unidade_editada" if id_ else "unidade_criada", "unidade", u.id, nome=u.nome, ativa=u.ativa)
            db.session.commit()
            flash("Unidade salva.")
        except IntegrityError:
            db.session.rollback()
            flash("Já existe uma unidade com esse nome.", "erro")
        return redirect(url_for("admin.unidades"))
    lista = db.session.scalars(db.select(Unidade).order_by(Unidade.nome)).all()
    return render_template("acesso/unidades.html", lista=lista)


@bp.route("/prazos", methods=["GET", "POST"])
@exige("admin")
def prazos():
    etapas, atuais = Etapa.todas(), {k: Configuracao.ler(k) for k in Configuracao.PADRAO}
    if request.method == "POST":
        novos = {k: request.form.get(k, type=int) for k in [*atuais, *(f"etapa_{e.id}" for e in etapas)]}
        if any(n is None or not 1 <= n <= 3650 for n in novos.values()):
            flash("Todos os campos precisam ser números inteiros, de 1 em diante.", "erro")
            return redirect(url_for("admin.prazos"))
        for k in atuais:
            db.session.merge(Configuracao(chave=k, valor=novos[k]))
        for e in etapas:
            e.limite_dias = novos[f"etapa_{e.id}"]
        registrar("prazos_alterados", "configuracao", **novos)
        db.session.commit()
        flash("Prazos salvos. O painel já usa os novos valores.")
        return redirect(url_for("admin.prazos"))
    return render_template("acesso/prazos.html", etapas=etapas, atuais=atuais)


@bp.post("/refazer-exemplo")
@exige("admin")
def refazer_exemplo():
    """Só existe no teste local: apaga vagas e candidatos."""
    if current_app.config["PRODUCAO"]:
        abort(404)
    demonstracao.limpar()
    if not demonstracao.criar():
        db.session.rollback()
        flash("Cadastre um usuário ativo do RH antes de refazer o exemplo.", "erro")
        return redirect(url_for("admin.prazos"))
    demonstracao.complementar()
    registrar("exemplo_refeito", "demonstracao")
    db.session.commit()
    flash("Exemplo refeito com datas de hoje.")
    return redirect(url_for("admin.prazos"))


@bp.route("/documentos", methods=["GET", "POST"])
@exige("admin")
def documentos():
    if request.method == "POST":
        f, id_ = request.form, request.form.get("id", type=int)
        t = _buscar(TipoDocumento, id_) if id_ else TipoDocumento(ativo=True)
        nome = f.get("nome", "").strip()
        if not nome or len(nome) > 80:
            flash("Informe o nome do documento, com até 80 letras.", "erro")
            return redirect(url_for("admin.documentos"))
        t.nome, t.obrigatorio, t.aceita_arquivo = nome, "obrigatorio" in f, "aceita_arquivo" in f
        t.ativo = not id_ or "ativo" in f
        db.session.add(t)
        try:
            db.session.flush()
            registrar("tipo_documento_salvo", "tipo_documento", t.id, obrigatorio=t.obrigatorio, ativo=t.ativo)
            db.session.commit()
            flash("Documento salvo.")
        except IntegrityError:
            db.session.rollback()
            flash("Já existe um documento com esse nome.", "erro")
        return redirect(url_for("admin.documentos"))
    return render_template("acesso/documentos.html",
                           lista=db.session.scalars(db.select(TipoDocumento).order_by(TipoDocumento.id)).all())


@bp.route("/motivos", methods=["GET", "POST"])
@exige("admin")
def motivos():
    if request.method == "POST":
        f, id_ = request.form, request.form.get("id", type=int)
        m = _buscar(Motivo, id_) if id_ else Motivo(situacao=f.get("situacao"), ativo=True)
        nome = f.get("nome", "").strip()
        if not nome or len(nome) > 80 or m.situacao not in ("reprovado", "desistiu"):
            flash("Informe o motivo, com até 80 letras.", "erro")
            return redirect(url_for("admin.motivos"))
        m.nome, m.ativo = nome, not id_ or "ativo" in f
        db.session.add(m)
        try:
            db.session.flush()
            registrar("motivo_salvo", "motivo", m.id, ativo=m.ativo)
            db.session.commit()
            flash("Motivo salvo.")
        except IntegrityError:
            db.session.rollback()
            flash("Já existe um motivo com esse nome.", "erro")
        return redirect(url_for("admin.motivos"))
    lista = db.session.scalars(db.select(Motivo).order_by(Motivo.id)).all()
    return render_template("acesso/motivos.html", grupos=[(k, n, [m for m in lista if m.situacao == k])
                                                         for k, n in (("reprovado", "Reprovação"), ("desistiu", "Desistência"))])


@bp.get("/auditoria")
@exige("admin")
def auditoria():
    pagina = db.paginate(db.select(Auditoria).order_by(Auditoria.id.desc()), per_page=30, max_per_page=30)
    return render_template("acesso/auditoria.html", pagina=pagina)
