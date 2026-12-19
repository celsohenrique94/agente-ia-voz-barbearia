from types import SimpleNamespace

import httpx2
import pytest
from auxiliares import DEZ_DA_MANHA, agendar
from google.genai._interactions_errors import APITimeoutError

from agente import conversa


class GeminiSimulado:
    """Devolve as respostas combinadas, na ordem, e guarda o que recebeu."""

    def __init__(self, *respostas):
        self.interactions = self
        self.respostas = list(respostas)
        self.pedidos = []

    def create(self, **pedido):
        self.pedidos.append(pedido)
        resposta = self.respostas.pop(0)
        if isinstance(resposta, Exception):
            raise resposta
        return resposta


def responder_texto(id_resposta, texto):
    return SimpleNamespace(id=id_resposta, output_text=texto, steps=[SimpleNamespace(type="model_output")])


def pedir_ferramenta(id_resposta, nome, **argumentos):
    passo = SimpleNamespace(type="function_call", id=f"chamada-{id_resposta}", name=nome, arguments=argumentos)
    return SimpleNamespace(id=id_resposta, output_text="", steps=[passo])


@pytest.fixture
def simular_gemini(monkeypatch):
    def simular(*respostas):
        gemini = GeminiSimulado(*respostas)
        monkeypatch.setattr("agente.gemini.cliente_gemini", gemini)
        return gemini

    return simular


def enviar(cliente, mensagem="Oi", conversa_id=None):
    return cliente.post("/agente/mensagem", json={"conversa_id": conversa_id, "mensagem": mensagem})


def test_responde_e_continua_a_mesma_conversa(cliente, simular_gemini):
    gemini = simular_gemini(responder_texto("r1", "Olá!"), responder_texto("r2", "Para qual dia?"))

    primeira = enviar(cliente)
    segunda = enviar(cliente, "Quero um corte", primeira.json()["conversa_id"])

    assert primeira.json() == {"conversa_id": "r1", "resposta": "Olá!"}
    assert segunda.json() == {"conversa_id": "r2", "resposta": "Para qual dia?"}
    assert [pedido["previous_interaction_id"] for pedido in gemini.pedidos] == [None, "r1"]


def test_executa_ferramentas_em_sequencia_ate_a_resposta_final(cliente, simular_gemini, monkeypatch):
    monkeypatch.setitem(conversa.FERRAMENTAS, "exibir_servicos_disponiveis", lambda: "corte")
    monkeypatch.setitem(conversa.FERRAMENTAS, "consultar_agendamento", lambda **dados: f"código {dados['codigo_cancelamento']}")
    gemini = simular_gemini(
        pedir_ferramenta("r1", "exibir_servicos_disponiveis"),
        pedir_ferramenta("r2", "consultar_agendamento", telefone_cliente="11999999999", codigo_cancelamento=459239),
        responder_texto("r3", "Pronto!"),
    )

    assert enviar(cliente).json() == {"conversa_id": "r3", "resposta": "Pronto!"}
    assert [pedido["previous_interaction_id"] for pedido in gemini.pedidos] == [None, "r1", "r2"]
    assert [pedido["input"][0]["result"] for pedido in gemini.pedidos[1:]] == ["corte", "código 459239"]


def test_agente_recebe_os_horarios_livres_da_api(cliente, servico_corte, simular_gemini, monkeypatch):
    monkeypatch.setattr("agente.funcoes.httpx2.get", cliente.get)
    agendar(cliente, servico_corte, DEZ_DA_MANHA)
    gemini = simular_gemini(
        pedir_ferramenta("r1", "verificar_disponibilidade", dia=f"{DEZ_DA_MANHA:%Y-%m-%d}", servico_id=servico_corte),
        responder_texto("r2", "Tenho das 9:00 às 9:30 e a partir das 10:30."),
    )

    assert enviar(cliente).status_code == 200
    assert gemini.pedidos[1]["input"][0]["result"] == '{"faixas":["09:00 até 09:30","10:30 até 19:30"]}'


@pytest.mark.parametrize("falha", [httpx2.ConnectError("desligada"), httpx2.ReadTimeout("demorou")], ids=["desligada", "demorou"])
def test_agente_fica_sabendo_quando_a_api_nao_responde(cliente, simular_gemini, monkeypatch, falha):
    def chamar_api_sem_resposta():
        raise falha

    monkeypatch.setitem(conversa.FERRAMENTAS, "exibir_servicos_disponiveis", chamar_api_sem_resposta)
    gemini = simular_gemini(pedir_ferramenta("r1", "exibir_servicos_disponiveis"), responder_texto("r2", "Estamos sem sistema."))

    resposta = enviar(cliente)

    assert resposta.status_code == 200
    assert resposta.json()["resposta"] == "Estamos sem sistema."
    assert "não respondeu" in gemini.pedidos[1]["input"][0]["result"]


def test_falha_do_gemini_vira_aviso_de_indisponivel(cliente, simular_gemini):
    simular_gemini(APITimeoutError(request=None))

    resposta = enviar(cliente)

    assert resposta.status_code == 503
    assert "indisponível" in resposta.json()["detail"]


def test_cliente_recebe_o_codigo_mesmo_se_o_gemini_falhar_depois_de_agendar(cliente, servico_corte, simular_gemini, monkeypatch):
    resposta_da_api = agendar(cliente, servico_corte)
    monkeypatch.setitem(conversa.FERRAMENTAS, "agendar_horario", lambda: resposta_da_api.text)
    simular_gemini(pedir_ferramenta("r2", "agendar_horario"), APITimeoutError(request=None))

    resposta = enviar(cliente, "Sim, pode agendar", "r1")

    assert resposta.status_code == 200
    assert resposta.json() == {
        # Volta o id de antes: a resposta r2 ficou esperando um resultado que o Gemini nunca recebeu
        "conversa_id": "r1",
        "resposta": f"Agendamento realizado com sucesso para {DEZ_DA_MANHA:%d/%m/%Y} 10:00. "
        f"Seu código de cancelamento é {resposta_da_api.json()['codigo_cancelamento']}. Guarde esse número.",
    }


def test_cancelamento_e_avisado_mesmo_se_o_gemini_falhar_mais_adiante(cliente, servico_corte, simular_gemini, monkeypatch):
    resposta_da_api = cliente.post("/tarefas/cancelar", json={
        "telefone_cliente": "11999999999",
        "horario_agendamento": DEZ_DA_MANHA.isoformat(),
        "codigo_cancelamento": agendar(cliente, servico_corte).json()["codigo_cancelamento"],
    })
    monkeypatch.setitem(conversa.FERRAMENTAS, "cancelar_agendamento", lambda: resposta_da_api.text)
    monkeypatch.setitem(conversa.FERRAMENTAS, "exibir_servicos_disponiveis", lambda: '{"Servicos": []}')
    simular_gemini(
        pedir_ferramenta("r1", "cancelar_agendamento"),
        pedir_ferramenta("r2", "exibir_servicos_disponiveis"),
        APITimeoutError(request=None),
    )

    resposta = enviar(cliente)

    assert resposta.status_code == 200
    assert resposta.json() == {"conversa_id": None, "resposta": "Agendamento cancelado com sucesso."}


@pytest.mark.parametrize(
    "resultado",
    ['{"Servicos": []}', '{"detail": "O horário selecionado não está disponível."}', conversa.API_SEM_RESPOSTA],
    ids=["so_consultou", "api_recusou", "api_sem_resposta"],
)
def test_nao_anuncia_sucesso_se_nada_foi_concluido(cliente, simular_gemini, monkeypatch, resultado):
    monkeypatch.setitem(conversa.FERRAMENTAS, "agendar_horario", lambda: resultado)
    simular_gemini(pedir_ferramenta("r1", "agendar_horario"), APITimeoutError(request=None))

    assert enviar(cliente).status_code == 503


@pytest.mark.parametrize("mensagem", ["", "a" * 501], ids=["vazia", "longa_demais"])
def test_recusa_mensagem_invalida_sem_chamar_o_gemini(cliente, simular_gemini, mensagem):
    gemini = simular_gemini()

    assert enviar(cliente, mensagem).status_code == 422
    assert gemini.pedidos == []


def test_ferramentas_descritas_sao_as_que_existem(cliente, simular_gemini):
    gemini = simular_gemini(responder_texto("r1", "Olá!"))
    enviar(cliente)

    assert {ferramenta["name"] for ferramenta in gemini.pedidos[0]["tools"]} == set(conversa.FERRAMENTAS)
