import logging
from contextlib import asynccontextmanager
from http import HTTPStatus

import httpx
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from mcp import Client

from recall_api.core.cache import CacheCampeoes, CacheVersao
from recall_api.core.dependencies import ip_do_cliente
from recall_api.core.exceptions import (
    DataDragonIndisponivelError,
    LLMIndisponivelError,
    LLMLimiteAtingidoError,
)
from recall_api.core.limitador import LimitadorDeUso
from recall_api.core.settings import get_settings
from recall_api.routers.assistente_router import router as assistente_router
from recall_api.routers.campeoes_router import router as campeoes_router
from recall_api.routers.patch_router import router as patch_router
from recall_api.schemas.message_schemas import Message
from recall_api.servidor_mcp import criar_servidor_mcp, seguranca_do_transporte

logging.basicConfig(level=logging.INFO)
logging.getLogger('httpx').setLevel(logging.WARNING)


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with (
        httpx.AsyncClient(timeout=10.0) as http_client,
        httpx.AsyncClient(timeout=60.0) as http_client_llm,
    ):
        app.state.http_client = http_client
        app.state.http_client_llm = http_client_llm
        app.state.cache_versao = CacheVersao(ttl_segundos=6 * 60 * 60)
        app.state.cache_campeoes = CacheCampeoes()
        settings = get_settings()
        app.state.limitador_por_ip = LimitadorDeUso(
            limite=settings.limite_perguntas_por_ip_por_hora,
            janela_segundos=60 * 60,
        )
        app.state.limitador_global = LimitadorDeUso(
            limite=settings.limite_perguntas_global_por_dia,
            janela_segundos=24 * 60 * 60,
        )
        app.state.limitador_mcp = LimitadorDeUso(
            limite=settings.limite_chamadas_mcp_por_ip_por_hora,
            janela_segundos=60 * 60,
        )

        app.state.app_mcp = servidor_mcp.streamable_http_app(
            transport_security=seguranca_do_transporte(settings.mcp_hosts_permitidos),
        )
        async with (
            servidor_mcp.session_manager.run(),
            # O assistente do site é cliente do próprio servidor MCP, conversando em memória (sem HTTP)
            Client(servidor_mcp) as cliente_mcp,
        ):
            app.state.cliente_mcp = cliente_mcp
            yield


settings = get_settings()
app = FastAPI(lifespan=lifespan)
servidor_mcp = criar_servidor_mcp(app)

app.add_middleware(CORSMiddleware, allow_origins=[settings.frontend_url], allow_methods=['GET', 'POST'])

app.include_router(campeoes_router)
app.include_router(patch_router)
app.include_router(assistente_router)


@app.exception_handler(DataDragonIndisponivelError)
async def data_dragon_indisponivel(request: Request, erro: DataDragonIndisponivelError):
    return JSONResponse(
        status_code=HTTPStatus.SERVICE_UNAVAILABLE,
        content={'detail': 'Data Dragon indisponível no momento'},
    )


@app.exception_handler(LLMIndisponivelError)
async def llm_indisponivel(request: Request, erro: LLMIndisponivelError):
    return JSONResponse(
        status_code=HTTPStatus.SERVICE_UNAVAILABLE,
        content={'detail': 'LLM indisponível no momento'},
    )


@app.exception_handler(LLMLimiteAtingidoError)
async def llm_limite_atingido(request: Request, erro: LLMLimiteAtingidoError):
    return JSONResponse(
        status_code=HTTPStatus.TOO_MANY_REQUESTS,
        content={'detail': 'Limite de uso do assistente atingido. Tente novamente em instantes.'},
    )


@app.api_route('/', methods=['GET', 'HEAD'], status_code=HTTPStatus.OK, response_model=Message)
async def health_check():
    return {'message': 'Tá rodano!'}


async def encaminhar_para_o_mcp(scope, receive, send):
    # Cada mensagem do protocolo (initialize, tools/list, tools/call...) é um POST
    if scope['type'] == 'http' and scope['method'] == 'POST':
        request = Request(scope)
        if not request.app.state.limitador_mcp.permitir(ip_do_cliente(request)):
            resposta = JSONResponse(
                status_code=HTTPStatus.TOO_MANY_REQUESTS,
                content={'detail': 'Limite de chamadas ao MCP atingido. Tente novamente mais tarde.'},
            )
            await resposta(scope, receive, send)
            return

    await scope['app'].state.app_mcp(scope, receive, send)


# Por último: o mount em '/' só recebe o que nenhuma rota acima atendeu.
app.mount('/', encaminhar_para_o_mcp)
