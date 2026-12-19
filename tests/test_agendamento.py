from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

import pytest
from auxiliares import DEZ_DA_MANHA, DOMINGO, FUSO_BRASILIA, SABADO, agendar, buscar_agendamentos

from modelos import Agendamento, StatusAgendamento


def test_agendamento_e_salvo_no_banco(cliente, sessao, servico_corte):
    resposta = agendar(cliente, servico_corte, DEZ_DA_MANHA.replace(second=45))

    assert resposta.status_code == 200
    [agendamento] = buscar_agendamentos(sessao)
    assert resposta.json() == {
        "Mensagem": f"Agendamento realizado com sucesso para {DEZ_DA_MANHA:%d/%m/%Y} 10:00.",
        "codigo_cancelamento": agendamento.codigo_cancelamento,
    }
    assert 100_000 <= agendamento.codigo_cancelamento <= 999_999
    assert agendamento.nome_cliente == "Cliente Teste"
    assert agendamento.telefone_cliente == "11999999999"
    assert agendamento.servico_id == servico_corte
    assert agendamento.horario_agendamento == DEZ_DA_MANHA
    assert agendamento.status == StatusAgendamento.AGENDADO


@pytest.mark.parametrize("horario_enviado", ["T10:00:00", "T13:00:00Z"], ids=["sem_fuso", "em_utc"])
def test_horario_e_convertido_para_o_fuso_de_sao_paulo(cliente, sessao, servico_corte, horario_enviado):
    resposta = agendar(cliente, servico_corte, horario_agendamento=f"{DEZ_DA_MANHA:%Y-%m-%d}{horario_enviado}")

    assert resposta.status_code == 200
    assert "10:00" in resposta.json()["Mensagem"]
    assert buscar_agendamentos(sessao)[0].horario_agendamento == DEZ_DA_MANHA


@pytest.mark.parametrize("diferenca_minutos", [-20, 0, 20])
def test_recusa_horario_que_se_sobrepoe_a_outro(cliente, sessao, servico_corte, diferenca_minutos):
    agendar(cliente, servico_corte)

    resposta = agendar(cliente, servico_corte, DEZ_DA_MANHA + timedelta(minutes=diferenca_minutos))

    assert resposta.status_code == 409
    assert len(buscar_agendamentos(sessao)) == 1


@pytest.mark.parametrize("diferenca_minutos", [-30, 30])
def test_aceita_horario_colado_em_outro(cliente, servico_corte, diferenca_minutos):
    agendar(cliente, servico_corte)

    resposta = agendar(cliente, servico_corte, DEZ_DA_MANHA + timedelta(minutes=diferenca_minutos))

    assert resposta.status_code == 200


def test_agendamento_cancelado_libera_o_horario(cliente, sessao, servico_corte):
    agendar(cliente, servico_corte)
    buscar_agendamentos(sessao)[0].status = StatusAgendamento.CANCELADO
    sessao.commit()

    assert agendar(cliente, servico_corte).status_code == 200


@pytest.mark.parametrize(
    "status, horario, codigo_esperado",
    [
        (StatusAgendamento.AGENDADO, DEZ_DA_MANHA, 100_002),
        (StatusAgendamento.CANCELADO, DEZ_DA_MANHA, 100_001),
        (StatusAgendamento.AGENDADO, DEZ_DA_MANHA - timedelta(days=7), 100_001),
    ],
    ids=["em_uso_sorteia_outro", "cancelado_reaproveita", "passado_reaproveita"],
)
def test_codigo_so_e_reaproveitado_quando_fica_livre(cliente, sessao, servico_corte, monkeypatch, status, horario, codigo_esperado):
    sessao.add(Agendamento("Outro Cliente", "11888888888", servico_corte, horario, 100_001, status))
    sessao.commit()
    sorteios = iter([1, 2])
    monkeypatch.setattr("consultas.secrets.randbelow", lambda _: next(sorteios))

    resposta = agendar(cliente, servico_corte, DEZ_DA_MANHA.replace(hour=14))

    assert resposta.json()["codigo_cancelamento"] == codigo_esperado


def test_pedidos_simultaneos_geram_um_unico_agendamento(cliente, sessao, servico_corte):
    with ThreadPoolExecutor(max_workers=5) as executor:
        # As consultas abrem as conexões antes; sem isso os pedidos não chegam juntos ao banco.
        list(executor.map(lambda _: cliente.get("/tarefas/servicos"), range(20)))
        respostas = list(executor.map(lambda _: agendar(cliente, servico_corte), range(5)))

    assert sorted(resposta.status_code for resposta in respostas) == [200, 409, 409, 409, 409]
    assert len(buscar_agendamentos(sessao)) == 1


def test_recusa_horario_que_ja_passou(cliente, sessao, servico_corte):
    resposta = agendar(cliente, servico_corte, datetime.now(FUSO_BRASILIA) - timedelta(minutes=1))

    assert resposta.status_code == 400
    assert buscar_agendamentos(sessao) == []


@pytest.mark.parametrize("hora, minuto", [(9, 0), (19, 30)], ids=["na_abertura", "termina_no_fechamento"])
def test_aceita_horario_no_limite_do_expediente(cliente, servico_corte, hora, minuto):
    assert agendar(cliente, servico_corte, DEZ_DA_MANHA.replace(hour=hora, minute=minuto)).status_code == 200


@pytest.mark.parametrize(
    "hora, minuto",
    [(8, 50), (19, 40), (20, 0), (23, 50)],
    ids=["antes_de_abrir", "termina_depois_de_fechar", "comeca_no_fechamento", "vira_o_dia"],
)
def test_recusa_horario_fora_do_expediente(cliente, sessao, servico_corte, hora, minuto):
    resposta = agendar(cliente, servico_corte, DEZ_DA_MANHA.replace(hour=hora, minute=minuto))

    assert resposta.status_code == 400
    assert resposta.json()["detail"] == "O serviço precisa começar e terminar entre 9:00 e 20:00."
    assert buscar_agendamentos(sessao) == []


@pytest.mark.parametrize("minuto", [5, 57])
def test_recusa_horario_quebrado(cliente, sessao, servico_corte, minuto):
    resposta = agendar(cliente, servico_corte, DEZ_DA_MANHA.replace(minute=minuto))

    assert resposta.status_code == 400
    assert "de 10 em 10 minutos" in resposta.json()["detail"]
    assert buscar_agendamentos(sessao) == []


@pytest.mark.parametrize("dia_fechado", [SABADO, DOMINGO], ids=["sabado", "domingo"])
def test_recusa_agendamento_no_fim_de_semana(cliente, sessao, servico_corte, dia_fechado):
    resposta = agendar(cliente, servico_corte, dia_fechado)

    assert resposta.status_code == 400
    assert resposta.json() == {"detail": "A barbearia não abre aos sábados e domingos."}
    assert buscar_agendamentos(sessao) == []


def test_recusa_servico_inexistente(cliente, sessao):
    assert agendar(cliente, servico_id=999).status_code == 404


def test_recusa_servico_id_que_nao_cabe_no_banco(cliente, sessao):
    assert agendar(cliente, servico_id=32_767).status_code == 404
    assert agendar(cliente, servico_id=32_768).status_code == 422


@pytest.mark.parametrize(
    "campo_invalido",
    [
        {"nome_cliente": "a" * 101},
        {"telefone_cliente": "1" * 16},
        {"telefone_cliente": "99999-9999"},
        {"telefone_cliente": "não tenho"},
        {"horario_agendamento": "amanhã"},
    ],
    ids=["nome_longo", "telefone_longo", "telefone_sem_ddd", "telefone_sem_numeros", "horario_invalido"],
)
def test_recusa_dados_invalidos(cliente, sessao, servico_corte, campo_invalido):
    assert agendar(cliente, servico_corte, **campo_invalido).status_code == 422
    assert buscar_agendamentos(sessao) == []


def test_aceita_nome_no_tamanho_maximo(cliente, servico_corte):
    assert agendar(cliente, servico_corte, nome_cliente="a" * 100).status_code == 200


@pytest.mark.parametrize(
    "telefone_enviado, telefone_salvo",
    [("(11) 99999-9999", "11999999999"), ("11 3333-4444", "1133334444")],
    ids=["celular", "fixo"],
)
def test_telefone_e_salvo_so_com_numeros(cliente, sessao, servico_corte, telefone_enviado, telefone_salvo):
    assert agendar(cliente, servico_corte, telefone_cliente=telefone_enviado).status_code == 200
    assert buscar_agendamentos(sessao)[0].telefone_cliente == telefone_salvo
