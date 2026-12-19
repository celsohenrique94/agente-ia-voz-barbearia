from agente.funcoes import (
    agendar_horario,
    cancelar_agendamento,
    consultar_agendamento,
    exibir_servicos_disponiveis,
    verificar_disponibilidade,
)

CONSULTAR_SERVICOS_DISPONIVEIS = {
    "type": "function",
    "name": "exibir_servicos_disponiveis",
    "description": "Mostra os serviços da barbearia com id, tipo, duração em minutos e preço em centavos. Use quando o cliente perguntar sobre serviços, preços ou duração.",
}

AGENDAR_HORARIO = {
    "type": "function",
    "name": "agendar_horario",
    "description": "Agenda um serviço na barbearia. Use só depois que o cliente confirmar nome, telefone, serviço e horário.",
    "parameters": {
        "type": "object",
        "properties": {
            "nome_cliente": {"type": "string", "description": "Nome no formato padrão. Exemplo: João da Silva Santos dos Anjos"},
            "telefone_cliente": {"type": "string", "description": "Com DDD, apenas números. Exemplo: 11999999999"},
            "servico_id": {"type": "integer", "description": "ID do serviço, obtido em exibir_servicos_disponiveis"},
            "horario_agendamento": {"type": "string", "description": "Dia e hora no formato AAAA-MM-DDTHH:MM. Exemplo: 2027-01-15T15:00"},
        },
        "required": ["nome_cliente", "telefone_cliente", "servico_id", "horario_agendamento"],
    },
}

CANCELAR_AGENDAMENTO = {
    "type": "function",
    "name": "cancelar_agendamento",
    "description": "Cancela um agendamento existente. Use só depois que o cliente informar telefone, horário e código de cancelamento, e confirmar que quer cancelar.",
    "parameters": {
        "type": "object",
        "properties": {
            "telefone_cliente": {"type": "string", "description": "Com DDD, apenas números. Exemplo: 11999999999"},
            "horario_agendamento": {"type": "string", "description": "Dia e hora no formato AAAA-MM-DDTHH:MM. Exemplo: 2027-01-15T15:00"},
            "codigo_cancelamento": {"type": "integer", "description": "Código de 6 números que o cliente recebeu ao agendar. Peça ao cliente e nunca invente."},
        },
        "required": ["telefone_cliente", "horario_agendamento", "codigo_cancelamento"],
    },
}

CONSULTAR_AGENDAMENTO = {
    "type": "function",
    "name": "consultar_agendamento",
    "description": "Mostra o serviço, o dia e o horário de um agendamento futuro. Use quando o cliente esquecer ou quiser conferir o que agendou. Precisa do telefone e do código de cancelamento.",
    "parameters": {
        "type": "object",
        "properties": {
            "telefone_cliente": {"type": "string", "description": "Com DDD, apenas números. Exemplo: 11999999999"},
            "codigo_cancelamento": {"type": "integer", "description": "Código de 6 números que o cliente recebeu ao agendar. Peça ao cliente e nunca invente."},
        },
        "required": ["telefone_cliente", "codigo_cancelamento"],
    },
}

VERIFICAR_DISPONIBILIDADE = {
    "type": "function",
    "name": "verificar_disponibilidade",
    "description": "Mostra os horários livres de um dia para um serviço, em faixas. Cada faixa vai do primeiro ao último horário em que o serviço pode começar, de 10 em 10 minutos, já contando a duração. Lista vazia significa que não há horário livre nesse dia. Use quando o cliente perguntar quais horários estão livres ou quiser saber se um horário está disponível.",
    "parameters": {
        "type": "object",
        "properties": {
            "dia": {"type": "string", "description": "Dia no formato AAAA-MM-DD. Exemplo: 2027-01-15"},
            "servico_id": {"type": "integer", "description": "ID do serviço, obtido em exibir_servicos_disponiveis"}
        },
        "required": ["dia", "servico_id"]
    }
}

# Ferramenta nova entra nas duas listas: a primeira o Gemini lê, a segunda o Python executa
DESCRICOES = [CONSULTAR_SERVICOS_DISPONIVEIS, AGENDAR_HORARIO, CANCELAR_AGENDAMENTO, CONSULTAR_AGENDAMENTO, VERIFICAR_DISPONIBILIDADE]
FERRAMENTAS = {
    "exibir_servicos_disponiveis": exibir_servicos_disponiveis,
    "agendar_horario": agendar_horario,
    "cancelar_agendamento": cancelar_agendamento,
    "consultar_agendamento": consultar_agendamento,
    "verificar_disponibilidade": verificar_disponibilidade,
}
