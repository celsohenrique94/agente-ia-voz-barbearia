from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from itertools import count

import pytest
from auxiliares import DEZ_DA_MANHA, FUSO_BRASILIA, agendar, buscar_agendamentos

from modelos import Agendamento, StatusAgendamento


CODIGO = 459239


@pytest.fixture(autouse=True)
def codigo_sorteado(monkeypatch):
    sorteios = count(CODIGO - 100_000)
    monkeypatch.setattr("consultas.secrets.randbelow", lambda _: next(sorteios))


def cancelar(cliente, horario=DEZ_DA_MANHA, **campos_alterados):
    dados = {"telefone_cliente": "11999999999", "horario_agendamento": horario.isoformat(), "codigo_cancelamento": CODIGO}
    return cliente.post("/tarefas/cancelar", json=dados | campos_alterados)


def test_cancela_somente_o_agendamento_indicado(cliente, sessao, servico_corte):
    duas_da_tarde = DEZ_DA_MANHA.replace(hour=14)
    agendar(cliente, servico_corte)
    sessao.add(Agendamento("Cliente Teste", "11999999999", servico_corte, duas_da_tarde, 100_000))
    sessao.commit()

    resposta = cancelar(cliente)

    assert resposta.status_code == 200
    status_por_horario = {agendamento.horario_agendamento: agendamento.status for agendamento in buscar_agendamentos(sessao)}
    assert status_por_horario == {
        DEZ_DA_MANHA: StatusAgendamento.CANCELADO,
        duas_da_tarde: StatusAgendamento.AGENDADO,
    }


def test_cancelamento_libera_o_horario_para_novo_agendamento(cliente, servico_corte):
    agendar(cliente, servico_corte)
    cancelar(cliente)

    assert agendar(cliente, servico_corte).status_code == 200


@pytest.mark.parametrize(
    "horario_enviado", ["T10:00:00", "T13:00:00Z", "T10:00:45-03:00"], ids=["sem_fuso", "em_utc", "com_segundos"]
)
def test_cancela_com_horario_em_outro_formato(cliente, sessao, servico_corte, horario_enviado):
    agendar(cliente, servico_corte)

    resposta = cancelar(cliente, horario_agendamento=f"{DEZ_DA_MANHA:%Y-%m-%d}{horario_enviado}")

    assert resposta.status_code == 200
    assert buscar_agendamentos(sessao)[0].status == StatusAgendamento.CANCELADO


def test_cancela_com_telefone_escrito_de_outro_jeito(cliente, servico_corte):
    agendar(cliente, servico_corte)

    assert cancelar(cliente, telefone_cliente="(11) 99999-9999").status_code == 200


def test_cancela_agendamento_antigo_com_telefone_formatado_e_horario_quebrado(cliente, sessao, servico_corte):
    horario_quebrado = DEZ_DA_MANHA.replace(hour=13, minute=57)
    # A rota de agendar não aceita mais esses dados, então o registro entra direto no banco.
    sessao.add(Agendamento("Cliente Teste", "(11) 99999-9999", servico_corte, horario_quebrado, CODIGO))
    sessao.commit()

    assert cancelar(cliente, horario_quebrado).status_code == 200


def test_nao_cancela_o_mesmo_agendamento_duas_vezes(cliente, servico_corte):
    agendar(cliente, servico_corte)

    assert cancelar(cliente).status_code == 200
    assert cancelar(cliente).status_code == 404


@pytest.mark.parametrize(
    "campo_diferente",
    [
        {"telefone_cliente": "11888888888"},
        {"horario_agendamento": DEZ_DA_MANHA.replace(hour=11).isoformat()},
        {"codigo_cancelamento": CODIGO + 1},
    ],
    ids=["outro_telefone", "outro_horario", "outro_codigo"],
)
def test_recusa_cancelar_agendamento_inexistente(cliente, sessao, servico_corte, campo_diferente):
    agendar(cliente, servico_corte)

    assert cancelar(cliente, **campo_diferente).status_code == 404
    assert buscar_agendamentos(sessao)[0].status == StatusAgendamento.AGENDADO


def test_recusa_cancelar_agendamento_que_ja_passou(cliente, sessao, servico_corte):
    uma_hora_atras = (datetime.now(FUSO_BRASILIA) - timedelta(hours=1)).replace(second=0, microsecond=0)
    # A rota de agendar não aceita horário passado, então o registro entra direto no banco.
    sessao.add(Agendamento("Cliente Teste", "11999999999", servico_corte, uma_hora_atras, CODIGO))
    sessao.commit()

    resposta = cancelar(cliente, uma_hora_atras)

    assert resposta.status_code == 400
    assert buscar_agendamentos(sessao)[0].status == StatusAgendamento.AGENDADO


def errar_codigo(cliente, vezes, **campos_alterados):
    return [cancelar(cliente, codigo_cancelamento=CODIGO - 1, **campos_alterados).status_code for _ in range(vezes)]


def test_cinco_erros_bloqueiam_o_cancelamento_mesmo_com_o_codigo_certo(cliente, sessao, servico_corte):
    agendar(cliente, servico_corte)

    assert errar_codigo(cliente, 5) == [404] * 5
    resposta = cancelar(cliente)

    assert resposta.status_code == 429
    assert resposta.json()["detail"] == "Muitas tentativas de cancelamento. Tente de novo em 1 hora ou fale com a barbearia."
    assert buscar_agendamentos(sessao)[0].status == StatusAgendamento.AGENDADO


def test_quatro_erros_ainda_permitem_cancelar(cliente, servico_corte):
    agendar(cliente, servico_corte)
    errar_codigo(cliente, 4)

    assert cancelar(cliente).status_code == 200


def test_bloqueio_vale_so_para_o_telefone_que_errou(cliente, servico_corte):
    agendar(cliente, servico_corte)
    agendar(cliente, servico_corte, DEZ_DA_MANHA.replace(hour=14), telefone_cliente="11888888888")
    errar_codigo(cliente, 5, telefone_cliente="11888888888")

    assert cancelar(cliente).status_code == 200


def test_telefone_bloqueado_pode_agendar_mas_continua_sem_cancelar(cliente, servico_corte):
    duas_da_tarde = DEZ_DA_MANHA.replace(hour=14)
    agendar(cliente, servico_corte)
    errar_codigo(cliente, 5)

    resposta = agendar(cliente, servico_corte, duas_da_tarde)

    assert resposta.status_code == 200
    assert cancelar(cliente, duas_da_tarde, codigo_cancelamento=resposta.json()["codigo_cancelamento"]).status_code == 429


def test_bloqueio_acaba_depois_de_uma_hora_e_a_contagem_recomeca(cliente, sessao, servico_corte):
    agendar(cliente, servico_corte)
    errar_codigo(cliente, 5)
    buscar_agendamentos(sessao)[0].ultimo_erro_cancelamento -= timedelta(hours=1)
    sessao.commit()

    assert errar_codigo(cliente, 4) == [404] * 4
    assert cancelar(cliente).status_code == 200


def test_palpites_simultaneos_nao_furam_o_limite(cliente, servico_corte):
    agendar(cliente, servico_corte)

    with ThreadPoolExecutor(max_workers=5) as executor:
        # As consultas abrem as conexões antes; sem isso os pedidos não chegam juntos ao banco.
        list(executor.map(lambda _: cliente.get("/tarefas/servicos"), range(20)))
        respostas = list(executor.map(lambda _: errar_codigo(cliente, 1)[0], range(20)))

    assert sorted(respostas) == [404] * 5 + [429] * 15


@pytest.mark.parametrize(
    "campo_invalido",
    [
        {"telefone_cliente": "1" * 16},
        {"telefone_cliente": "não tenho"},
        {"horario_agendamento": "amanhã"},
        {"codigo_cancelamento": 99_999},
        {"codigo_cancelamento": 1_000_000},
        {"codigo_cancelamento": None},
    ],
    ids=["telefone_longo", "telefone_sem_numeros", "horario_invalido", "codigo_curto", "codigo_longo", "sem_codigo"],
)
def test_recusa_dados_invalidos_no_cancelamento(cliente, campo_invalido):
    assert cancelar(cliente, **campo_invalido).status_code == 422
