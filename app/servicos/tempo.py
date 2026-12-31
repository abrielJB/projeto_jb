"""Datas no fuso da JB. O banco guarda tudo em UTC."""
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

FUSO = ZoneInfo("America/Maceio")


def hoje() -> date:
    return datetime.now(FUSO).date()


def dia(momento) -> date:
    return momento.astimezone(FUSO).date()


def dias_desde(momento) -> int:
    return (hoje() - dia(momento)).days


def inicio_do_dia(d: date) -> datetime:
    return datetime.combine(d, time(), FUSO)


def corte_parado(limite: int) -> datetime:
    """Quem entrou na etapa antes deste momento está há mais de `limite` dias nela."""
    return inicio_do_dia(hoje() - timedelta(days=limite))


def texto_dias(n) -> str:
    if n is None:
        return "–"
    t = f"{n:.1f}".rstrip("0").rstrip(".").replace(".", ",")
    return f"{t} dia" if n == 1 else f"{t} dias"
