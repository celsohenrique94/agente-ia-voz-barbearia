import asyncio
import os
import shutil
import socket
import subprocess
from pathlib import Path

import pytest


def localizar_pasta_do_postgres() -> Path:
    executavel_no_path = shutil.which("initdb")
    if executavel_no_path:
        return Path(executavel_no_path).parent

    instalacoes = sorted(Path("C:/Program Files/PostgreSQL").glob("*/bin/initdb.exe"))
    if not instalacoes:
        raise RuntimeError("Os testes precisam do PostgreSQL instalado neste computador.")
    return instalacoes[-1].parent


def reservar_porta_livre() -> int:
    with socket.socket() as conexao:
        conexao.bind(("127.0.0.1", 0))
        return conexao.getsockname()[1]


PORTA_BANCO_TESTE = reservar_porta_livre()

# Precisa vir antes de importar o projeto: o modelos.py lê o DIRECT_URL ao ser importado,
# e o load_dotenv não sobrescreve uma variável que já existe. Assim o banco real nunca é usado.
os.environ["DIRECT_URL"] = f"postgresql+psycopg://teste@127.0.0.1:{PORTA_BANCO_TESTE}/postgres"

# Pelo mesmo motivo: com uma chave falsa, nenhum teste consegue gastar o limite do Gemini.
os.environ["GEMINI_API_KEY"] = "chave-de-teste"

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete
from sqlalchemy.orm import Session

from modelos import Agendamento, Base, Conversacao, Mensagem, Servico, TipoServico
from principal import aplicacao


@pytest.fixture(scope="session")
def banco_teste(tmp_path_factory):
    pasta_postgres = localizar_pasta_do_postgres()
    pasta_dados = tmp_path_factory.mktemp("postgres") / "dados"

    def executar(programa: str, *argumentos: str) -> None:
        # Sem DEVNULL, o Postgres herda a saída do pytest e o comando nunca termina no Windows.
        subprocess.run(
            [str(pasta_postgres / programa), "-D", str(pasta_dados), *argumentos],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    executar("initdb", "-U", "teste", "-A", "trust", "-E", "UTF8", "--locale=C")
    executar("pg_ctl", "-w", "-o", f"-p {PORTA_BANCO_TESTE} -c listen_addresses=127.0.0.1", "start")

    conexao_banco = create_engine(os.environ["DIRECT_URL"])
    try:
        Base.metadata.create_all(conexao_banco)
        yield conexao_banco
    finally:
        conexao_banco.dispose()
        executar("pg_ctl", "-w", "-m", "immediate", "stop")
        shutil.rmtree(pasta_dados, ignore_errors=True)


@pytest.fixture(scope="session")
def cliente(banco_teste):
    # O Psycopg assíncrono não funciona com o loop padrão do Windows.
    with TestClient(aplicacao, backend_options={"loop_factory": asyncio.SelectorEventLoop}) as cliente_http:
        yield cliente_http


@pytest.fixture
def sessao(banco_teste):
    with Session(banco_teste) as sessao_teste:
        yield sessao_teste
        sessao_teste.rollback()
        sessao_teste.execute(delete(Agendamento))
        sessao_teste.execute(delete(Servico))
        sessao_teste.execute(delete(Mensagem))
        sessao_teste.execute(delete(Conversacao))
        sessao_teste.commit()


@pytest.fixture
def servico_corte(sessao) -> int:
    servico = Servico(tipo_servico=TipoServico.CORTE, duracao_minutos=30, preco_centavos=5000)
    sessao.add(servico)
    sessao.commit()
    return servico.id
