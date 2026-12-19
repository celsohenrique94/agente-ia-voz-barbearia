import httpx2

ENDERECO_API = "http://127.0.0.1:8000"


def exibir_servicos_disponiveis() -> str:
    print("Consultando serviços disponíveis...")
    resposta_api = httpx2.get(f"{ENDERECO_API}/tarefas/servicos")
    return resposta_api.text


def agendar_horario(nome_cliente: str,
                    telefone_cliente: str,
                    servico_id: int,
                    horario_agendamento: str) -> str:

    dados = {"nome_cliente": nome_cliente,
             "telefone_cliente": telefone_cliente,
             "servico_id": servico_id,
             "horario_agendamento": horario_agendamento}

    print("Agendando horário...")
    resposta_api = httpx2.post(f"{ENDERECO_API}/tarefas/agendamento", json=dados)
    return resposta_api.text


def cancelar_agendamento(telefone_cliente: str,
                         horario_agendamento: str,
                         codigo_cancelamento: int) -> str:
    dados = {"telefone_cliente": telefone_cliente,
             "horario_agendamento": horario_agendamento,
             "codigo_cancelamento": codigo_cancelamento}

    print("Cancelando agendamento...")
    resposta_api = httpx2.post(f"{ENDERECO_API}/tarefas/cancelar", json=dados)
    return resposta_api.text


def consultar_agendamento(telefone_cliente: str,
                          codigo_cancelamento: int) -> str:

    dados = {
        "telefone_cliente": telefone_cliente,
        "codigo_cancelamento": codigo_cancelamento
    }

    print("Consultando agendamento ...")
    resposta_api = httpx2.post(f"{ENDERECO_API}/tarefas/consultar-agendamento", json=dados)
    return resposta_api.text


def verificar_disponibilidade(dia: str,
                              servico_id: int) -> str:

    dados = {
        "dia": dia,
        "servico_id": servico_id
    }

    print("Realizando consulta...")
    resposta_api = httpx2.get(f"{ENDERECO_API}/tarefas/verificar-disponibilidade", params=dados)
    return resposta_api.text