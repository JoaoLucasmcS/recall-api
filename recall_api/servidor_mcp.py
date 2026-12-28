from typing import Annotated

from fastapi import FastAPI
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import Field

from recall_api.clients.data_dragon import DataDragonClient
from recall_api.core.exceptions import CampeaoNaoEncontradoError, DataDragonIndisponivelError
from recall_api.core.settings import get_settings
from recall_api.schemas.ferramentas_schemas import CampeaoFiltrado, CampeaoParaAssistente, ClasseCampeao
from recall_api.services.campeoes_service import CampeoesService

INSTRUCOES = (
    'Servidor do Recall, uma biblioteca de campeões do League of Legends com dados oficiais '
    'do patch atual (Data Dragon). Use as ferramentas para responder sobre campeões em vez de '
    'responder de memória. Não há dados de builds, runas nem taxa de vitória.'
)

ORIGENS_LOCAIS = ['http://127.0.0.1:*', 'http://localhost:*', 'http://[::1]:*']


def seguranca_do_transporte(hosts_permitidos: list[str]) -> TransportSecuritySettings:
    # Proteção contra DNS rebinding: só atende requisições endereçadas aos nossos próprios hosts
    return TransportSecuritySettings(allowed_hosts=hosts_permitidos, allowed_origins=ORIGENS_LOCAIS)


def criar_servidor_mcp(app: FastAPI) -> MCPServer:
    servidor = MCPServer('recall', instructions=INSTRUCOES)

    async def campeoes_service() -> CampeoesService:
        settings = get_settings()
        client = DataDragonClient(base_url=settings.url_base, http_client=app.state.http_client)
        versao = await app.state.cache_versao.obter(client)

        return CampeoesService(
            client_data_dragon=client,
            cache=app.state.cache_campeoes,
            versao=versao,
            idioma=settings.idioma,
        )

    @servidor.tool()
    async def buscar_campeao(
        nome: Annotated[str, Field(description="Nome do campeão, por exemplo: Ahri, Lee Sin, Kai'Sa")],
    ) -> CampeaoParaAssistente:
        """Busca os dados oficiais e atualizados de um campeão do League of Legends: história, classes,
        atributos, passiva, habilidades (Q, W, E, R) com recarga e custo, e dicas de como jogar com ele
        e contra ele. Use sempre que a mensagem citar um campeão."""
        try:
            campeoes = await campeoes_service()
            campeao = await campeoes.buscar_por_nome(nome)
        except CampeaoNaoEncontradoError:
            raise ToolError(f'Campeão "{nome}" não encontrado no Recall.')
        except DataDragonIndisponivelError:
            raise ToolError('O Data Dragon (fonte dos dados) está indisponível. Tente mais tarde.')

        return CampeaoParaAssistente.de_campeao(campeao)

    @servidor.tool()
    async def filtrar_campeoes(
        classe: Annotated[
            ClasseCampeao | None,
            Field(
                description=(
                    'Classe em inglês: Assassin (assassino), Fighter (lutador), Mage (mago), '
                    'Marksman (atirador), Support (suporte), Tank (tanque).'
                )
            ),
        ] = None,
        dificuldade_maxima: Annotated[
            int | None,
            Field(ge=1, le=10, description='Dificuldade máxima de 1 a 10. Para iniciantes, use 3.'),
        ] = None,
    ) -> list[CampeaoFiltrado]:
        """Lista campeões do League of Legends filtrando por classe e/ou dificuldade máxima, do mais fácil
        para o mais difícil. Use quando o usuário não citar um campeão específico, como em
        "quais magos são fáceis?"."""
        try:
            campeoes = await campeoes_service()
            encontrados = await campeoes.filtrar_campeoes(classe, dificuldade_maxima)
        except DataDragonIndisponivelError:
            raise ToolError('O Data Dragon (fonte dos dados) está indisponível. Tente mais tarde.')

        if not encontrados:
            raise ToolError('Nenhum campeão encontrado com esses filtros.')

        return [CampeaoFiltrado.de_resumo(campeao) for campeao in encontrados]

    return servidor
