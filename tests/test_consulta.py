from datetime import datetime, timedelta

import pytest
from auxiliares import DEZ_DA_MANHA, FUSO_BRASILIA, agendar, buscar_agendamentos

from modelos import Agendamento, StatusAgendamento

CODIGO = 459239


@pytest.fixture
def agendamento_salvo(sessao, servico_corte) -> Agendamento:
    agendamento = Agendamento("Cliente Teste", "11999999999", servico_corte, DEZ_DA_MANHA, CODIGO)
    sessao.add(agendamento)
    sessao.commit()
    return agendamento


def consultar(cliente, **campos_alterados):
    dados = {"telefone_cliente": "11999999999", "codigo_cancelamento": CODIGO}
    return cliente.post("/tarefas/consultar-agendamento", json=dados | campos_alterados)


def cancelar(cliente, codigo_cancelamento):
    return cliente.post("/tarefas/cancelar", json={
        "telefone_cliente": "11999999999",
        "horario_agendamento": DEZ_DA_MANHA.isoformat(),
        "codigo_cancelamento": codigo_cancelamento,
    })


def test_consulta_mostra_servico_e_horario_de_brasilia_sem_o_codigo(cliente, agendamento_salvo):
    resposta = consultar(cliente)

    assert resposta.status_code == 200
    assert resposta.json() == {"servico": "corte", "horario": f"{DEZ_DA_MANHA:%d/%m/%Y} 10:00"}


def test_consulta_com_o_codigo_recebido_ao_agendar(cliente, servico_corte):
    codigo_recebido = agendar(cliente, servico_corte).json()["codigo_cancelamento"]

    assert consultar(cliente, telefone_cliente="(11) 99999-9999", codigo_cancelamento=codigo_recebido).status_code == 200


def test_consulta_mostra_o_agendamento_do_codigo_informado(cliente, sessao, servico_corte, agendamento_salvo):
    sessao.add(Agendamento("Cliente Teste", "11999999999", servico_corte, DEZ_DA_MANHA.replace(hour=14), CODIGO + 1))
    sessao.commit()

    assert "14:00" in consultar(cliente, codigo_cancelamento=CODIGO + 1).json()["horario"]


@pytest.mark.parametrize(
    "campo_diferente",
    [{"telefone_cliente": "11888888888"}, {"codigo_cancelamento": CODIGO + 1}],
    ids=["outro_telefone", "outro_codigo"],
)
def test_nao_encontra_com_dado_errado(cliente, agendamento_salvo, campo_diferente):
    assert consultar(cliente, **campo_diferente).status_code == 404


def test_nao_mostra_agendamento_cancelado(cliente, sessao, agendamento_salvo):
    agendamento_salvo.status = StatusAgendamento.CANCELADO
    sessao.commit()

    assert consultar(cliente).status_code == 404


def test_nao_mostra_agendamento_que_ja_passou(cliente, sessao, agendamento_salvo):
    agendamento_salvo.horario_agendamento = datetime.now(FUSO_BRASILIA) - timedelta(hours=1)
    sessao.commit()

    assert consultar(cliente).status_code == 404


@pytest.mark.parametrize("codigo", [99_999, 1_000_000, None], ids=["codigo_curto", "codigo_longo", "sem_codigo"])
def test_recusa_codigo_invalido(cliente, codigo):
    assert consultar(cliente, codigo_cancelamento=codigo).status_code == 422


def test_erros_na_consulta_e_no_cancelamento_somam_no_mesmo_limite(cliente, sessao, agendamento_salvo):
    for _ in range(3):
        assert consultar(cliente, codigo_cancelamento=CODIGO + 1).status_code == 404
    for _ in range(2):
        assert cancelar(cliente, CODIGO + 1).status_code == 404

    assert consultar(cliente).status_code == 429
    assert cancelar(cliente, CODIGO).status_code == 429
    sessao.expire_all()
    assert buscar_agendamentos(sessao)[0].status == StatusAgendamento.AGENDADO


def test_consulta_certa_nao_zera_os_erros(cliente, agendamento_salvo):
    for _ in range(4):
        consultar(cliente, codigo_cancelamento=CODIGO + 1)
    assert consultar(cliente).status_code == 200
    consultar(cliente, codigo_cancelamento=CODIGO + 1)

    assert consultar(cliente).status_code == 429
