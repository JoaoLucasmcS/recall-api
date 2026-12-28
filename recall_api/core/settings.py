import os
from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

Environment = Literal['dev', 'prod']


def _resolve_env_file():
    env = os.getenv('ENVIRONMENT', 'dev')
    if env not in {'dev', 'prod'}:
        raise ValueError(f"ENVIRONMENT inválido {env}, tente 'dev' ou 'prod'")

    return f'.env.{env}'


class Settings(BaseSettings):
    environment: Environment = 'dev'

    url_base: str

    frontend_url: str

    idioma: str

    llm_url_base: str

    llm_modelo: str

    llm_api_key: str

    limite_perguntas_por_ip_por_hora: int = 15

    limite_perguntas_global_por_dia: int = 200

    limite_chamadas_mcp_por_ip_por_hora: int = 120

    # Hosts que o servidor MCP aceita no header Host. Em produção: '["recall-api-nmw2.onrender.com"]'
    mcp_hosts_permitidos: list[str] = ['127.0.0.1:*', 'localhost:*', '[::1]:*']

    model_config = SettingsConfigDict(
        env_file=_resolve_env_file(),
        env_file_encoding='utf-8',
    )

    @property
    def is_dev(self) -> bool:
        return self.environment == 'dev'

    @property
    def is_prod(self) -> bool:
        return self.environment == 'prod'


@lru_cache
def get_settings():
    return Settings()
