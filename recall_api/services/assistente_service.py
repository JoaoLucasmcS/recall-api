import json
import logging

from pydantic import ValidationError

from recall_api.clients.llm import LLMClient
from recall_api.core.exceptions import CampeaoNaoEncontradoError
from recall_api.schemas.assistente_schemas import Mensagem
from recall_api.schemas.ferramentas_schemas import (
    ArgsBuscarCampeao,
    ArgsFiltrarCampeoes,
    CampeaoFiltrado,
    CampeaoParaAssistente,
)
from recall_api.services.campeoes_service import CampeoesService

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

FERRAMENTAS = [
    {
        'type': 'function',
        'function': {
            'name': 'buscar_campeao',
            'description': (
                'Busca os dados oficiais e atualizados de um campeão do League of Legends: '
                'história, classes, atributos, passiva, habilidades (Q, W, E, R) com recarga e custo, '
                'e dicas de como jogar com ele e contra ele. Use sempre que a mensagem citar um campeão.'
            ),
            'parameters': ArgsBuscarCampeao.model_json_schema(),
        },
    },
    {
        'type': 'function',
        'function': {
            'name': 'filtrar_campeoes',
            'description': (
                'Lista campeões do League of Legends filtrando por classe e/ou dificuldade máxima, '
                'do mais fácil para o mais difícil. Use quando o usuário não citar um campeão '
                'específico, como em "quais magos são fáceis?".'
            ),
            'parameters': ArgsFiltrarCampeoes.model_json_schema(),
        },
    },
]


class AssistenteService:
    def __init__(self, llm_client: LLMClient, campeoes: CampeoesService):
        self._llm = llm_client
        self._campeoes = campeoes

    async def _executar_ferramenta(self, nome: str, argumentos: str) -> str:
        logger.info('Ferramenta chamada: %s com %s', nome, argumentos)
        try:
            match nome:
                case 'buscar_campeao':
                    return await self._buscar_campeao(ArgsBuscarCampeao.model_validate_json(argumentos))
                case 'filtrar_campeoes':
                    return await self._filtrar_campeoes(ArgsFiltrarCampeoes.model_validate_json(argumentos))
                case _:
                    return '{"erro": "ferramenta inexistente"}'
        except ValidationError:
            return '{"erro": "argumentos inválidos"}'

    async def _buscar_campeao(self, args: ArgsBuscarCampeao) -> str:
        try:
            campeao = await self._campeoes.buscar_por_nome(args.nome)
        except CampeaoNaoEncontradoError:
            return '{"erro": "campeão não encontrado no Recall"}'

        return CampeaoParaAssistente.de_campeao(campeao).model_dump_json()

    async def _filtrar_campeoes(self, args: ArgsFiltrarCampeoes) -> str:
        campeoes = await self._campeoes.filtrar_campeoes(args.classe, args.dificuldade_maxima)
        if not campeoes:
            return '{"erro": "nenhum campeão encontrado com esses filtros"}'

        return json.dumps(
            [CampeaoFiltrado.de_resumo(campeao).model_dump() for campeao in campeoes],
            ensure_ascii=False,
        )

    async def responder(self, mensagens: list[Mensagem]) -> str:

        historico = [mensagem.model_dump() for mensagem in mensagens[-MAX_MENSAGENS:]]

        conversa = [
            {
                'role': 'system',
                'content': PROMPT_SISTEMA,
            },
            *historico,
        ]

        for _ in range(MAX_VOLTAS):
            mensagem = await self._llm.conversar(conversa, FERRAMENTAS)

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
