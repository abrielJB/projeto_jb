from flask import Blueprint, current_app, flash, g, redirect, render_template, request, url_for

from ..extensoes import db
from ..servicos import autenticacao as aut
from ..servicos.auditoria import registrar
from ..servicos.permissoes import publico

bp = Blueprint("acesso", __name__)


@bp.route("/entrar", methods=["GET", "POST"])
@publico
def entrar():
    if g.usuario:
        return redirect(url_for("painel.inicio"))
    if request.method == "POST":
        if aut.entrar(request.form.get("email", ""), request.form.get("senha", "")):
            return redirect(url_for("painel.inicio"))
        flash("E-mail ou senha incorretos, ou conta bloqueada. Após 5 erros, aguarde 15 minutos."
              if current_app.config["BLOQUEAR_LOGIN"] else
              "E-mail ou senha incorretos. Confira os acessos em instance\\acessos-demo.txt.", "erro")
        return render_template("acesso/entrar.html"), 401
    return render_template("acesso/entrar.html")


@bp.post("/sair")
def sair():
    registrar("logout", "usuario", g.usuario.id)
    aut.encerrar_sessao()
    db.session.commit()
    return redirect(url_for("acesso.entrar"))


@bp.route("/minha-senha", methods=["GET", "POST"])
def minha_senha():
    if request.method == "POST":
        nova = request.form.get("nova", "")
        if not aut.senha_confere(g.usuario.senha_hash, request.form.get("atual", "")[:200]):
            erro = "A senha atual está incorreta."
        elif nova != request.form.get("repetir", ""):
            erro = "As duas senhas novas não são iguais."
        else:
            erro = aut.problema_na_senha(nova, g.usuario)
        if erro:
            flash(erro, "erro")
            return render_template("acesso/minha_senha.html"), 400
        aut.definir_senha(g.usuario, nova, temporaria=False)
        aut.abrir_sessao(g.usuario)
        registrar("senha_alterada", "usuario", g.usuario.id)
        db.session.commit()
        flash("Senha alterada. As outras sessões foram encerradas.")
        return redirect(url_for("painel.inicio"))
    return render_template("acesso/minha_senha.html")
