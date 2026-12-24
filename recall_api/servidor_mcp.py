from fastapi import FastAPI
from mcp.server import MCPServer

INSTRUCOES = (
    'Servidor do Recall, uma biblioteca de campeões do League of Legends com dados oficiais '
    'do patch atual (Data Dragon). Use as ferramentas para responder sobre campeões em vez de '
    'responder de memória.'
)


def criar_servidor_mcp(app: FastAPI) -> MCPServer:
    servidor = MCPServer('recall', instructions=INSTRUCOES)

    return servidor
