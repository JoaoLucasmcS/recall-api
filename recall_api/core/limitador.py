import time
from collections import defaultdict, deque


class LimitadorDeUso:
    """Janela deslizante: permite até `limite` usos por chave dentro de `janela_segundos`."""

    def __init__(self, limite: int, janela_segundos: float) -> None:
        self._limite = limite
        self._janela = janela_segundos
        self._usos: dict[str, deque[float]] = defaultdict(deque)

    def permitir(self, chave: str) -> bool:
        agora = time.monotonic()
        usos = self._usos[chave]

        while usos and agora - usos[0] > self._janela:
            usos.popleft()

        if len(usos) >= self._limite:
            return False

        usos.append(agora)
        return True
