from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select

from modelos import Agendamento

FUSO_BRASILIA = ZoneInfo("America/Sao_Paulo")
DEZ_DA_MANHA = (datetime.now(FUSO_BRASILIA) + timedelta(days=2)).replace(hour=10, minute=0, second=0, microsecond=0)
# A barbearia fecha no fim de semana: sem isto, os testes falhariam às quintas e sextas
while DEZ_DA_MANHA.weekday() in (5, 6):
    DEZ_DA_MANHA += timedelta(days=1)

SABADO = DEZ_DA_MANHA + timedelta(days=5 - DEZ_DA_MANHA.weekday())
DOMINGO = SABADO + timedelta(days=1)


def agendar(cliente, servico_id, horario=DEZ_DA_MANHA, **campos_alterados):
    dados = {
        "nome_cliente": "Cliente Teste",
        "telefone_cliente": "11999999999",
        "servico_id": servico_id,
        "horario_agendamento": horario.isoformat(),
    }
    return cliente.post("/tarefas/agendamento", json=dados | campos_alterados)



def buscar_agendamentos(sessao):
    return sessao.scalars(select(Agendamento)).all()
