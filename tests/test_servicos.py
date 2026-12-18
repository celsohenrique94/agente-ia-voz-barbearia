def test_lista_os_servicos_do_catalogo(cliente, servico_corte):
    resposta = cliente.get("/tarefas/servicos")

    assert resposta.status_code == 200
    assert resposta.json() == {
        "Servicos": [{"id": servico_corte, "tipo_servico": "corte", "preco_centavos": 5000, "duracao_minutos": 30}]
    }


def test_lista_vazia_quando_nao_ha_servicos(cliente, sessao):
    resposta = cliente.get("/tarefas/servicos")

    assert resposta.status_code == 200
    assert resposta.json() == {"Servicos": []}
