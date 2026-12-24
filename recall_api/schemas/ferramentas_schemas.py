import re
from typing import Literal

from pydantic import BaseModel, Field

from recall_api.schemas.campeoes_schemas import CampeaoDetalhe, CampeaoResumo


def _limpar_html(texto: str) -> str:
    return re.sub(r'<[^>]+>', '', texto.replace('<br>', ' ')).strip()


class ArgsBuscarCampeao(BaseModel):
    nome: str = Field(description="Nome do campeão, por exemplo: Ahri, Lee Sin, Kai'Sa")


class HabilidadeParaAssistente(BaseModel):
    tecla: str
    nome: str
    descricao: str
    recarga_por_nivel_em_segundos: str
    custo_por_nivel: str


class CampeaoParaAssistente(BaseModel):
    nome: str
    titulo: str
    classes: list[str]
    recurso: str
    atributos_de_0_a_10: dict
    historia_resumida: str
    passiva: str
    habilidades: list[HabilidadeParaAssistente]
    dicas_jogando_com: list[str]
    dicas_jogando_contra: list[str]

    @classmethod
    def de_campeao(cls, campeao: CampeaoDetalhe) -> 'CampeaoParaAssistente':
        return cls(
            nome=campeao.name,
            titulo=campeao.title,
            classes=campeao.tags,
            recurso=campeao.partype,
            atributos_de_0_a_10=campeao.info.model_dump(),
            historia_resumida=campeao.blurb,
            passiva=f'{campeao.passive.name}: {_limpar_html(campeao.passive.description)}',
            habilidades=[
                HabilidadeParaAssistente(
                    tecla=tecla,
                    nome=habilidade.name,
                    descricao=_limpar_html(habilidade.description),
                    recarga_por_nivel_em_segundos=habilidade.cooldownBurn,
                    custo_por_nivel=habilidade.costBurn,
                )
                for tecla, habilidade in zip('QWER', campeao.spells)
            ],
            dicas_jogando_com=campeao.allytips,
            dicas_jogando_contra=campeao.enemytips,
        )


ClasseCampeao = Literal['Assassin', 'Fighter', 'Mage', 'Marksman', 'Support', 'Tank']


class ArgsFiltrarCampeoes(BaseModel):
    classe: ClasseCampeao | None = Field(
        default=None,
        description=(
            'Classe em inglês: Assassin (assassino), Fighter (lutador), Mage (mago), '
            'Marksman (atirador), Support (suporte), Tank (tanque).'
        ),
    )
    dificuldade_maxima: int | None = Field(
        default=None, ge=1, le=10, description='Dificuldade máxima de 1 a 10. Para iniciantes, use 3.'
    )


class CampeaoFiltrado(BaseModel):
    nome: str
    classes: list[str]
    dificuldade_de_0_a_10: int

    @classmethod
    def de_resumo(cls, campeao: CampeaoResumo) -> 'CampeaoFiltrado':
        return cls(nome=campeao.name, classes=campeao.tags, dificuldade_de_0_a_10=campeao.info.difficulty)
