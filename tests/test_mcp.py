import asyncio
from http import HTTPStatus

from mcp import Client

from recall_api.app import app, servidor_mcp
from recall_api.core.limitador import LimitadorDeUso


def chamar_ferramenta(nome: str, argumentos: dict):
    async def chamar():
        # Client em memória: conversa com o servidor MCP sem passar por HTTP
        async with Client(servidor_mcp) as mcp:
            return await mcp.call_tool(nome, argumentos)

    return asyncio.run(chamar())


def test_mcp_deve_listar_as_duas_ferramentas(client):
    async def listar():
        async with Client(servidor_mcp) as mcp:
            return await mcp.list_tools()

    ferramentas = asyncio.run(listar()).tools

    assert {ferramenta.name for ferramenta in ferramentas} == {'buscar_campeao', 'filtrar_campeoes'}


def test_buscar_campeao_deve_retornar_dados_do_campeao(client):
    resultado = chamar_ferramenta('buscar_campeao', {'nome': 'ahri'})

    assert not resultado.is_error
    assert resultado.structured_content['nome'] == 'Ahri'
    assert [habilidade['tecla'] for habilidade in resultado.structured_content['habilidades']] == list('QWER')


def test_buscar_campeao_inexistente_deve_retornar_erro_para_o_modelo(client):
    resultado = chamar_ferramenta('buscar_campeao', {'nome': 'Fulano'})

    assert resultado.is_error
    assert 'Fulano' in resultado.content[0].text


def test_filtrar_campeoes_deve_retornar_lista(client):
    resultado = chamar_ferramenta('filtrar_campeoes', {'classe': 'Mage', 'dificuldade_maxima': 5})

    assert not resultado.is_error
    assert resultado.structured_content['result'] == [
        {'nome': 'Ahri', 'classes': ['Mage', 'Assassin'], 'dificuldade_de_0_a_10': 5}
    ]


def test_filtrar_campeoes_sem_resultado_deve_retornar_erro(client):
    resultado = chamar_ferramenta('filtrar_campeoes', {'classe': 'Tank'})

    assert resultado.is_error


def test_buscar_campeao_com_data_dragon_fora_do_ar_deve_retornar_erro(client, data_dragon):
    data_dragon.fora_do_ar = True

    resultado = chamar_ferramenta('buscar_campeao', {'nome': 'Ahri'})

    assert resultado.is_error
    assert 'indisponível' in resultado.content[0].text


INITIALIZE = {
    'jsonrpc': '2.0',
    'id': 1,
    'method': 'initialize',
    'params': {
        'protocolVersion': '2025-06-18',
        'capabilities': {},
        'clientInfo': {'name': 'teste', 'version': '1.0'},
    },
}


def post_mcp(client, host: str):
    return client.post(
        '/mcp',
        json=INITIALIZE,
        headers={'host': host, 'accept': 'application/json, text/event-stream'},
    )


def test_mcp_deve_aceitar_host_permitido(client):
    response = post_mcp(client, 'localhost:8000')

    assert response.status_code == HTTPStatus.OK


def test_mcp_deve_recusar_host_desconhecido(client):
    # protege contra DNS rebinding: um site malicioso apontando o próprio domínio para a API
    response = post_mcp(client, 'site-malicioso.com')

    assert response.status_code == HTTPStatus.MISDIRECTED_REQUEST


def test_mcp_deve_limitar_chamadas_por_ip(client):
    app.state.limitador_mcp = LimitadorDeUso(limite=1, janela_segundos=60)

    primeira = post_mcp(client, 'localhost:8000')
    segunda = post_mcp(client, 'localhost:8000')

    assert primeira.status_code == HTTPStatus.OK
    assert segunda.status_code == HTTPStatus.TOO_MANY_REQUESTS
