import logging
from http import HTTPStatus

import httpx

from recall_api.core.exceptions import LLMIndisponivelError, LLMLimiteAtingidoError

logger = logging.getLogger(__name__)


class LLMClient:
    def __init__(self, url_base: str, modelo: str, api_key: str, http_client: httpx.AsyncClient) -> None:
        self.url_base = url_base
        self.modelo = modelo
        self.api_key = api_key
        self.http_client = http_client

    async def conversar(self, mensagens: list[dict], ferramentas: list[dict] | None = None) -> dict:

        url_conversa = f'{self.url_base}/chat/completions'

        corpo = {'model': self.modelo, 'messages': mensagens}

        if ferramentas:
            corpo['tools'] = ferramentas

        try:
            resposta = await self.http_client.post(
                url_conversa,
                json=corpo,
                headers={'Authorization': f'Bearer {self.api_key}'},
            )

        except httpx.RequestError:
            logger.exception('Falha de conexão com o LLM')
            raise LLMIndisponivelError('LLM indisponível')

        if resposta.status_code == HTTPStatus.TOO_MANY_REQUESTS:
            logger.warning('Limite do LLM atingido: %s', resposta.text)
            raise LLMLimiteAtingidoError('Limite de uso do assistente atingido')

        if not resposta.is_success:
            logger.error('LLM respondeu %s: %s', resposta.status_code, resposta.text)
            raise LLMIndisponivelError('LLM respondeu com erro')

        return resposta.json()['choices'][0]['message']
