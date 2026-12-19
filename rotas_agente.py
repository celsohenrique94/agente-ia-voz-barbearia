import logging

from fastapi import APIRouter, HTTPException
from google.genai._interactions_errors import APIError

from agente.conversa import conversar
from esquemas import MensagemAgenteSchema

roteador_agente = APIRouter(prefix="/agente", tags=["Agente"])


@roteador_agente.post("/mensagem")
def receber_mensagem(dados: MensagemAgenteSchema) -> dict[str, str | None]:
    try:
        resposta = conversar(dados.mensagem, dados.conversa_id)
    except APIError as erro:
        logging.error("O Gemini falhou: %s: %s", type(erro).__name__, erro)
        raise HTTPException(status_code=503, detail="O atendimento está indisponível no momento. Tente de novo em instantes.")

    return {
        "conversa_id": resposta.id,
        "resposta": resposta.output_text,
    }
