import json
from types import SimpleNamespace

import httpx2
from google.genai._interactions_errors import APIError

from agente.ferramentas import FERRAMENTAS
from agente.gemini import enviar_ao_gemini

# A API pode ter gravado antes de a conexão cair, por isso o agente não pode afirmar que deu certo nem que falhou
API_SEM_RESPOSTA = (
    "O sistema da barbearia não respondeu, e não dá para saber se a ação foi feita. "
    "Avise o cliente e oriente a tentar de novo em instantes ou falar com a barbearia."
)


def executar_ferramentas(resposta):
    resultados = []
    for passo in resposta.steps:
        if passo.type == "function_call":
            funcao = FERRAMENTAS[passo.name]

            try:
                resultado = funcao(**passo.arguments)
            except httpx2.RequestError:
                resultado = API_SEM_RESPOSTA

            resultados.append({
                "type": "function_result",
                "name": passo.name,
                "call_id": passo.id,
                "result": resultado,
            })
    return resultados


def listar_acoes_concluidas(resultados):
    acoes = []
    for resultado in resultados:
        # A API só devolve "Mensagem" quando agenda ou cancela com sucesso
        if '"Mensagem"' not in resultado["result"]:
            continue

        dados = json.loads(resultado["result"])
        acoes.append(dados["Mensagem"])
        if "codigo_cancelamento" in dados:
            acoes.append(f"Seu código de cancelamento é {dados['codigo_cancelamento']}. Guarde esse número.")
    return acoes


def conversar(mensagem_usuario: str, id_anterior: str | None):
    resposta = enviar_ao_gemini(mensagem_usuario, id_anterior)
    resultados = executar_ferramentas(resposta)
    acoes_concluidas = []

    while resultados:
        acoes_concluidas += listar_acoes_concluidas(resultados)

        try:
            resposta = enviar_ao_gemini(resultados, resposta.id)
        except APIError:
            if not acoes_concluidas:
                raise
            # O horário já foi salvo ou cancelado: sem isto, o cliente não receberia o código e tentaria de novo
            return SimpleNamespace(id=id_anterior, output_text=" ".join(acoes_concluidas))

        resultados = executar_ferramentas(resposta)

    return resposta
