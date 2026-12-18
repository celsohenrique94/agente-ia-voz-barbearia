import os
from dotenv import load_dotenv

from fastapi import FastAPI

aplicacao = FastAPI(title="API de Exemplo", description="Uma API de exemplo usando FastAPI", version="1.0.0")

from rotas_tarefas import roteador_tarefas

aplicacao.include_router(roteador_tarefas)

load_dotenv()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")