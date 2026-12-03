from http import HTTPStatus
from typing import Annotated

from fastapi import Depends, HTTPException, Request

from recall_api.clients.data_dragon import DataDragonClient
from recall_api.clients.llm import LLMClient
from recall_api.core.settings import Settings, get_settings
from recall_api.services.assistente_service import AssistenteService
from recall_api.services.campeoes_service import CampeoesService


def get_data_dragon_client(request: Request) -> DataDragonClient:
    settings = get_settings()

    return DataDragonClient(
        base_url=settings.url_base,
        http_client=request.app.state.http_client,
    )


async def get_versao_atual(
    request: Request,
    client: Annotated[DataDragonClient, Depends(get_data_dragon_client)],
) -> str:
    return await request.app.state.cache_versao.obter(client)


def get_campeoes_service(
    request: Request,
    client: Annotated[DataDragonClient, Depends(get_data_dragon_client)],
    settings: Annotated[Settings, Depends(get_settings)],
    versao: Annotated[str, Depends(get_versao_atual)],
) -> CampeoesService:
    return CampeoesService(
        client_data_dragon=client,
        cache=request.app.state.cache_campeoes,
        versao=versao,
        idioma=settings.idioma,
    )


async def get_llm_client(request: Request) -> LLMClient:
    settings = get_settings()

    return LLMClient(
        url_base=settings.llm_url_base,
        modelo=settings.llm_modelo,
        api_key=settings.llm_api_key,
        http_client=request.app.state.http_client_llm,
    )


def get_assistente_service(
    client: Annotated[LLMClient, Depends(get_llm_client)],
    campeoes: Annotated[CampeoesService, Depends(get_campeoes_service)],
) -> AssistenteService:
    return AssistenteService(client, campeoes)


def _ip_do_cliente(request: Request) -> str:
    # No Render, a Cloudflare preenche estes headers com o IP real (não falsificável).
    # Localmente eles não existem, então usamos o IP da conexão.
    return (
        request.headers.get('true-client-ip')
        or request.headers.get('cf-connecting-ip')
        or (request.client.host if request.client else 'desconhecido')
    )


def verificar_limite_de_perguntas(request: Request) -> None:
    if not request.app.state.limitador_por_ip.permitir(_ip_do_cliente(request)):
        raise HTTPException(
            status_code=HTTPStatus.TOO_MANY_REQUESTS,
            detail='Você atingiu o limite de perguntas por hora. Tente novamente mais tarde.',
        )

    if not request.app.state.limitador_global.permitir('global'):
        raise HTTPException(
            status_code=HTTPStatus.TOO_MANY_REQUESTS,
            detail='O assistente atingiu o limite de uso de hoje. Volte amanhã!',
        )
