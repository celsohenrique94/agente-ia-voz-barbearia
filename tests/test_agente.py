from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread

import httpx2
import pytest
from auxiliares import DEZ_DA_MANHA, FUSO_BRASILIA, agendar
from google import genai
from google.genai._gaos.types.interactions.interaction import Interaction
from google.genai._interactions_errors import APIError, APITimeoutError
from sqlalchemy import select

from agente import conversa
from agente.gemini import OPCOES_HTTP
from agente.limites import (
    AVISO_CONVERSA_LONGA,
    AVISO_LIMITE_DO_DIA,
    AVISO_PEDIDO_NAO_CONCLUIDO,
    MAXIMO_IDAS_POR_DIA,
    MAXIMO_IDAS_POR_MENSAGEM,
    MAXIMO_MENSAGENS_POR_CONVERSA,
)
from modelos import Conversacao, FuncaoMensagem, Mensagem


USO = {"total_input_tokens": 1200, "total_output_tokens": 40}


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
    passo = {"type": "model_output", "content": [{"type": "text", "text": texto}]}
    return Interaction.model_validate({"id": id_resposta, "status": "completed", "output_text": texto, "steps": [passo], "usage": USO})


def pedir_ferramenta(id_resposta, nome, **argumentos):
    passo = {"type": "function_call", "id": f"chamada-{id_resposta}", "name": nome, "arguments": argumentos}
    return Interaction.model_validate({"id": id_resposta, "status": "requires_action", "steps": [passo], "usage": USO})


@pytest.fixture
def simular_gemini(sessao, monkeypatch, caplog):
    def simular(*respostas):
        gemini = GeminiSimulado(*respostas)
        monkeypatch.setattr("agente.gemini.cliente_gemini", gemini)
        return gemini

    yield simular

    # A falha ao gravar não chega ao cliente, então sem isto os testes passariam com a gravação quebrada
    assert "Não foi possível gravar a conversa" not in [registro.getMessage() for registro in caplog.get_records("call")]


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


def test_falha_do_gemini_vira_aviso_de_indisponivel(cliente, simular_gemini, caplog):
    simular_gemini(APITimeoutError(request=None))

    resposta = enviar(cliente)

    assert resposta.status_code == 503
    assert "indisponível" in resposta.json()["detail"]
    assert "O Gemini falhou: APITimeoutError" in caplog.text


@pytest.mark.parametrize(("codigo_erro", "chamadas_esperadas"), [(503, 2), (429, 1)], ids=["gemini_fora_do_ar", "limite_de_pedidos"])
def test_so_repete_a_chamada_quando_a_falha_e_do_gemini(codigo_erro, chamadas_esperadas):
    chamadas = []

    class GeminiComFalha(BaseHTTPRequestHandler):
        def do_POST(self):
            chamadas.append(self.path)
            self.rfile.read(int(self.headers["Content-Length"]))
            self.send_response(codigo_erro)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, *argumentos):
            pass

    with HTTPServer(("127.0.0.1", 0), GeminiComFalha) as servidor:
        Thread(target=servidor.serve_forever, daemon=True).start()
        endereco = f"http://127.0.0.1:{servidor.server_port}"
        cliente_gemini = genai.Client(api_key="chave-de-teste", http_options=OPCOES_HTTP | {"base_url": endereco})
        with pytest.raises(APIError):
            cliente_gemini.interactions.create(model="gemini-helium", input="Oi")
        servidor.shutdown()

    assert len(chamadas) == chamadas_esperadas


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


def buscar_gravacao(sessao):
    """O último id de cada conversa e as mensagens gravadas, na ordem."""
    mensagens = sessao.scalars(select(Mensagem).order_by(Mensagem.id)).all()
    return sessao.scalars(select(Conversacao.ultima_interacao_id)).all(), mensagens


def test_chat_grava_tudo_na_mesma_conversa(cliente, sessao, simular_gemini, monkeypatch):
    monkeypatch.setitem(conversa.FERRAMENTAS, "exibir_servicos_disponiveis", lambda: "corte")
    simular_gemini(
        pedir_ferramenta("r1", "exibir_servicos_disponiveis"),
        responder_texto("r2", "Temos corte."),
        responder_texto("r3", "Para qual dia?"),
    )

    primeira = enviar(cliente, "Quais serviços?")
    enviar(cliente, "Quero um corte", primeira.json()["conversa_id"])

    ultimos_ids, mensagens = buscar_gravacao(sessao)
    assert ultimos_ids == ["r3"]
    assert [mensagem.funcao.value for mensagem in mensagens] == [
        "usuario", "assistente", "ferramenta", "assistente", "usuario", "assistente",
    ]
    assert mensagens[0].conteudo == [{"type": "text", "text": "Quais serviços?"}]
    assert mensagens[2].conteudo[0]["result"] == "corte"
    assert mensagens[3].tokens_entrada == 1200
    assert mensagens[3].tempo_resposta_ms >= 0


def test_mensagem_sem_resposta_do_gemini_tambem_e_gravada(cliente, sessao, simular_gemini):
    simular_gemini(responder_texto("r1", "Olá!"), APITimeoutError(request=None), responder_texto("r2", "Voltei!"))

    enviar(cliente, "Oi")
    assert enviar(cliente, "Tem horário?", "r1").status_code == 503
    enviar(cliente, "E agora?", "r1")

    ultimos_ids, mensagens = buscar_gravacao(sessao)
    assert ultimos_ids == ["r2"]
    assert [mensagem.funcao.value for mensagem in mensagens] == ["usuario", "assistente", "usuario", "usuario", "assistente"]


def test_cliente_recebe_a_resposta_mesmo_se_a_gravacao_falhar(cliente, simular_gemini, monkeypatch, caplog):
    simular_gemini(responder_texto("r1", "Olá!"))
    monkeypatch.setattr("agente.registro.banco", "banco quebrado")

    resposta = enviar(cliente)

    assert resposta.json() == {"conversa_id": "r1", "resposta": "Olá!"}
    assert "Não foi possível gravar a conversa" in caplog.text
    caplog.clear()


def criar_conversa(sessao, funcao, quantidade, criado_em=None):
    """Grava uma conversa com o id r1 e a quantidade de mensagens pedida."""
    conversa_gravada = Conversacao(datetime.now(FUSO_BRASILIA), ultima_interacao_id="r1")
    sessao.add(conversa_gravada)
    sessao.flush()
    mensagens = [Mensagem(conversa_gravada.id, funcao, []) for _ in range(quantidade)]
    for mensagem in mensagens:
        mensagem.criado_em = criado_em
    sessao.add_all(mensagens)
    sessao.commit()


def test_limite_do_dia_responde_sem_chamar_o_gemini(cliente, sessao, simular_gemini):
    gemini = simular_gemini()
    criar_conversa(sessao, FuncaoMensagem.ASSISTENTE, MAXIMO_IDAS_POR_DIA, datetime.now(FUSO_BRASILIA))

    resposta = enviar(cliente, "Oi", "r1")

    assert resposta.json() == {"conversa_id": "r1", "resposta": AVISO_LIMITE_DO_DIA}
    assert gemini.pedidos == []


@pytest.mark.parametrize(("quantidade", "dias_atras"), [(MAXIMO_IDAS_POR_DIA - 1, 0), (MAXIMO_IDAS_POR_DIA, 1)], ids=["falta_uma", "foi_ontem"])
def test_atende_enquanto_o_limite_do_dia_nao_chega(cliente, sessao, simular_gemini, quantidade, dias_atras):
    simular_gemini(responder_texto("r2", "Olá!"))
    meia_noite = datetime.now(FUSO_BRASILIA).replace(hour=0, minute=0, second=0, microsecond=0)
    criado_em = meia_noite - timedelta(minutes=1) if dias_atras else datetime.now(FUSO_BRASILIA)
    criar_conversa(sessao, FuncaoMensagem.ASSISTENTE, quantidade, criado_em)

    assert enviar(cliente).json()["resposta"] == "Olá!"


def test_conversa_longa_recomeca_do_zero(cliente, sessao, simular_gemini):
    gemini = simular_gemini(responder_texto("r2", "Olá!"), responder_texto("r3", "Claro!"))
    criar_conversa(sessao, FuncaoMensagem.USUARIO, MAXIMO_MENSAGENS_POR_CONVERSA - 1, datetime.now(FUSO_BRASILIA))

    ultima_permitida = enviar(cliente, "Oi", "r1").json()
    recusada = enviar(cliente, "Mais uma", ultima_permitida["conversa_id"]).json()
    recomeco = enviar(cliente, "Quero um corte", recusada["conversa_id"]).json()

    assert ultima_permitida["resposta"] == "Olá!"
    assert recusada == {"conversa_id": None, "resposta": AVISO_CONVERSA_LONGA}
    assert recomeco["resposta"] == "Claro!"
    assert [pedido["previous_interaction_id"] for pedido in gemini.pedidos] == ["r1", None]


def test_agente_que_nao_para_de_pedir_ferramentas_e_interrompido(cliente, simular_gemini, monkeypatch):
    monkeypatch.setitem(conversa.FERRAMENTAS, "exibir_servicos_disponiveis", lambda: "corte")
    gemini = simular_gemini(*[pedir_ferramenta(f"r{numero}", "exibir_servicos_disponiveis") for numero in range(20)])

    resposta = enviar(cliente)

    assert resposta.json() == {"conversa_id": None, "resposta": AVISO_PEDIDO_NAO_CONCLUIDO}
    assert len(gemini.pedidos) == MAXIMO_IDAS_POR_MENSAGEM


def test_agente_interrompido_ainda_entrega_o_codigo_do_agendamento(cliente, simular_gemini, monkeypatch):
    monkeypatch.setitem(conversa.FERRAMENTAS, "exibir_servicos_disponiveis", lambda: "corte")
    monkeypatch.setitem(conversa.FERRAMENTAS, "agendar_horario", lambda: '{"Mensagem": "Agendado.", "codigo_cancelamento": 459239}')
    consultas = [pedir_ferramenta(f"r{numero}", "exibir_servicos_disponiveis") for numero in range(1, MAXIMO_IDAS_POR_MENSAGEM)]
    simular_gemini(*consultas, pedir_ferramenta("r99", "agendar_horario"))

    assert "459239" in enviar(cliente).json()["resposta"]


@pytest.mark.parametrize("mensagem", ["", "a" * 501], ids=["vazia", "longa_demais"])
def test_recusa_mensagem_invalida_sem_chamar_o_gemini(cliente, simular_gemini, mensagem):
    gemini = simular_gemini()

    assert enviar(cliente, mensagem).status_code == 422
    assert gemini.pedidos == []


def test_ferramentas_descritas_sao_as_que_existem(cliente, simular_gemini):
    gemini = simular_gemini(responder_texto("r1", "Olá!"))
    enviar(cliente)

    assert {ferramenta["name"] for ferramenta in gemini.pedidos[0]["tools"]} == set(conversa.FERRAMENTAS)
