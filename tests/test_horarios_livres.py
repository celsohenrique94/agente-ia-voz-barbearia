from datetime import timedelta

import pytest
from auxiliares import DEZ_DA_MANHA, DOMINGO, SABADO, agendar

from modelos import Agendamento, StatusAgendamento
from utilitarios import analisar_intervalos, juntar_em_faixas

TRINTA_MINUTOS = timedelta(minutes=30)


def faixas_do_dia(ocupados):
    horarios_livres = analisar_intervalos(DEZ_DA_MANHA.date(), TRINTA_MINUTOS, ocupados)
    return [[f"{inicio:%H:%M}", f"{fim:%H:%M}"] for inicio, fim in juntar_em_faixas(horarios_livres)]


def test_dia_sem_clientes_vira_uma_faixa_so():
    assert faixas_do_dia([]) == [["09:00", "19:30"]]


def test_cliente_marcado_divide_o_dia_em_duas_faixas():
    assert faixas_do_dia([(DEZ_DA_MANHA, DEZ_DA_MANHA + TRINTA_MINUTOS)]) == [["09:00", "09:30"], ["10:30", "19:30"]]


def test_horario_isolado_comeca_e_termina_nele_mesmo():
    ocupados = [
        (DEZ_DA_MANHA, DEZ_DA_MANHA + TRINTA_MINUTOS),
        (DEZ_DA_MANHA + 2 * TRINTA_MINUTOS, DEZ_DA_MANHA + 3 * TRINTA_MINUTOS),
    ]
    assert faixas_do_dia(ocupados) == [["09:00", "09:30"], ["10:30", "10:30"], ["11:30", "19:30"]]


def test_sem_horarios_livres_nao_cria_faixa():
    assert juntar_em_faixas([]) == []


def verificar(cliente, servico_id, dia=DEZ_DA_MANHA):
    return cliente.get("/tarefas/verificar-disponibilidade", params={"dia": f"{dia:%Y-%m-%d}", "servico_id": servico_id})


def test_rota_desconta_o_horario_do_cliente_marcado(cliente, servico_corte):
    agendar(cliente, servico_corte, DEZ_DA_MANHA)

    resposta = verificar(cliente, servico_corte)

    assert resposta.status_code == 200
    assert resposta.json() == {"faixas": ["09:00 até 09:30", "10:30 até 19:30"]}


def test_rota_ignora_cancelados_e_outros_dias(cliente, sessao, servico_corte):
    agendar(cliente, servico_corte, DEZ_DA_MANHA + timedelta(days=7))
    sessao.add(Agendamento(
        nome_cliente="Cliente Teste",
        telefone_cliente="11999999999",
        servico_id=servico_corte,
        horario_agendamento=DEZ_DA_MANHA,
        codigo_cancelamento=123_456,
        status=StatusAgendamento.CANCELADO,
    ))
    sessao.commit()

    assert verificar(cliente, servico_corte).json() == {"faixas": ["09:00 até 19:30"]}


def test_dia_que_ja_passou_nao_tem_faixas(cliente, servico_corte):
    assert verificar(cliente, servico_corte, DEZ_DA_MANHA - timedelta(days=7)).json() == {"faixas": []}


@pytest.mark.parametrize("dia_fechado", [SABADO, DOMINGO], ids=["sabado", "domingo"])
def test_fim_de_semana_avisa_que_esta_fechado(cliente, servico_corte, dia_fechado):
    resposta = verificar(cliente, servico_corte, dia_fechado)

    assert resposta.status_code == 400
    assert resposta.json() == {"detail": "A barbearia não abre aos sábados e domingos."}


def test_servico_inexistente_recebe_404(cliente, sessao):
    assert verificar(cliente, 999).status_code == 404


def test_recusa_servico_id_que_nao_cabe_no_banco(cliente, sessao):
    assert verificar(cliente, 32_767).status_code == 404
    assert verificar(cliente, 32_768).status_code == 422
