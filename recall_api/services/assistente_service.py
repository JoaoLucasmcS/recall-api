from pydantic import ValidationError

from recall_api.clients.llm import LLMClient
from recall_api.core.exceptions import CampeaoNaoEncontradoError
from recall_api.schemas.assistente_schemas import Mensagem
from recall_api.schemas.ferramentas_schemas import ArgsBuscarCampeao, CampeaoParaAssistente
from recall_api.services.campeoes_service import CampeoesService

PROMPT_SISTEMA = (
    'Você é o assistente do Recall, uma biblioteca de campeões do League of Legends. '
    'Responda sempre em português, de forma curta e direta. '
    'Para qualquer informação sobre campeões, use as ferramentas; nunca responda de memória. '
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
                'história, classes, atributos, dicas, passiva e habilidades (Q, W, E, R) com recarga e custo.'
            ),
            'parameters': ArgsBuscarCampeao.model_json_schema(),
        },
    },
]


class AssistenteService:
    def __init__(self, llm_client: LLMClient, campeoes: CampeoesService):
        self._llm = llm_client
        self._campeoes = campeoes

    async def _executar_ferramenta(self, nome: str, argumentos: str) -> str:

        match nome:
            case 'buscar_campeao':
                try:
                    args = ArgsBuscarCampeao.model_validate_json(argumentos)
                    campeao = await self._campeoes.buscar_por_nome(args.nome)

                except ValidationError:
                    return '{"erro": "argumentos inválidos"}'

                except CampeaoNaoEncontradoError:
                    return '{"erro": "campeão não encontrado no Recall"}'

                return CampeaoParaAssistente.de_campeao(campeao).model_dump_json()

            case _:
                return '{"erro": "ferramenta inexistente"}'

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
