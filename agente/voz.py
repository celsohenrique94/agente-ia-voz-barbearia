import asyncio
import logging
import os

from dotenv import load_dotenv
from fastapi import WebSocket
from google import genai
from google.genai.errors import APIError
from websockets.exceptions import WebSocketException

from agente.conversa import API_SEM_RESPOSTA, listar_acoes_concluidas
from agente.ferramentas import DESCRICOES, FERRAMENTAS
from agente.gemini import montar_instrucoes

load_dotenv()

# A voz só existe na versão v1beta da API; o padrão da biblioteca é a v1, que responde 404
cliente_voz = genai.Client(api_key=os.getenv("GEMINI_API_KEY"), http_options={"api_version": "v1beta"})

MODELO_VOZ = "gemini-live-1"
VOZ = "Aoede"
FORMATO_DO_CLIENTE = "audio/pcm;rate=16000"
INSTRUCOES_DA_VOZ = (
    "Esta conversa é por voz, como uma ligação. Não use emojis nem listas, e fale os horários por extenso, "
    "como 'nove da manhã' ou 'três e meia da tarde'."
)

# Recusa ao conectar, queda no meio da ligação e falta de internet
FALHAS_DO_GEMINI = (APIError, WebSocketException, OSError)


def adaptar_para_voz(descricao):
    adaptada = {
        "name": descricao["name"],
        "description": descricao["description"],
        # O padrão da voz é falar sem esperar a ferramenta: o agente poderia dizer "agendado" antes de a API confirmar
        "behavior": "BLOCKING",
    }
    if "parameters" in descricao:
        adaptada["parameters_json_schema"] = descricao["parameters"]
    return adaptada


def montar_configuracao():
    return {
        "response_modalities": ["AUDIO"],
        "speech_config": {
            # Sem o idioma, a voz usa o inglês como base e fala com sotaque
            "language_code": "pt-BR",
            "voice_config": {"prebuilt_voice_config": {"voice_name": VOZ}},
        },
        "input_audio_transcription": {},
        "output_audio_transcription": {},
        "system_instruction": f"{montar_instrucoes()}\n\n{INSTRUCOES_DA_VOZ}",
        "tools": [{"function_declarations": [adaptar_para_voz(descricao) for descricao in DESCRICOES]}],
    }


async def levar_som_do_cliente(navegador: WebSocket, ligacao):
    async for som in navegador.iter_bytes():
        await ligacao.send_realtime_input(audio={"data": som, "mime_type": FORMATO_DO_CLIENTE})


async def executar_pedidos(pedidos, pedidos_cancelados, navegador: WebSocket, ligacao):
    resultados = []
    # Um por vez, na ordem: ao remarcar, o horário novo precisa ser agendado antes de o antigo ser cancelado
    for pedido in pedidos:
        try:
            # As ferramentas são funções comuns: em outra thread, elas não param o som enquanto esperam a API
            resultado = await asyncio.to_thread(FERRAMENTAS[pedido.name], **(pedido.args or {}))
        except Exception as erro:
            # Sem um resultado, o Gemini ficaria esperando em silêncio
            logging.error("A ferramenta %s falhou: %s", pedido.name, type(erro).__name__)
            resultado = API_SEM_RESPOSTA

        resultados.append({"id": pedido.id, "name": pedido.name, "response": {"result": resultado}})

        # Vai direto para a página: o código chega por escrito mesmo se o agente for interrompido ou a ligação cair
        acoes = listar_acoes_concluidas([{"result": resultado}])
        if acoes:
            await navegador.send_json({"tipo": "acao", "texto": " ".join(acoes)})

    esperados = [resultado for resultado in resultados if resultado["id"] not in pedidos_cancelados]
    if esperados:
        await ligacao.send_tool_response(function_responses=esperados)


async def levar_respostas_do_gemini(navegador: WebSocket, ligacao, ferramentas: list[asyncio.Task]):
    pedidos_cancelados = set()

    # receive() termina a cada resposta completa; a ligação segue até alguém desligar
    while True:
        async for resposta in ligacao.receive():
            if resposta.tool_call:
                pedidos = resposta.tool_call.function_calls
                ferramentas.append(asyncio.create_task(executar_pedidos(pedidos, pedidos_cancelados, navegador, ligacao)))
            if resposta.tool_call_cancellation:
                pedidos_cancelados.update(resposta.tool_call_cancellation.ids)

            conteudo = resposta.server_content
            if conteudo is None:
                continue
            if conteudo.interrupted:
                await navegador.send_json({"tipo": "interrompido"})
            if conteudo.input_transcription and conteudo.input_transcription.text:
                await navegador.send_json({"tipo": "cliente", "texto": conteudo.input_transcription.text})
            if conteudo.output_transcription and conteudo.output_transcription.text:
                await navegador.send_json({"tipo": "agente", "texto": conteudo.output_transcription.text})
            if resposta.data:
                await navegador.send_bytes(resposta.data)


async def atender_ligacao(navegador: WebSocket):
    ferramentas = []

    async with cliente_voz.aio.live.connect(model=MODELO_VOZ, config=montar_configuracao()) as ligacao:
        sentidos = [
            asyncio.create_task(levar_som_do_cliente(navegador, ligacao)),
            asyncio.create_task(levar_respostas_do_gemini(navegador, ligacao, ferramentas)),
        ]
        try:
            terminados, _ = await asyncio.wait(sentidos, return_when=asyncio.FIRST_COMPLETED)
            falha = next((sentido.exception() for sentido in terminados if sentido.exception()), None)
            if falha:
                # Um horário pode estar sendo salvo agora: espera, para a página ainda receber o código
                await asyncio.gather(*ferramentas, return_exceptions=True)
                raise falha
        finally:
            for tarefa in [*sentidos, *ferramentas]:
                tarefa.cancel()
            await asyncio.gather(*sentidos, *ferramentas, return_exceptions=True)
