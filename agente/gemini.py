import os
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from google import genai

from agente.ferramentas import DESCRICOES
from utilitarios import FUSO_BRASILIA

load_dotenv()

# Repete uma vez só as falhas do próprio Gemini; repetir o 429 gastaria o limite de pedidos à toa
OPCOES_HTTP = {
    "timeout": 30_000,
    "retry_options": {"attempts": 2, "http_status_codes": [500, 502, 503, 504]},
}
cliente_gemini = genai.Client(api_key=os.getenv("GEMINI_API_KEY"), http_options=OPCOES_HTTP)

MODELO = "gemini-helium"
INSTRUCOES = (Path(__file__).parent / "SYSTEMPROMPT.md").read_text(encoding="utf-8")


def montar_instrucoes():
    data_atual = datetime.now(FUSO_BRASILIA)
    return f"{INSTRUCOES}\n\nAgora é {data_atual:%A, %d/%m/%Y, %H:%M}, no horário de Brasília."


def enviar_ao_gemini(entrada, id_anterior):
    return cliente_gemini.interactions.create(
        model=MODELO,
        system_instruction=montar_instrucoes(),
        tools=DESCRICOES,
        previous_interaction_id=id_anterior,
        input=entrada,
    )
