import base64
import json
from threading import Event, Thread

import httpx2
import pytest
from auxiliares import DEZ_DA_MANHA, buscar_agendamentos
from fastapi import WebSocketDisconnect
from google import genai
from websockets.exceptions import ConnectionClosed
from websockets.sync.server import serve

from agente import voz

SEGUNDOS_DE_ESPERA = 5


class GeminiFalso:
    """Servidor WebSocket de verdade, para a biblioteca do Google ser testada junto. O roteiro diz o que ele faz na ligação."""

    def __init__(self, roteiro):
        self.roteiro = roteiro
        self.desligou = Event()

    def atender(self, conexao):
        self.conexao = conexao
        self.configuracao = json.loads(conexao.recv(SEGUNDOS_DE_ESPERA))["setup"]
        self.enviar({"setupComplete": {}})
        try:
            self.roteiro(self)
        except ConnectionClosed:
            pass
        finally:
            self.desligou.set()

    def enviar(self, mensagem):
        self.conexao.send(json.dumps(mensagem))

    def falar(self, som, texto):
        parte = {"inlineData": {"mimeType": "audio/pcm;rate=24000", "data": base64.b64encode(som).decode()}}
        self.enviar({"serverContent": {"modelTurn": {"parts": [parte]}, "outputTranscription": {"text": texto}}})

    def terminar_resposta(self):
        self.enviar({"serverContent": {"turnComplete": True}})

    def pedir(self, *pedidos):
        self.enviar({"toolCall": {"functionCalls": [{"id": f"p{i}", "name": nome, "args": dados} for i, (nome, dados) in enumerate(pedidos, 1)]}})

    def ouvir(self):
        audio = json.loads(self.conexao.recv(SEGUNDOS_DE_ESPERA))["realtime_input"]["audio"]
        return base64.urlsafe_b64decode(audio["data"]), audio["mime_type"]

    def receber_resultados(self):
        respostas = json.loads(self.conexao.recv(SEGUNDOS_DE_ESPERA))["tool_response"]["functionResponses"]
        return [(resposta["id"], resposta["response"]["result"]) for resposta in respostas]

    def esperar_desligar(self):
        while True:
            self.conexao.recv(SEGUNDOS_DE_ESPERA)


@pytest.fixture
def simular_gemini(monkeypatch):
    servidores = []

    def simular(roteiro):
        gemini = GeminiFalso(roteiro)
        servidor = serve(gemini.atender, "127.0.0.1", 0)
        Thread(target=servidor.serve_forever, daemon=True).start()
        servidores.append(servidor)

        cliente_falso = genai.Client(api_key="chave-de-teste", http_options={"api_version": "v1beta"})
        # A biblioteca só aceita endereço seguro (wss), e o servidor do teste é local e sem certificado
        porta = servidor.socket.getsockname()[1]
        monkeypatch.setattr(cliente_falso._api_client, "_websocket_base_url", lambda *_: f"ws://127.0.0.1:{porta}")
        monkeypatch.setattr(cliente_falso._api_client, "_websocket_ssl_ctx", {})
        monkeypatch.setattr(voz, "cliente_voz", cliente_falso)
        return gemini

    yield simular
    for servidor in servidores:
        servidor.shutdown()


def ligar(cliente):
    return cliente.websocket_connect("/agente/voz")


def test_leva_o_som_nos_dois_sentidos_por_varias_respostas(cliente, simular_gemini):
    ouvidos = []

    def conversar(gemini):
        for numero in (b"1", b"2"):
            ouvidos.append(gemini.ouvir())
            gemini.enviar({"serverContent": {"inputTranscription": {"text": "Oi"}}})
            gemini.falar(b"som" + numero, "Olá!")
            gemini.terminar_resposta()
        gemini.esperar_desligar()

    gemini = simular_gemini(conversar)

    with ligar(cliente) as pagina:
        for numero in (b"1", b"2"):
            pagina.send_bytes(b"fala" + numero)
            assert pagina.receive_json() == {"tipo": "cliente", "texto": "Oi"}
            assert pagina.receive_json() == {"tipo": "agente", "texto": "Olá!"}
            assert pagina.receive_bytes() == b"som" + numero

    assert ouvidos == [(b"fala1", "audio/pcm;rate=16000"), (b"fala2", "audio/pcm;rate=16000")]
    declaracoes = gemini.configuracao["tools"][0]["functionDeclarations"]
    assert len(declaracoes) == 5
    assert {declaracao["behavior"] for declaracao in declaracoes} == {"BLOCKING"}


def test_agenda_pela_ligacao_e_mostra_o_codigo_na_pagina(cliente, sessao, servico_corte, simular_gemini, monkeypatch):
    monkeypatch.setattr("agente.funcoes.httpx2.post", cliente.post)
    recebidos = []

    def conversar(gemini):
        gemini.pedir(("agendar_horario", {
            "nome_cliente": "João Teste",
            "telefone_cliente": "11999999999",
            "servico_id": servico_corte,
            "horario_agendamento": f"{DEZ_DA_MANHA:%Y-%m-%dT%H:%M}",
        }))
        recebidos.extend(gemini.receber_resultados())
        gemini.falar(b"som", "Agendado!")
        gemini.esperar_desligar()

    simular_gemini(conversar)

    with ligar(cliente) as pagina:
        aviso = pagina.receive_json()
        assert pagina.receive_json() == {"tipo": "agente", "texto": "Agendado!"}

    [agendamento] = buscar_agendamentos(sessao)
    assert aviso["tipo"] == "acao"
    assert str(agendamento.codigo_cancelamento) in aviso["texto"]
    assert recebidos[0][0] == "p1"
    assert str(agendamento.codigo_cancelamento) in recebidos[0][1]


def test_som_continua_passando_enquanto_a_ferramenta_espera_a_api(cliente, simular_gemini, monkeypatch):
    liberar_api = Event()
    acontecimentos = []

    def consultar_devagar():
        assert liberar_api.wait(SEGUNDOS_DE_ESPERA)
        return "corte"

    def conversar(gemini):
        gemini.pedir(("exibir_servicos_disponiveis", {}))
        acontecimentos.append(gemini.ouvir()[0])
        gemini.falar(b"som", "Um momento")
        acontecimentos.append(gemini.receber_resultados())
        gemini.falar(b"som", "Temos corte")
        gemini.esperar_desligar()

    monkeypatch.setitem(voz.FERRAMENTAS, "exibir_servicos_disponiveis", consultar_devagar)
    simular_gemini(conversar)

    with ligar(cliente) as pagina:
        pagina.send_bytes(b"alo")
        assert pagina.receive_json()["texto"] == "Um momento"
        assert pagina.receive_bytes() == b"som"
        liberar_api.set()
        assert pagina.receive_json()["texto"] == "Temos corte"

    assert acontecimentos == [b"alo", [("p1", "corte")]]


def test_pedidos_juntos_rodam_na_ordem_e_uma_falha_nao_derruba_a_ligacao(cliente, simular_gemini, monkeypatch):
    ordem = []
    recebidos = []

    def agendar(**_):
        ordem.append("agendar")
        raise httpx2.ReadTimeout("demorou")

    def cancelar(**_):
        ordem.append("cancelar")
        return '{"detail": "Agendamento não encontrado."}'

    def conversar(gemini):
        gemini.pedir(("agendar_horario", {}), ("cancelar_agendamento", {}), ("ferramenta_inventada", {}))
        recebidos.extend(gemini.receber_resultados())
        gemini.falar(b"som", "Estamos sem sistema")
        gemini.esperar_desligar()

    monkeypatch.setitem(voz.FERRAMENTAS, "agendar_horario", agendar)
    monkeypatch.setitem(voz.FERRAMENTAS, "cancelar_agendamento", cancelar)
    simular_gemini(conversar)

    with ligar(cliente) as pagina:
        assert pagina.receive_json() == {"tipo": "agente", "texto": "Estamos sem sistema"}

    assert ordem == ["agendar", "cancelar"]
    assert recebidos == [
        ("p1", voz.API_SEM_RESPOSTA),
        ("p2", '{"detail": "Agendamento não encontrado."}'),
        ("p3", voz.API_SEM_RESPOSTA),
    ]


def test_interrupcao_avisa_a_pagina_e_nao_perde_o_codigo(cliente, simular_gemini, monkeypatch):
    cliente_interrompeu = Event()
    depois_da_interrupcao = []

    def agendar_devagar():
        assert cliente_interrompeu.wait(SEGUNDOS_DE_ESPERA)
        return '{"Mensagem": "Agendado.", "codigo_cancelamento": 459239}'

    def conversar(gemini):
        gemini.pedir(("agendar_horario", {}))
        gemini.enviar({"toolCallCancellation": {"ids": ["p1"]}})
        gemini.enviar({"serverContent": {"interrupted": True}})
        depois_da_interrupcao.append(gemini.ouvir()[0])
        gemini.falar(b"som", "Pode falar")
        gemini.esperar_desligar()

    monkeypatch.setitem(voz.FERRAMENTAS, "agendar_horario", agendar_devagar)
    simular_gemini(conversar)

    with ligar(cliente) as pagina:
        assert pagina.receive_json() == {"tipo": "interrompido"}
        cliente_interrompeu.set()
        assert pagina.receive_json() == {"tipo": "acao", "texto": "Agendado. Seu código de cancelamento é 459239. Guarde esse número."}
        pagina.send_bytes(b"espera")
        assert pagina.receive_json()["texto"] == "Pode falar"

    # O Gemini cancelou o pedido: a próxima coisa que ele recebe é a fala, e não o resultado
    assert depois_da_interrupcao == [b"espera"]


def test_desliga_o_gemini_quando_o_cliente_sai(cliente, simular_gemini):
    def conversar(gemini):
        gemini.falar(b"som", "Olá!")
        gemini.esperar_desligar()

    gemini = simular_gemini(conversar)

    with ligar(cliente) as pagina:
        assert pagina.receive_json()["texto"] == "Olá!"
        pagina.close()
        # Dentro do with: ao sair dele, o cliente de testes cancela a rota à força e esconderia uma ligação esquecida
        assert gemini.desligou.wait(SEGUNDOS_DE_ESPERA - 1)


def test_queda_do_gemini_entrega_o_codigo_avisa_e_encerra(cliente, simular_gemini, monkeypatch, caplog):
    gemini_caiu = Event()

    def agendar_devagar():
        assert gemini_caiu.wait(SEGUNDOS_DE_ESPERA)
        return '{"Mensagem": "Agendado.", "codigo_cancelamento": 459239}'

    def conversar(gemini):
        gemini.pedir(("agendar_horario", {}))
        gemini.conexao.close(1011, "sobrecarregado")
        gemini_caiu.set()

    monkeypatch.setitem(voz.FERRAMENTAS, "agendar_horario", agendar_devagar)
    simular_gemini(conversar)

    with ligar(cliente) as pagina:
        assert "459239" in pagina.receive_json()["texto"]
        assert pagina.receive_json()["tipo"] == "erro"
        with pytest.raises(WebSocketDisconnect) as encerramento:
            pagina.receive_json()

    assert encerramento.value.code == 1011
    assert "A ligação com o Gemini falhou: APIError" in caplog.text


def test_avisa_quando_o_gemini_nao_atende(cliente, monkeypatch):
    def recusar(**_):
        raise ConnectionRefusedError("sem internet")

    monkeypatch.setattr(voz.cliente_voz.aio.live, "connect", recusar)

    with ligar(cliente) as pagina:
        aviso = pagina.receive_json()

    assert aviso["tipo"] == "erro"
    assert "indisponível" in aviso["texto"]
