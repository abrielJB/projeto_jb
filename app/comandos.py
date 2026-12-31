import secrets
from datetime import timedelta
from pathlib import Path

import click
from flask import current_app

from . import demonstracao
from .extensoes import db
from .modelos import Unidade, Usuario
from .servicos import descarte, exportar, relatorios
from .servicos.auditoria import registrar
from .servicos.cache import marcar_mudanca
from .servicos.autenticacao import TAMANHO_MINIMO, definir_senha, gerar_hash
from .servicos.tempo import hoje


def registrar_comandos(app):
    @app.cli.command("criar-admin")
    @click.option("--nome", prompt=True)
    @click.option("--email", prompt="E-mail")
    @click.password_option("--senha", prompt="Senha", confirmation_prompt="Repita a senha")
    def criar_admin(nome, email, senha):
        """Cria o primeiro administrador."""
        if len(senha) < TAMANHO_MINIMO:
            raise click.ClickException(f"A senha precisa ter pelo menos {TAMANHO_MINIMO} caracteres.")
        email = email.strip().lower()
        if db.session.scalar(db.select(Usuario).filter_by(email=email)):
            raise click.ClickException("Já existe um usuário com esse e-mail.")
        u = Usuario(nome=nome.strip(), email=email, perfil="admin", senha_hash=gerar_hash(senha), trocar_senha=False)
        db.session.add(u)
        db.session.flush()
        registrar("usuario_criado", "usuario", u.id, perfil="admin", via="terminal")
        db.session.commit()
        click.echo("Administrador criado.")

    @app.cli.command("dados-demo")
    @click.option("--refazer", is_flag=True, help="Apaga vagas e candidatos locais e cria de novo, com datas de hoje.")
    def dados_demo(refazer):
        """Dados FICTÍCIOS para teste local. Mantém os usuários já existentes."""
        if current_app.config["PRODUCAO"]:
            raise click.ClickException("Dados de demonstração não podem ser criados em produção.")
        if not db.session.scalar(db.select(Usuario).limit(1)):
            _usuarios_demo()
        if refazer:
            demonstracao.limpar()
        if demonstracao.criar():
            click.echo("Vagas e candidatos fictícios criados.")
        demonstracao.complementar()
        marcar_mudanca()
        db.session.commit()

    @app.cli.command("descartar-dados")
    @click.option("--confirmar", is_flag=True, help="Sem isto, só mostra quantos seriam apagados.")
    def descartar_dados(confirmar):
        """Remove a identificação de candidatos com prazo de guarda vencido. Não tem volta."""
        if confirmar:
            click.echo(f"Candidatos com dados removidos: {descarte.descartar()}")
        else:
            click.echo(f"Candidatos com prazo vencido: {len(descarte.vencidos())}. Nada foi apagado.")

    @app.cli.command("relatorio-semanal")
    def relatorio_semanal():
        """Grava o relatório consolidado dos últimos 7 dias, sem nomes, em Excel e PDF."""
        direcao = Usuario(perfil="direcao")
        r = relatorios.gerar(direcao, hoje() - timedelta(days=7), hoje())
        aviso = None if current_app.config["PRODUCAO"] else "DADOS FICTÍCIOS: ambiente de teste"
        pasta = Path(current_app.instance_path) / "relatorios"
        pasta.mkdir(parents=True, exist_ok=True)
        for extensao, montar in (("xlsx", exportar.excel), ("pdf", exportar.pdf)):
            (pasta / f"semanal-{hoje()}.{extensao}").write_bytes(montar(r, aviso))
        click.echo(f"Relatórios gravados em: {pasta}")

    @app.cli.command("senhas-demo")
    def senhas_demo():
        """Troca a senha dos usuários FICTÍCIOS por 8 números."""
        if current_app.config["PRODUCAO"]:
            raise click.ClickException("Comando só para teste local.")
        _senhas_demo()
        db.session.commit()


def _usuarios_demo():
    un = {n: Unidade(nome=n) for n in ("Arapiraca", "Maceió", "Aracaju")}
    db.session.add_all(un.values())
    for nome, login, perfil, unidades in [
        ("Admin (fictício)", "admin", "admin", []), ("RH (fictício)", "rh", "rh", []),
        ("Direção (fictício)", "direcao", "direcao", []),
        ("Supervisor Arapiraca (fictício)", "sup.arapiraca", "supervisor", ["Arapiraca"]),
        ("Supervisor Maceió (fictício)", "sup.maceio", "supervisor", ["Maceió"]),
        ("Supervisor Aracaju (fictício)", "sup.aracaju", "supervisor", ["Aracaju"]),
    ]:
        db.session.add(Usuario(nome=nome, email=f"{login}@exemplo.test", perfil=perfil, trocar_senha=False,
                               senha_hash="definida abaixo", unidades=[un[x] for x in unidades]))
    db.session.flush()
    _senhas_demo()


def _senhas_demo():
    """Sorteia 8 números para cada usuário fictício e grava o arquivo de acessos."""
    linhas = ["ACESSOS DE DEMONSTRACAO (usuarios ficticios, so neste computador)", ""]
    for u in db.session.scalars(db.select(Usuario).where(Usuario.email.endswith("@exemplo.test")).order_by(Usuario.id)):
        senha = f"{secrets.randbelow(9 * 10**7) + 10**7}"
        definir_senha(u, senha, temporaria=False)
        linhas.append(f"{u.perfil:<12}{u.email:<34}{senha}")
    arquivo = Path(current_app.instance_path) / "acessos-demo.txt"
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    arquivo.write_text("\n".join(linhas) + "\n", encoding="utf-8")
    db.session.flush()
    click.echo(f"Acessos de teste gravados em: {arquivo}")
