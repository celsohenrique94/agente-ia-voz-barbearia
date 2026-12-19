from fastapi import FastAPI

from rotas_agente import roteador_agente
from rotas_tarefas import roteador_tarefas

aplicacao = FastAPI(title="API de Exemplo", description="Uma API de exemplo usando FastAPI", version="1.0.0")

aplicacao.include_router(roteador_agente)
aplicacao.include_router(roteador_tarefas)
