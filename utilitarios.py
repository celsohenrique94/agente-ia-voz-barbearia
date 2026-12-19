from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

FUSO_BRASILIA = ZoneInfo("America/Sao_Paulo")
HORA_ABERTURA = 9
HORA_FECHAMENTO = 20
INTERVALO_MINUTOS = 10
MENOR_CODIGO = 100_000
MAIOR_CODIGO = 999_999
LIMITE_ERROS_CANCELAMENTO = 5
TEMPO_BLOQUEIO_CANCELAMENTO = timedelta(hours=1)
DIAS_FECHADOS = (5, 6)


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


def analisar_intervalos(dia: date,
                        duracao: timedelta,
                        ocupados: list[tuple[datetime, datetime]]) -> list[datetime]:

    horario = datetime(dia.year, dia.month, dia.day, HORA_ABERTURA, tzinfo=FUSO_BRASILIA)
    fechamento = horario.replace(hour=HORA_FECHAMENTO)

    horarios_livres = []

    while horario + duracao <= fechamento:
        fim = horario + duracao
        ocupado = False
    
        for inicio_outro, fim_outro in ocupados:
            if horario< fim_outro and fim > inicio_outro:
                ocupado = True

        if not ocupado and horario > datetime.now(FUSO_BRASILIA):
            horarios_livres.append(horario)

        horario += timedelta(minutes=INTERVALO_MINUTOS)

    return horarios_livres


def juntar_em_faixas(horarios_livres: list[datetime]) -> list[list[datetime]]:
    faixas = []

    for horario in horarios_livres:
        continua_a_faixa = faixas and horario - faixas[-1][1] == timedelta(minutes=INTERVALO_MINUTOS)

        if continua_a_faixa:
            faixas[-1][1] = horario
        else:
            faixas.append([horario, horario])

    return faixas


def fechado_no_dia(dia: date) -> bool:
     return dia.weekday() in DIAS_FECHADOS