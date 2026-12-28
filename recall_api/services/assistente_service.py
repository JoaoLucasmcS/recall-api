import json
import logging

from mcp import Client

from recall_api.clients.llm import LLMClient
from recall_api.schemas.assistente_schemas import Mensagem

logger = logging.getLogger(__name__)

PROMPT_SISTEMA = (
    'Você é o assistente do Recall, uma biblioteca de campeões do League of Legends. '
    'Responda apenas sobre League of Legends. Se a pergunta for sobre outro assunto, '
    'diga educadamente que você só ajuda com campeões do LoL. '
    'Responda sempre em português, de forma curta e direta. '
    'Sempre que a mensagem citar um campeão, chame buscar_campeao ANTES de responder, '
    'inclusive para pedidos de dicas, conselhos ou opiniões. '
    'Se o usuário se referir a um campeão citado antes na conversa (como "ele" ou "dela"), '
    'use o nome desse campeão na ferramenta. '
    'Nunca responda sobre campeões de memória: use apenas o que as ferramentas retornarem. '
    'Se a ferramenta não encontrar o campeão ou não trouxer a informação, '
    'explique isso ao usuário de forma natural e educada.'
)

MAX_MENSAGENS = 10

MAX_VOLTAS = 5


class AssistenteService:
    def __init__(self, llm_client: LLMClient, cliente_mcp: Client):
        self._llm = llm_client
        self._mcp = cliente_mcp

    async def _listar_ferramentas(self) -> list[dict]:
        # tools/list: o servidor MCP informa o cardápio, e convertemos para o formato da OpenAI
        resultado = await self._mcp.list_tools()

        return [
            {
                'type': 'function',
                'function': {
                    'name': ferramenta.name,
                    'description': ferramenta.description or '',
                    'parameters': ferramenta.input_schema,
                },
            }
            for ferramenta in resultado.tools
        ]

    async def _executar_ferramenta(self, nome: str, argumentos: str) -> str:
        logger.info('Ferramenta chamada: %s com %s', nome, argumentos)
        try:
            args = json.loads(argumentos or '{}')
        except json.JSONDecodeError:
            return '{"erro": "argumentos inválidos"}'

        # tools/call: o servidor MCP executa a ferramenta e devolve o resultado
        resultado = await self._mcp.call_tool(nome, args)

        if resultado.is_error:
            return json.dumps({'erro': resultado.content[0].text}, ensure_ascii=False)

        return json.dumps(resultado.structured_content, ensure_ascii=False)

    async def responder(self, mensagens: list[Mensagem]) -> str:

        historico = [mensagem.model_dump() for mensagem in mensagens[-MAX_MENSAGENS:]]

        conversa = [
            {
                'role': 'system',
                'content': PROMPT_SISTEMA,
            },
            *historico,
        ]

        ferramentas = await self._listar_ferramentas()

        for _ in range(MAX_VOLTAS):
            mensagem = await self._llm.conversar(conversa, ferramentas)

            chamadas = mensagem.get('tool_calls')

            if not chamadas:
                return mensagem['content']

            conversa.append(mensagem)

            for chamada in chamadas:
                resultado = await self._executar_ferramenta(
                    chamada['function']['name'],
                    chamada['function']['arguments'],
                )
                conversa.append({'role': 'tool', 'tool_call_id': chamada['id'], 'content': resultado})

        return 'Não consegui concluir a resposta. Tente reformular a pergunta.'
