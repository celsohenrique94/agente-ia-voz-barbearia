import json
from time import perf_counter
from types import SimpleNamespace

import httpx2
from google.genai._interactions_errors import APIError

from agente.ferramentas import FERRAMENTAS
from agente.gemini import enviar_ao_gemini
from agente.limites import AVISO_PEDIDO_NAO_CONCLUIDO, MAXIMO_IDAS_POR_MENSAGEM, verificar_limites
from agente.registro import salvar_conversa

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


def realizar_etapa(entrada, id_anterior, etapas):
    inicio = perf_counter()
    resposta = enviar_ao_gemini(entrada, id_anterior)
    tempo_resposta_ms = round((perf_counter() - inicio) * 1000)

    resultados = executar_ferramentas(resposta)
    etapas.append((resposta, tempo_resposta_ms, resultados))
    return resposta, resultados


def atender(mensagem_usuario: str, id_anterior: str | None, etapas: list):
    resposta, resultados = realizar_etapa(mensagem_usuario, id_anterior, etapas)
    acoes_concluidas = []

    while resultados:
        acoes_concluidas += listar_acoes_concluidas(resultados)

        if len(etapas) == MAXIMO_IDAS_POR_MENSAGEM:
            return SimpleNamespace(id=id_anterior, output_text=" ".join(acoes_concluidas) or AVISO_PEDIDO_NAO_CONCLUIDO)

        try:
            resposta, resultados = realizar_etapa(resultados, resposta.id, etapas)
        except APIError:
            if not acoes_concluidas:
                raise
            # O horário já foi salvo ou cancelado: sem isto, o cliente não receberia o código e tentaria de novo
            return SimpleNamespace(id=id_anterior, output_text=" ".join(acoes_concluidas))

    return resposta


def conversar(mensagem_usuario: str, id_anterior: str | None):
    aviso_de_limite = verificar_limites(id_anterior)
    if aviso_de_limite is not None:
        return aviso_de_limite

    etapas = []
    id_do_chat = id_anterior

    try:
        resposta = atender(mensagem_usuario, id_anterior, etapas)
        id_do_chat = resposta.id
        return resposta
    finally:
        salvar_conversa(id_anterior, id_do_chat, mensagem_usuario, etapas)
