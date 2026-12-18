from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

FUSO_BRASILIA = ZoneInfo("America/Sao_Paulo")
HORA_ABERTURA = 9
HORA_FECHAMENTO = 20
INTERVALO_MINUTOS = 10
MENOR_CODIGO = 100_000
MAIOR_CODIGO = 999_999
LIMITE_ERROS_CANCELAMENTO = 5
TEMPO_BLOQUEIO_CANCELAMENTO = timedelta(hours=1)


def padronizar_horario(horario: datetime) -> datetime:
    horario_veio_sem_fuso = horario.tzinfo is None
    if horario_veio_sem_fuso:
        horario = horario.replace(tzinfo=FUSO_BRASILIA)

    return horario.astimezone(FUSO_BRASILIA).replace(second=0, microsecond=0)


def cabe_no_expediente(inicio: datetime, fim: datetime) -> bool:
    abertura = inicio.replace(hour=HORA_ABERTURA, minute=0)
    fechamento = inicio.replace(hour=HORA_FECHAMENTO, minute=0)
    return abertura <= inicio and fim <= fechamento


def formatar_horario(horario: datetime) -> str: return horario.strftime("%d/%m/%Y %H:%M")