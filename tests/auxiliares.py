from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select

from modelos import Agendamento

FUSO_BRASILIA = ZoneInfo("America/Sao_Paulo")
DEZ_DA_MANHA = (datetime.now(FUSO_BRASILIA) + timedelta(days=2)).replace(hour=10, minute=0, second=0, microsecond=0)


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
