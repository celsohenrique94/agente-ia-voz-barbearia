from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from consultas import existe_conflito_de_horario, sortear_codigo_cancelamento
from dependencias import pegar_sessao
from esquemas import AgendamentoSchema, CancelamentoSchema, ServicoSchema
from modelos import Agendamento, Servico, StatusAgendamento
from utilitarios import (
    FUSO_BRASILIA,
    HORA_ABERTURA,
    HORA_FECHAMENTO,
    INTERVALO_MINUTOS,
    LIMITE_ERROS_CANCELAMENTO,
    TEMPO_BLOQUEIO_CANCELAMENTO,
    cabe_no_expediente,
    formatar_horario,
    padronizar_horario,
)

roteador_tarefas = APIRouter(prefix="/tarefas", tags=["Tarefas"])


@roteador_tarefas.get("/servicos",
                 summary="Exibir serviços disponíveis",
                 description="Endpoint para exibir os serviços disponíveis do catálogo da barbearia, incluindo informações sobre o tipo de serviço, preço e duração.")
async def exibir_servicos(sessao_banco: AsyncSession = Depends(pegar_sessao)) -> dict[str, list[ServicoSchema]]:
    dados_coletados = await sessao_banco.execute(select(Servico))
    servicos_disponiveis = dados_coletados.scalars().all()
    return {"Servicos": servicos_disponiveis}


@roteador_tarefas.post("/agendamento",
                  summary="Agendar um serviço",
                  description="Endpoint para agendar um serviço específico do catálogo da barbearia, fornecendo informações do cliente, tipo de serviço e horário desejado.")
async def agendar_servico(agendamento: AgendamentoSchema, sessao_banco: AsyncSession = Depends(pegar_sessao)) -> dict[str, str | int]:
    # 1. Padroniza o horário escolhido pelo cliente: fuso de SP e sem segundos
    horario_inicio_agendamento = padronizar_horario(agendamento.horario_agendamento)

    # 2. Não permite agendar no passado
    momento_atual = datetime.now(FUSO_BRASILIA)

    horario_passado = horario_inicio_agendamento <= momento_atual
    if horario_passado:
        raise HTTPException(status_code=400, detail="Não é possível agendar um horário que já passou.")

    if horario_inicio_agendamento.minute % INTERVALO_MINUTOS != 0:
        raise HTTPException(status_code=400, detail=f"Os horários são de {INTERVALO_MINUTOS} em {INTERVALO_MINUTOS} minutos, como 14:00 ou 14:10.")

    # 3. Buscar a duração do serviço escolhido
    servico_escolhido = await sessao_banco.get(Servico, agendamento.servico_id)

    if servico_escolhido is None:
        raise HTTPException(status_code=404, detail="Serviço não encontrado.")

    duracao_servico = timedelta(minutes=servico_escolhido.duracao_minutos)
    horario_fim_agendamento = horario_inicio_agendamento + duracao_servico

    if not cabe_no_expediente(horario_inicio_agendamento, horario_fim_agendamento):
        raise HTTPException(status_code=400, detail=f"O serviço precisa começar e terminar entre {HORA_ABERTURA}:00 e {HORA_FECHAMENTO}:00.")

    # 4. Verificar se existe algum agendamento que se sobrepõe
    # A trava faz pedidos simultâneos esperarem a vez; sem ela, dois clientes poderiam ocupar o mesmo horário ou receber o mesmo código
    await sessao_banco.execute(select(func.pg_advisory_xact_lock(1)))

    if await existe_conflito_de_horario(sessao_banco, horario_inicio_agendamento, horario_fim_agendamento):
        raise HTTPException(status_code=409, detail="O horário selecionado não está disponível. Por favor, escolha outro horário.")

    # 5. Salvar o registro no banco de dados
    codigo_cancelamento = await sortear_codigo_cancelamento(sessao_banco)

    novo_agendamento = Agendamento(
        nome_cliente=agendamento.nome_cliente,
        telefone_cliente=agendamento.telefone_cliente,
        servico_id=agendamento.servico_id,
        horario_agendamento=horario_inicio_agendamento,
        codigo_cancelamento=codigo_cancelamento,
    )

    sessao_banco.add(novo_agendamento)

    try:
        await sessao_banco.commit()
    except IntegrityError:
        await sessao_banco.rollback()
        raise HTTPException(status_code=409, detail="O horário selecionado acabou de ser ocupado. Por favor, escolha outro horário.")

    # 6. Resposta de sucesso
    return {
        "Mensagem": f"Agendamento realizado com sucesso para {formatar_horario(horario_inicio_agendamento)}.",
        "codigo_cancelamento": codigo_cancelamento,
    }


@roteador_tarefas.post("/cancelar",
                       summary="Cancelar um agendamento",
                       description="Endpoint para cancelar um agendamento já existente")
async def cancelar_agendamento(cancelamento: CancelamentoSchema, sessao_banco: AsyncSession = Depends(pegar_sessao)) -> dict[str, str]:

    horario_agendado = padronizar_horario(cancelamento.horario_agendamento)

    momento_atual = datetime.now(FUSO_BRASILIA)

    horario_passado = horario_agendado <= momento_atual

    if horario_passado:
        raise HTTPException(status_code=400, detail="Não é possível cancelar um agendamento que já passou.")

    # Agendamentos antigos podem ter parênteses e traços no telefone; o pedido já chega só com números
    telefone_salvo_so_numeros = func.regexp_replace(Agendamento.telefone_cliente, "[^0-9]", "", "g")

    # O with_for_update faz pedidos simultâneos esperarem a vez; sem ele, vários palpites juntos furariam o limite
    consulta_agendamentos = (
        select(Agendamento)
        .where(telefone_salvo_so_numeros == cancelamento.telefone_cliente)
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
        raise HTTPException(status_code=429, detail="Muitas tentativas de cancelamento. Tente de novo em 1 hora ou fale com a barbearia.")

    for agendamento in agendamentos_do_telefone:
        if agendamento.horario_agendamento == horario_agendado and agendamento.codigo_cancelamento == cancelamento.codigo_cancelamento:
            agendamento.status = StatusAgendamento.CANCELADO
            await sessao_banco.commit()
            return {"Mensagem": "Agendamento cancelado com sucesso."}

    for agendamento in agendamentos_do_telefone:
        possui_erro_recente = agendamento.ultimo_erro_cancelamento is not None and agendamento.ultimo_erro_cancelamento > inicio_do_bloqueio
        agendamento.erros_cancelamento = agendamento.erros_cancelamento + 1 if possui_erro_recente else 1
        agendamento.ultimo_erro_cancelamento = momento_atual

    await sessao_banco.commit()

    raise HTTPException(status_code=404, detail="Agendamento não encontrado. Verifique as informações e tente novamente.")
