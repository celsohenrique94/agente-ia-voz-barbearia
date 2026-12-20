import logging

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from google.genai._interactions_errors import APIError

from agente.conversa import conversar
from agente.voz import FALHAS_DO_GEMINI, atender_ligacao
from esquemas import MensagemAgenteSchema

AVISO_INDISPONIVEL = "O atendimento está indisponível no momento. Tente de novo em instantes."

roteador_agente = APIRouter(prefix="/agente", tags=["Agente"])


@roteador_agente.post("/mensagem")
def receber_mensagem(dados: MensagemAgenteSchema) -> dict[str, str | None]:
    try:
        resposta = conversar(dados.mensagem, dados.conversa_id)
    except APIError as erro:
        logging.error("O Gemini falhou: %s: %s", type(erro).__name__, erro)
        raise HTTPException(status_code=503, detail=AVISO_INDISPONIVEL)

    return {
        "conversa_id": resposta.id,
        "resposta": resposta.output_text,
    }


@roteador_agente.websocket("/voz")
async def receber_ligacao(navegador: WebSocket):
    await navegador.accept()
    try:
        try:
            await atender_ligacao(navegador)
        except FALHAS_DO_GEMINI as erro:
            logging.error("A ligação com o Gemini falhou: %s: %s", type(erro).__name__, erro)
            await navegador.send_json({"tipo": "erro", "texto": AVISO_INDISPONIVEL})
            await navegador.close(code=1011)
    except WebSocketDisconnect:
        pass  # O cliente desligou: não há mais para quem avisar
