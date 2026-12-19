import secrets
from datetime import date, datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import exists, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from modelos import Agendamento, Servico, StatusAgendamento
from utilitarios import (
    FUSO_BRASILIA,
    LIMITE_ERROS_CANCELAMENTO,
    MAIOR_CODIGO,
    MENOR_CODIGO,
    TEMPO_BLOQUEIO_CANCELAMENTO,
)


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


# Usada por consultar e cancelar: as duas dividem o mesmo limite de erros, senão daria para
# descobrir o código em uma e usar na outra
async def encontrar_agendamento_do_cliente(
    sessao_banco: AsyncSession, telefone_cliente: str, codigo_cancelamento: int, horario_agendado: datetime | None = None
) -> Agendamento:
    momento_atual = datetime.now(FUSO_BRASILIA)

    # Agendamentos antigos podem ter parênteses e traços no telefone; o pedido já chega só com números
    telefone_salvo_so_numeros = func.regexp_replace(Agendamento.telefone_cliente, "[^0-9]", "", "g")

    # O with_for_update faz pedidos simultâneos esperarem a vez; sem ele, vários palpites juntos furariam o limite
    consulta_agendamentos = (
        select(Agendamento)
        .where(telefone_salvo_so_numeros == telefone_cliente)
        .where(Agendamento.horario_agendamento > momento_atual)
        .where(Agendamento.status == StatusAgendamento.AGENDADO)
        .order_by(Agendamento.id)
        .with_for_update()
    )
    agendamentos_do_telefone = (await sessao_banco.scalars(consulta_agendamentos)).all()

    inicio_do_bloqueio = momento_atual - TEMPO_BLOQUEIO_CANCELAMENTO

    telefone_bloqueado = any(
        agendamento.erros_cancelamento >= LIMITE_ERROS_CANCELAMENTO and agendamento.ultimo_erro_cancelamento > inicio_do_bloqueio
        for agendamento in agendamentos_do_telefone
    )

    if telefone_bloqueado:
        raise HTTPException(status_code=429, detail="Muitas tentativas. Tente de novo em 1 hora ou fale com a barbearia.")

    for agendamento in agendamentos_do_telefone:
        horario_confere = horario_agendado is None or agendamento.horario_agendamento == horario_agendado
        if horario_confere and agendamento.codigo_cancelamento == codigo_cancelamento:
            return agendamento

    for agendamento in agendamentos_do_telefone:
        possui_erro_recente = agendamento.ultimo_erro_cancelamento is not None and agendamento.ultimo_erro_cancelamento > inicio_do_bloqueio
        agendamento.erros_cancelamento = agendamento.erros_cancelamento + 1 if possui_erro_recente else 1
        agendamento.ultimo_erro_cancelamento = momento_atual

    await sessao_banco.commit()

    raise HTTPException(status_code=404, detail="Agendamento não encontrado. Verifique as informações e tente novamente.")


async def buscar_horarios_ocupados(sessao_banco: AsyncSession, dia: date) -> list[tuple[datetime, datetime]]:
    inicio_do_dia = datetime(dia.year, dia.month, dia.day, tzinfo=FUSO_BRASILIA)
    fim_do_dia = inicio_do_dia + timedelta(days=1)

    agendamentos_do_dia = await sessao_banco.execute(
        select(Agendamento.horario_agendamento, Servico.duracao_minutos)
        .join(Servico, Agendamento.servico_id == Servico.id)
        .where(Agendamento.status == StatusAgendamento.AGENDADO)
        .where(Agendamento.horario_agendamento >= inicio_do_dia)
        .where(Agendamento.horario_agendamento < fim_do_dia)
    )

    ocupados = []

    for inicio, duracao in agendamentos_do_dia:
        fim = inicio + timedelta(minutes=duracao)
        ocupados.append((inicio, fim))

    return ocupados
