import json
from http import HTTPStatus

from recall_api.app import app
from recall_api.core.dependencies import get_llm_client


class LLMFalso:
    """Devolve respostas roteirizadas e guarda o que recebeu em cada chamada."""

    def __init__(self, respostas: list[dict]):
        self.respostas = respostas
        self.chamadas: list[dict] = []

    async def conversar(self, mensagens: list[dict], ferramentas: list[dict] | None = None) -> dict:
        self.chamadas.append({'mensagens': list(mensagens), 'ferramentas': ferramentas})
        return self.respostas.pop(0)


def pedir_ferramenta(nome: str, argumentos: dict) -> dict:
    return {
        'role': 'assistant',
        'content': None,
        'tool_calls': [
            {
                'id': 'chamada_1',
                'type': 'function',
                'function': {'name': nome, 'arguments': json.dumps(argumentos)},
            }
        ],
    }


def perguntar(client, llm: LLMFalso, pergunta: str):
    app.dependency_overrides[get_llm_client] = lambda: llm
    try:
        return client.post('/assistente/', json={'mensagens': [{'role': 'user', 'content': pergunta}]})
    finally:
        app.dependency_overrides.clear()


def test_assistente_deve_oferecer_as_ferramentas_do_mcp_no_formato_openai(client):
    llm = LLMFalso([{'role': 'assistant', 'content': 'Oi!'}])

    response = perguntar(client, llm, 'oi')

    assert response.status_code == HTTPStatus.OK
    ferramentas = llm.chamadas[0]['ferramentas']
    assert {ferramenta['function']['name'] for ferramenta in ferramentas} == {
        'buscar_campeao',
        'filtrar_campeoes',
    }
    assert all(ferramenta['type'] == 'function' for ferramenta in ferramentas)
    assert ferramentas[0]['function']['parameters']['type'] == 'object'


def test_assistente_deve_executar_ferramenta_pelo_mcp_e_devolver_ao_modelo(client):
    llm = LLMFalso([
        pedir_ferramenta('buscar_campeao', {'nome': 'Ahri'}),
        {'role': 'assistant', 'content': 'A Ahri é uma maga.'},
    ])

    response = perguntar(client, llm, 'quem é a Ahri?')

    assert response.json() == {'resposta': 'A Ahri é uma maga.'}
    resultado_da_ferramenta = llm.chamadas[1]['mensagens'][-1]
    assert resultado_da_ferramenta['role'] == 'tool'
    assert resultado_da_ferramenta['tool_call_id'] == 'chamada_1'
    assert json.loads(resultado_da_ferramenta['content'])['nome'] == 'Ahri'


def test_assistente_deve_repassar_erro_da_ferramenta_ao_modelo(client):
    llm = LLMFalso([
        pedir_ferramenta('buscar_campeao', {'nome': 'Fulano'}),
        {'role': 'assistant', 'content': 'Não encontrei esse campeão.'},
    ])

    perguntar(client, llm, 'quem é o Fulano?')

    resultado_da_ferramenta = json.loads(llm.chamadas[1]['mensagens'][-1]['content'])
    assert 'Fulano' in resultado_da_ferramenta['erro']


def test_assistente_deve_tratar_argumentos_que_nao_sao_json(client):
    pedido = pedir_ferramenta('buscar_campeao', {})
    pedido['tool_calls'][0]['function']['arguments'] = 'isso não é json'
    llm = LLMFalso([pedido, {'role': 'assistant', 'content': 'Pode repetir?'}])

    perguntar(client, llm, 'teste')

    assert llm.chamadas[1]['mensagens'][-1]['content'] == '{"erro": "argumentos inválidos"}'
