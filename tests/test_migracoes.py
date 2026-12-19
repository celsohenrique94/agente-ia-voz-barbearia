import os
from io import StringIO
from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError

from modelos import Base

VERSAO_ANTERIOR = "3f24e8b76d99"


@pytest.fixture
def banco_migracoes(banco_teste):
    with banco_teste.connect().execution_options(isolation_level="AUTOCOMMIT") as conexao:
        conexao.execute(text("DROP DATABASE IF EXISTS migracoes"))
        conexao.execute(text("CREATE DATABASE migracoes"))
    endereco = banco_teste.url.set(database="migracoes")

    # Configuração montada aqui, com o endereço do banco temporário.
    configuracao = Config()
    configuracao.set_main_option("script_location", str(Path(__file__).parent.parent / "alembic"))
    configuracao.set_main_option("sqlalchemy.url", endereco.render_as_string(hide_password=False))

    conexao_banco = create_engine(endereco)
    yield configuracao, conexao_banco
    conexao_banco.dispose()


def test_alembic_usa_o_endereco_do_ambiente_e_nao_o_do_arquivo(banco_teste):
    saida = StringIO()
    configuracao = Config(Path(__file__).parent.parent / "alembic.ini", stdout=saida)

    # O alembic.ini vai para o git, então não pode ter o endereço com a senha do banco.
    assert configuracao.get_main_option("sqlalchemy.url") is None

    command.current(configuracao, verbose=True)

    assert os.environ["DIRECT_URL"] in saida.getvalue()


def test_migracoes_geram_o_mesmo_banco_que_os_modelos(banco_migracoes):
    configuracao, conexao_banco = banco_migracoes
    command.upgrade(configuracao, "head")

    with conexao_banco.connect() as conexao:
        diferencas = compare_metadata(MigrationContext.configure(conexao), Base.metadata)

    assert diferencas == []


def test_mensagem_em_texto_vira_bloco_de_texto(banco_migracoes):
    configuracao, conexao_banco = banco_migracoes
    command.upgrade(configuracao, VERSAO_ANTERIOR)
    with conexao_banco.begin() as conexao:
        conexao.execute(text("INSERT INTO conversacoes (id) VALUES (1)"))
        conexao.execute(text("INSERT INTO mensagens (conversa_id, funcao, conteudo) VALUES (1, 'usuario', 'Olá')"))

    command.upgrade(configuracao, "head")

    with conexao_banco.connect() as conexao:
        conteudo = conexao.scalar(text("SELECT conteudo FROM mensagens"))
    assert conteudo == [{"type": "text", "text": "Olá"}]


def test_conversa_nova_comeca_sem_horario_de_termino(banco_migracoes):
    configuracao, conexao_banco = banco_migracoes
    command.upgrade(configuracao, "head")

    with conexao_banco.begin() as conexao:
        conexao.execute(text("INSERT INTO conversacoes (id) VALUES (1)"))
        terminou_em = conexao.scalar(text("SELECT terminou_em FROM conversacoes"))

    assert terminou_em is None


def test_duas_conversas_nao_podem_ter_a_mesma_interacao(banco_migracoes):
    configuracao, conexao_banco = banco_migracoes
    command.upgrade(configuracao, "f19d3b7a52c6")
    with conexao_banco.begin() as conexao:
        conexao.execute(text("INSERT INTO conversacoes (id) VALUES (1), (2)"))

    # As conversas que já existiam ficam sem interação, e isso não conta como repetição
    command.upgrade(configuracao, "head")

    with conexao_banco.begin() as conexao:
        conexao.execute(text("UPDATE conversacoes SET ultima_interacao_id = 'r1' WHERE id = 1"))
    with pytest.raises(IntegrityError), conexao_banco.begin() as conexao:
        conexao.execute(text("UPDATE conversacoes SET ultima_interacao_id = 'r1' WHERE id = 2"))


def test_agendamentos_existentes_recebem_codigo_de_cancelamento(banco_migracoes):
    configuracao, conexao_banco = banco_migracoes
    command.upgrade(configuracao, "c5d81f0a7e24")
    with conexao_banco.begin() as conexao:
        conexao.execute(text("INSERT INTO servicos (id, tipo_servico, duracao_minutos, preco_centavos) VALUES (1, 'corte', 30, 5000)"))
        conexao.execute(text("""
            INSERT INTO agendamentos (nome_cliente, telefone_cliente, servico_id, horario_agendamento, status)
            SELECT 'Cliente Teste', '11999999999', 1, now() + dia * interval '1 day', 'agendado' FROM generate_series(1, 200) AS dia
        """))

    command.upgrade(configuracao, "head")

    with conexao_banco.connect() as conexao:
        codigos = conexao.scalars(text("SELECT codigo_cancelamento FROM agendamentos")).all()
    assert len(codigos) == 200
    assert all(100_000 <= codigo <= 999_999 for codigo in codigos)
    assert len(set(codigos)) > 1


def test_migracao_pode_ser_desfeita_e_refeita(banco_migracoes):
    configuracao, conexao_banco = banco_migracoes
    command.upgrade(configuracao, "head")
    with conexao_banco.begin() as conexao:
        conexao.execute(text("INSERT INTO conversacoes (id) VALUES (1)"))
        conexao.execute(text("""INSERT INTO mensagens (conversa_id, funcao, conteudo) VALUES (1, 'usuario', '[{"type": "text", "text": "Olá"}]')"""))

    command.downgrade(configuracao, VERSAO_ANTERIOR)
    command.upgrade(configuracao, "head")

    with conexao_banco.connect() as conexao:
        assert conexao.scalar(text("SELECT conteudo FROM mensagens")) == [{"type": "text", "text": "Olá"}]
