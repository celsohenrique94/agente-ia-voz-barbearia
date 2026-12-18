import secrets
from datetime import datetime

from sqlalchemy import exists, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from modelos import Agendamento, Servico, StatusAgendamento
from utilitarios import MAIOR_CODIGO, MENOR_CODIGO


async def existe_conflito_de_horario(sessao_banco: AsyncSession, horario_inicio: datetime, horario_fim: datetime) -> bool:
    inicio_agendamento_existente = Agendamento.horario_agendamento
    fim_agendamento_existente = Agendamento.horario_agendamento + func.make_interval(
        0, 0, 0, 0, 0, Servico.duracao_minutos # (anos, meses, semanas, dias, horas, minutos)
    )

    existente_comeca_antes_do_novo_terminar = inicio_agendamento_existente < horario_fim
    existente_termina_depois_do_novo_comecar = fim_agendamento_existente > horario_inicio

    verificar_conflito = select(
        exists()
        .where(Agendamento.servico_id == Servico.id)
        .where(Agendamento.status == "agendado")
        .where(existente_comeca_antes_do_novo_terminar)
        .where(existente_termina_depois_do_novo_comecar)
    )

    return bool(await sessao_banco.scalar(verificar_conflito))


async def sortear_codigo_cancelamento(sessao_banco: AsyncSession) -> int:
    while True:
        codigo_sorteado = MENOR_CODIGO + secrets.randbelow(MAIOR_CODIGO - MENOR_CODIGO + 1)

        # Agendamentos cancelados ou que já passaram liberam o código para ser reaproveitado
        verificar_uso = select(
            exists()
            .where(Agendamento.codigo_cancelamento == codigo_sorteado)
            .where(Agendamento.status == StatusAgendamento.AGENDADO)
            .where(Agendamento.horario_agendamento > func.now())
        )

        if not await sessao_banco.scalar(verificar_uso):
            return codigo_sorteado
