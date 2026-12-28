# Recall API

API BFF da biblioteca de campeões do League of Legends. **[Acesse o Recall](https://recall-web-lake.vercel.app)** · API em produção: [recall-api-nmw2.onrender.com/docs](https://recall-api-nmw2.onrender.com/docs).

Consome o Data Dragon (CDN da Riot), trata os dados e entrega no formato que o front ([recall-web](https://github.com/JoaoLucasmcS/recall-web)) precisa.

Na V2, ganhou um **assistente de IA** que responde perguntas sobre os campeões usando *tool calling*: em vez de responder de memória, o modelo chama ferramentas da própria API e responde com os dados oficiais do patch atual.

As mesmas ferramentas também ficam abertas para qualquer IA num **servidor MCP público**: cole `https://recall-api-nmw2.onrender.com/mcp` como conector no Claude (ou em outro cliente MCP) e pergunte sobre os campeões com os dados do Recall. O assistente do site usa esse mesmo servidor.

## Como rodar

```bash
cp .env.example .env.dev   # ajuste os valores se precisar
poetry install
poetry run task run        # sobe em http://127.0.0.1:8000 (docs em /docs)
poetry run task test       # lint + testes + cobertura
```

O assistente funciona com qualquer provedor compatível com a API da OpenAI, configurado no `.env.dev`:

- **Local, de graça e offline:** [Ollama](https://ollama.com) com `LLM_URL_BASE=http://localhost:11434/v1` e um modelo instruct, por exemplo `qwen3:4b-instruct-2507-q4_K_M`.
- **Groq (o que roda em produção):** `LLM_URL_BASE=https://api.groq.com/openai/v1`, `LLM_MODELO=openai/gpt-oss-120b` e a sua chave em `LLM_API_KEY`.

## Endpoints

| Método | Rota | Descrição |
|---|---|---|
| GET | `/` | Health check |
| GET | `/patch/` | Versão atual do Data Dragon |
| GET | `/campeoes/` | Lista resumida (id, nome, título, classes, atributos e dificuldade, imagem) |
| GET | `/campeoes/{campeao_id}` | Detalhe: história, atributos, dicas, passiva, habilidades, skins e splash |
| POST | `/assistente/` | Recebe o histórico da conversa (`user`/`assistant`) e devolve a resposta do assistente |
| POST | `/mcp` | Servidor MCP (Streamable HTTP) com as ferramentas `buscar_campeao` e `filtrar_campeoes` |

Erros: `404` para campeão inexistente; `422` se o histórico tiver uma role não permitida; `429` quando o limite de perguntas (por IP, do dia ou do provedor de IA) ou de chamadas ao MCP é atingido; `503` quando o Data Dragon ou o provedor de IA não respondem. No `/mcp`, `421` para um host que não é o da API e `403` para uma origem de navegador não permitida.

## Assistente de IA

O modelo não tem memória nem acesso aos dados: quem guarda a conversa é o front, que manda o histórico a cada pergunta, e quem tem os dados é a API. A cada pergunta, o `AssistenteService` envia ao modelo o prompt de sistema, as últimas 10 mensagens e a lista de ferramentas disponíveis:

| Ferramenta | Quando o modelo usa | O que devolve |
|---|---|---|
| `buscar_campeao` | A pergunta envolve um campeão específico ("qual a recarga do E do Fizz?") | Classes, atributos, história resumida, passiva, habilidades com recarga e custo por nível, dicas com e contra |
| `filtrar_campeoes` | A pergunta não cita um campeão ("quais magos são fáceis?") | Nome, classes e dificuldade dos campeões que passam no filtro, do mais fácil para o mais difícil |

Se o modelo pede uma ferramenta, a API executa, devolve o resultado como uma mensagem `tool` e chama o modelo de novo, num loop de até 5 voltas. Assim ele consegue encadear ferramentas na mesma pergunta ("quais tanques são fáceis? me fala do primeiro").

As ferramentas não ficam no assistente: ele é **cliente do servidor MCP** da própria API. A cada pergunta, pede o cardápio (`tools/list`), converte para o formato da OpenAI e, quando o modelo escolhe uma ferramenta, pede a execução (`tools/call`). As ferramentas reaproveitam o `CampeoesService` e o cache, então não fazem nenhuma chamada nova ao Data Dragon.

## Servidor MCP

O [Model Context Protocol](https://modelcontextprotocol.io) é um padrão para expor ferramentas a qualquer IA compatível (Claude, Cursor, VS Code e outras). O servidor do Recall roda dentro da própria API, em `/mcp`, e oferece as mesmas duas ferramentas do assistente. Quem conecta usa o próprio modelo: a inferência é de quem pergunta, e o Recall só entrega os dados.

**Para usar no Claude:** em [claude.ai/plugins](https://claude.ai/plugins), **Add** → **Add custom connector**, com a URL `https://recall-api-nmw2.onrender.com/mcp`. Depois, é só perguntar sobre os campeões numa conversa.

**Para inspecionar:** `npx @modelcontextprotocol/inspector`, com o transporte **Streamable HTTP** e a mesma URL (ou `http://localhost:8000/mcp` localmente). O Inspector mostra o cardápio gerado e deixa chamar cada ferramenta.

O cardápio sai das próprias funções em `servidor_mcp.py`: o nome vira o nome da ferramenta, a docstring vira a descrição, e os type hints com `Annotated[..., Field(...)]` viram o JSON Schema dos argumentos. O retorno é um modelo Pydantic, que vira o schema da saída (`structured_content`). Erros do domínio viram `ToolError`, cuja mensagem chega ao modelo.

## Arquitetura

![Arquitetura da V2 do Recall](docs/arquitetura.png)

## Decisões de Arquitetura (ADR)

### V1: biblioteca de campeões

### 1. Arquitetura BFF (rota → service → client)
- Decisão: Foi decidido construir uma API BFF.
- Por quê: Pois os dados que vou consumir são estáticos (CDN) fornecido pela Data Dragon. Dessa forma o backend faz a gestão da consulta dos dados e tratamento e disponibilização dos dados, via API, para deixar no formato esperado pelo front. 
- Trade-off: Como estou adicionando  uma camada no meio do DataDragon e do front, perdemos em latência.
- Reavaliar quando: Não pretendo reavaliar pois o BFF é a fundação dessa V1.

### 2. Sem banco de dados na V1
- Decisão: Não adotei um banco de dados próprio para aplicação.
- Por quê: Pois os arquivos JSON com os dados necessários já estão sendo disponibilizados via CDN e os dados não mudam dentro do mesmo patch, ou seja, taxa de atualização baixa e volume baixo então não se faz necessário guardarmos esses dados novamente em algum lugar.  
- Trade-off: Perdemos no poder de consulta, pois as consultas em um banco bem modelado ganha "processamento" e recurso do que fazer todo o tratamento na "mão".
- Reavaliar quando: Na V2 quando for necessário guardar informações até quando o processo "morrer", ou seja, quando a aplicação restartar.

### 3. Cache em memória (dicionário no processo)
- Decisão: Adotei a estrutura de guardar os dados em cache - memória. 
- Por quê: Para não sobrecarregar em processamento minha aplicação, seria inviável se a cada requisição ele fosse baixar os dados no CDN, tratasse e devolvesse. Para isso adotamos o cache guardado em memória. Descartei o uso de redis, pois não precisamos guardar caches de múltiplas instâncias.
- Trade-off: Quando a aplicação restartar, o que acontece nos deploys grátis (free tier) os dados guardados na memória do backend são perdidos, dessa forma no cold start (primeira requisição pós reset) tende a demorar mais tempo, já que nessa primeira requisição vão ser baixado os dados novamente e guardados em cache (dicts em memória). Por não usar o Redis se minha aplicação tiver duas ou mais instâncias, cada instância vai ter seu próprio cache em memória.
- Reavaliar quando: Talvez na v2 quando precisarmos guardar algum dado que não pode sumir pós reset, ou até quando os dados forem de tamanho elevado a ponto de atrasar muito pós reset. Caso minha API escale para múltiplas instâncias é válido considerar o uso de Redis
- Implementação: os caches (`core/cache.py`) e um único `httpx.AsyncClient` são criados uma vez no `lifespan` da aplicação e guardados no `app.state`, então vivem enquanto a API estiver de pé e são compartilhados por todas as requisições. O client compartilhado também reaproveita as conexões com o Data Dragon (keep-alive), evitando um handshake TLS a cada requisição.
- Hospedagem: em produção a API roda no plano gratuito do Render, que coloca o serviço para dormir após 15 minutos sem uso. Um cron externo chama o health check a cada 10 minutos, o dia todo, para mantê-la acordada (e o cache quente). Caso a API durma por algum erro externo, a próxima execução do cron a acorda. Para isso, o cron usa uma requisição HEAD no health check: enquanto o serviço liga, o Render responde com uma página de espera grande, e com GET o cron recusava a resposta por tamanho e nunca conseguia acordar a API. Como o HEAD não tem corpo, a requisição chega ao Render e dispara o acordar. O cache tem, na prática, duas formas de invalidação: o TTL de 6h e o reinício do processo (se a instância dormir ou for reiniciada, os caches voltam vazios e a primeira requisição busca tudo de novo, já no patch mais recente). Para esses casos de cold start, o front mostra um aviso de "servidor acordando" quando o carregamento demora.
- Limitação conhecida: logo após a API subir, duas requisições simultâneas podem encontrar o cache vazio e baixar o mesmo arquivo (cache stampede). Para o volume do Recall é irrelevante; se virar problema, resolve com um `asyncio.Lock` por chave.

### 4. Dois caches com invalidação diferente
- Decisão: Os dados a respeito dos campeões são invalidados por patch, ou seja, se tiver um patch mais atualizado ele vai realizar a consulta novamente. Já a lista dos patchs consultamos de 6 em 6h.
- Por quê: Pois precisamos consultar a lista dos patchs para saber se tem algum mais atualizado, a fim de atualizar os dados dos campeões como consequência. 
- Trade-off: Para o cache de campeões não temos perda pois os dados dentro dos patchs são imutáveis. Já para o cache das versões, temos um atraso de até 6h, pois é o tempo que demora para verificar se possui algum patch mais atualizado. 
- Reavaliar quando: Se caso a aplicação escalar em um nível onde o uso passar a exigir dado no minuto do lançamento, nesse caso 6h seria muito tempo para ter os dados desatualizados. 
- Implementação: `CacheVersao` guarda a versão mais recente e o momento da busca (`time.monotonic()`, que não sofre com ajustes no relógio do servidor) e só consulta o `versions.json` de novo depois de 6h. `CacheCampeoes` guarda os JSONs por chave (`lista:{idioma}`, `detalhe:{idioma}:{id}`) junto com a versão a que pertencem; quando a versão atual muda, ele se esvazia. Respostas de erro (404/503) não são guardadas, porque a exceção interrompe antes de o valor ser salvo.

### 5. Exceções próprias no client, tradução para HTTP na borda
- Decisão: O `DataDragonClient` levanta exceções do projeto (`CampeaoNaoEncontradoError`, `DataDragonIndisponivelError`) e quem as traduz para respostas HTTP (404, 503) é a camada web: o router, para o 404, e um `exception_handler` global no `app.py`, para o 503.
- Por quê: O client é meu, então sou eu quem define o que ele comunica para cima. Se ele levantasse `HTTPException` estaria acoplado ao HTTP do front, e na V2 o mesmo client vai ser usado por um servidor MCP, que não fala HTTP. O 503 fica num handler global porque o Data Dragon pode falhar dentro de uma dependência (ao buscar a versão atual), antes de a rota rodar, onde o `try/except` do router não alcança.
- Trade-off: Duas classes de exceção a mais para manter e dois lugares onde a tradução acontece (router e handler).
- Reavaliar quando: Se surgirem muitos tipos de erro, vale centralizar toda a tradução em handlers globais.

### 6. Settings estrito
- Decisão: O `Settings` (pydantic-settings) não usa `extra='ignore'`: qualquer variável no arquivo `.env` que não exista na classe impede a API de subir.
- Por quê: Pega sobras e erros de digitação na hora (foi assim que o antigo `VERSAO` esquecido no `.env.dev` apareceu), em vez de serem ignorados em silêncio.
- Trade-off: Ao remover uma configuração do código é preciso lembrar de removê-la também dos `.env` locais. Só vale para o arquivo `.env`; variáveis de ambiente do sistema que não estão na classe continuam sendo ignoradas.
- Reavaliar quando: Se o mesmo `.env` passar a ser compartilhado com outras ferramentas.

### V2: assistente de IA

### 7. Tool calling para dar dados reais ao modelo
- Decisão: O assistente responde usando ferramentas (`buscar_campeao` e `filtrar_campeoes`) que o próprio modelo decide chamar, em vez de eu colocar os dados dos campeões direto no prompt.
- Por quê: Sem dados, o modelo inventa (nos testes, ele disse que a Kai'Sa era maga). Colocar todos os campeões no prompt gastaria muitos tokens em toda pergunta, e a maior parte seria inútil. Com ferramentas, o modelo busca só o que precisa, e os dados vêm do mesmo service e do mesmo cache da biblioteca, sempre no patch atual.
- Trade-off: Uma pergunta pode virar duas ou três chamadas ao modelo (uma por volta do loop), o que aumenta a latência e o consumo de tokens. E o modelo pode decidir não chamar a ferramenta; isso é controlado pelo prompt de sistema, mas não é garantido.
- Reavaliar quando: Para perguntas sobre textos longos que não cabem numa ferramenta, como as notas de patch, o caminho é RAG.
- Implementação: a saída das ferramentas é enxuta de propósito (`CampeaoParaAssistente`, `CampeaoFiltrado`, em `schemas/ferramentas_schemas.py`), só com o que ajuda a responder, para não encher o contexto. Na primeira versão, o cardápio era montado à mão com `model_json_schema()` e os argumentos validados com `model_validate_json`; desde o ADR 13, quem define, valida e executa as ferramentas é o servidor MCP.

### 8. Provedor de IA configurável (Ollama local, Groq em produção)
- Decisão: O `LLMClient` fala com qualquer API compatível com a da OpenAI (`/chat/completions`), e a URL, o modelo e a chave vêm das settings. Em desenvolvimento uso o Ollama; em produção, o plano gratuito do Groq com o `openai/gpt-oss-120b`.
- Por quê: Trocar de provedor vira só trocar variáveis de ambiente, sem mudar código. O Ollama deixa desenvolver offline e sem custo; o Groq é rápido e tem um modelo bem maior, que usa as ferramentas com muito mais consistência que o modelo de 4B que roda na minha máquina.
- Trade-off: Dependo dos limites do plano gratuito do Groq, que valem para a organização inteira (ou seja, para todos os usuários do Recall juntos). O limite que mais pesa é o de tokens por minuto.
- Reavaliar quando: Se o uso passar dos limites gratuitos com frequência, considerar o plano pago ou um modelo menor e mais barato.
- Implementação: o `LLMClient` usa um `httpx.AsyncClient` próprio, com timeout de 60s (o do Data Dragon é de 10s), e traduz os erros do provedor para exceções do projeto, como no ADR 5: `LLMLimiteAtingidoError` (429) e `LLMIndisponivelError` (503). A resposta do provedor é logada em caso de erro.

### 9. O front só manda mensagens `user` e `assistant`
- Decisão: O schema de entrada aceita apenas as roles `user` e `assistant` (`StrEnum`). O prompt de sistema é montado no back, e só as últimas 10 mensagens do histórico são enviadas ao modelo.
- Por quê: Se o front pudesse mandar uma mensagem `system` ou `tool`, qualquer um poderia reescrever as instruções do assistente ou fingir um resultado de ferramenta (prompt injection). Limitar o histórico mantém o custo de cada pergunta previsível.
- Trade-off: Em conversas longas, o modelo "esquece" o começo. E o histórico guarda só o texto das respostas, não os resultados das ferramentas, então o modelo precisa buscar os dados de novo quando o usuário volta a um campeão.
- Reavaliar quando: Se as conversas ficarem longas a ponto de o corte atrapalhar, resumir as mensagens antigas em vez de descartá-las.

### 10. Limite de perguntas em memória: por IP e global
- Decisão: A rota do assistente passa por uma dependency que aplica dois limites com janela deslizante: 15 perguntas por hora por IP e 200 perguntas por dia no total. Os dois valores vêm das settings.
- Por quê: A chave do Groq é uma só para todo o site. O limite por IP impede que um usuário gaste a cota de todo mundo; o global fecha o buraco de quem troca de IP (VPN, proxies), porque o estrago máximo por dia fica conhecido. A janela é deslizante para não permitir rajadas na virada da hora. Junto com o prompt restrito ao LoL, impede que o assistente vire um chat genérico grátis.
- Trade-off: Fica em memória, como o cache (ADR 3): o contador zera quando a API reinicia, e com várias instâncias cada uma teria o seu. Quem divide o mesmo IP (rede móvel, empresa) divide também o limite. E IPs que não voltam deixam uma entrada vazia no dicionário até o próximo reinício.
- Reavaliar quando: Se a API tiver mais de uma instância (aí o contador vai para o Redis) ou se o abuso justificar login ou captcha.
- Implementação: `LimitadorDeUso` (`core/limitador.py`) guarda, por chave, uma `deque` com os horários das perguntas (`time.monotonic()`). A mesma classe atende os dois limites: a chave é o IP ou `'global'`. O IP é checado antes do global, para que um IP bloqueado não continue gastando a cota do dia. Não precisa de lock porque o método não tem `await`.

### 11. IP do cliente pelos headers da Cloudflare
- Decisão: O IP usado no limite vem dos headers `True-Client-Ip` ou `Cf-Connecting-Ip`, e não do `X-Forwarded-For`. Localmente, sem esses headers, uso o IP da conexão.
- Por quê: No Render, a API fica atrás de um proxy, então o IP da conexão é o do proxy. O proxy do Render não limpa o `X-Forwarded-For` que chega do cliente, só acrescenta o IP dele, então qualquer um poderia inventar um IP por requisição e burlar o limite. Os headers da Cloudflare, que fica na frente do Render, são preenchidos na borda e não podem ser falsificados pelo cliente.
- Trade-off: Fico acoplado à infraestrutura do Render com a Cloudflare.
- Reavaliar quando: Se mudar de hospedagem, rever de onde vem o IP real.

### V2: servidor MCP

### 12. Servidor MCP público, montado dentro da própria API
- Decisão: As ferramentas viram um servidor MCP (SDK oficial, `MCPServer`), montado em `/mcp` na mesma instância da API, com transporte Streamable HTTP, aberto para qualquer cliente.
- Por quê: Distribuição sem custo de IA: quem conecta o Recall no Claude ou no Cursor usa o próprio modelo, então o site pode ter muito mais usuários sem gastar a cota do Groq. Na mesma instância, o MCP e o site dividem o cache (um campeão buscado no Claude já fica pronto para a biblioteca), e não preciso de um segundo serviço no plano gratuito do Render, que tem 750 horas por mês.
- Trade-off: Mais uma porta aberta na mesma API: um abuso no `/mcp` pesa no processo que atende o site (o que o ADR 14 limita). E o MCP herda o cold start do Render.
- Reavaliar quando: Se o uso do MCP crescer a ponto de disputar recursos com o site, separar em outro serviço.
- Implementação: `criar_servidor_mcp(app)` é uma fábrica: as ferramentas são definidas dentro dela e leem `app.state` pela closure, sem lifespan próprio. O lifespan do FastAPI cria a app MCP (`streamable_http_app()`) e liga o gerenciador de sessões (`session_manager.run()`), porque o lifespan de uma sub-aplicação montada não roda. A app é recriada a cada vez que a API liga, já que o gerenciador só pode rodar uma vez, e os testes ligam a API a cada teste. Por isso o mount em `/`, o último, aponta para `encaminhar_para_o_mcp`, que repassa a requisição ASGI para a app da vez em `app.state.app_mcp`.

### 13. O assistente do site é cliente do próprio servidor MCP
- Decisão: O `AssistenteService` deixou de ter as ferramentas. Ele abre um `Client` do SDK em memória com o servidor MCP (uma vez, no lifespan), pede o cardápio (`tools/list`), converte para o formato da OpenAI e executa com `tools/call`. O loop de tool calling com o Groq continua o mesmo.
- Por quê: Uma fonte única de ferramentas: uma ferramenta nova, como a busca nas notas de patch, aparece ao mesmo tempo no chat do site e no Claude de quem conectar. O assistente não conhece mais o `CampeoesService`, só o LLM e o MCP, e trocar o provedor de IA não mexe nas ferramentas. Em memória, e não pelo `/mcp`, porque o assistente está no mesmo processo: sair pela rede só acrescentaria latência e gastaria o limite do ADR 14.
- Trade-off: Uma camada a mais em cada chamada de ferramenta e uma conversão de formato (MCP → OpenAI). Para depurar, é preciso olhar o protocolo (MCP Inspector) além do LLM.
- Reavaliar quando: Se a latência do protocolo pesar na resposta do chat.
- Implementação: A conversão é direta porque os dois formatos usam JSON Schema: `name`, `description` e `input_schema` viram `function.name`, `function.description` e `function.parameters`. O resultado volta ao modelo como `structured_content` (o `content` de uma lista vem quebrado em um bloco por item); quando `is_error`, vai como `{"erro": ...}`. Validação de argumentos e ferramenta inexistente agora são tratadas pelo servidor; só um JSON malformado é tratado no assistente.

### 14. Proteções do `/mcp`: hosts permitidos e limite por IP
- Decisão: O servidor só atende requisições com o header `Host` da API (`mcp_hosts_permitidos`, nas settings) e só aceita `Origin` de localhost. Cada IP pode fazer 120 chamadas por hora ao `/mcp`.
- Por quê: Conferir o `Host` evita DNS rebinding (um site malicioso apontando o próprio domínio para a API); o SDK já faz isso, mas por padrão só libera localhost, então em produção tudo voltaria 421. O `Origin` só vem de navegador; clientes como o Claude chamam de servidor para servidor, sem ele, e o localhost fica liberado para o MCP Inspector. O limite é maior que o do assistente (15/h) porque não há custo de IA aqui, só chamadas ao Data Dragon, quase sempre resolvidas pelo cache. Cada mensagem do protocolo é um POST: abrir a sessão custa algumas (`initialize`, `tools/list`), e cada ferramenta usada é mais uma.
- Por quê: Conferir o `Host` evita DNS rebinding (um site malicioso apontando o próprio domínio para a API); o SDK já faz isso, mas por padrão só libera localhost, então em produção tudo voltaria 421. O `Origin` só vem de navegador; clientes como o Claude chamam de servidor para servidor, sem ele, e o localhost fica liberado para o MCP Inspector. O limite é maior que o do assistente (15/h) porque não há custo de IA aqui, só chamadas ao Data Dragon, quase sempre resolvidas pelo cache. Cada mensagem do protocolo é um POST: abrir a sessão custa algumas (`initialize`, `tools/list`), e cada ferramenta usada é mais uma.

## Testes

Os testes (`tests/`) usam um Data Dragon falso (`httpx.MockTransport`, em `conftest.py`) que responde como a CDN real e registra cada URL pedida. Assim dá para testar os endpoints, os erros 404/503 e o comportamento dos caches (quantas vezes cada arquivo foi baixado) sem depender da rede.

- **Servidor MCP** (`test_mcp.py`): as ferramentas são chamadas pelo `Client` do SDK em memória, que fala o protocolo inteiro sem HTTP. As proteções (host, limite por IP) são testadas pelo HTTP, porque vivem no transporte.
- **Assistente** (`test_assistente.py`): um LLM falso, com respostas roteirizadas, entra no lugar do `LLMClient` pelo `dependency_overrides`. O resto (cliente MCP, servidor e Data Dragon falso) roda de verdade, então dá para testar o loop de ferramentas sem chamar um modelo.

---

Recall não é endossado pela Riot Games e não reflete as opiniões da Riot Games nem de ninguém oficialmente envolvido na produção ou gestão de League of Legends. League of Legends e Riot Games são marcas comerciais ou marcas registradas da Riot Games, Inc. League of Legends © Riot Games, Inc.
