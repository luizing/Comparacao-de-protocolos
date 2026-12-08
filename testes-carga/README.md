# Testes de carga (Locust)

O mesmo cenário roda contra as 8 versões (4 protocolos × Java/Python), em vários níveis de carga.

## Como rodar

1. Suba os servidores com `rodar-tudo.bat`, na raiz.
2. Dê dois cliques em `rodar-testes.bat`, também na raiz.

O padrão é 10, 50 e 100 usuários simultâneos, com 30 s de medição cada e 10 s de aquecimento antes de cada versão. Isso leva cerca de 14 minutos. Opções:

```
rodar-testes.bat --cargas 10,50 --duracao 20
rodar-testes.bat --alvos java-grpc,python-grpc
```

Os resultados ficam em `testes-carga/resultados/`:

| Arquivo | Conteúdo |
|---|---|
| `vazao.png` | requisições por segundo |
| `latencia-media.png`, `latencia-p95.png` | tempo de resposta médio e percentil 95 |
| `tamanho-resposta.png` | bytes de uma resposta "músicas da playlist" em cada protocolo |
| `resumo.md` / `resumo.csv` | tabela com todos os números, inclusive por operação |
| `locust/` | CSVs brutos do Locust |

Os resultados usados nos slides (Ryzen 5 4600G, 24 GB, Windows 11; cargas 10, 50 e 100, 30 s cada) estão em `resultados-oficiais/`.

Para refazer só os gráficos a partir do `resumo.csv`: `python graficos.py`.

## Cenário (igual para todos)

Antes de medir, o teste cria pelo próprio protocolo 10 usuários, 50 músicas e 20 playlists de 10 músicas cada. Cada usuário simulado então repete, com pausa aleatória de 0 a 0,1 s:

| Peso | Operação | Por quê |
|---:|---|---|
| 4 | Músicas de uma playlist | consulta pedida no enunciado; resposta com uma lista |
| 3 | Buscar usuário | leitura de um registro pequeno |
| 1 | Criar música | escrita |

- **REST, GraphQL e SOAP** usam o `FastHttpUser` do Locust.
- **gRPC** usa um cliente próprio (`clientes.py`) que registra cada chamada no Locust. O tamanho registrado é o da mensagem protobuf.

## Limitações (vale citar na análise)

- Gerador de carga e servidores rodam **na mesma máquina** e disputam a CPU. Com muitos usuários, o próprio Locust (um processo só) pode virar o gargalo.
- **Python** roda com um único processo do uvicorn (sem `--workers`). **Java** usa o pool de threads do Tomcat/Netty. A diferença de concorrência pesa mais que a linguagem em si.
- O banco é **em memória** (H2 no Java, SQLite no Python), então o tempo de acesso a dados é pequeno e o custo do protocolo (serialização e parsing) aparece mais.
- Os valores variam de máquina para máquina. O que vale comparar é a **relação** entre os protocolos.
