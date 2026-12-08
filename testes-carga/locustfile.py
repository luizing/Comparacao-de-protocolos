"""Cenário de carga, IGUAL para todos os protocolos e linguagens.

O alvo vem da variável de ambiente ALVO (ex.: java-rest, python-grpc).
Normalmente quem roda isto é o executar.py; para ver a interface web do Locust:
    set ALVO=java-rest
    locust -f locustfile.py

Cada usuário simulado repete, com pausa de 0 a 0,1 s entre as tarefas:
    4x  MusicasDaPlaylist   (consulta pedida no enunciado; devolve ~10 músicas)
    3x  BuscarUsuario       (leitura de um registro pequeno)
    1x  CriarMusica         (escrita)
"""
import os
import random

import grpc.experimental.gevent as grpc_gevent

grpc_gevent.init_gevent()  # gRPC precisa disto para funcionar com o gevent do Locust

import requests  # noqa: E402
from locust import FastHttpUser, User, between, events  # noqa: E402

from clientes import ALVOS, criar_cliente  # noqa: E402

ALVO = os.environ.get("ALVO", "java-rest")
PROTOCOLO, ENDERECO = ALVOS[ALVO]

# dados criados antes do teste (ids reais devolvidos pelo servidor)
DADOS = {"usuarios": [], "musicas": [], "playlists": []}
N_USUARIOS, N_MUSICAS, N_PLAYLISTS, MUSICAS_POR_PLAYLIST = 10, 50, 20, 10


@events.test_start.add_listener
def popular_dados(environment, **_):
    """Cria usuários, músicas e playlists pelo próprio protocolo testado."""
    cliente = criar_cliente(ALVO, sessao=requests.Session())
    DADOS["usuarios"] = [cliente.criar_usuario(f"Usuario {i}", 20 + i) for i in range(N_USUARIOS)]
    DADOS["musicas"] = [cliente.criar_musica(f"Musica {i}", f"Artista {i % 7}") for i in range(N_MUSICAS)]
    DADOS["playlists"] = [
        cliente.criar_playlist(f"Playlist {i}", random.choice(DADOS["usuarios"]),
                               random.sample(DADOS["musicas"], MUSICAS_POR_PLAYLIST))
        for i in range(N_PLAYLISTS)
    ]


# As mesmas tarefas, com os mesmos pesos, para qualquer protocolo.
def musicas_da_playlist(user):
    user.cliente.musicas_da_playlist(random.choice(DADOS["playlists"]))


def buscar_usuario(user):
    user.cliente.buscar_usuario(random.choice(DADOS["usuarios"]))


def criar_musica(user):
    user.cliente.criar_musica("Nova musica", "Artista")


TAREFAS = {musicas_da_playlist: 4, buscar_usuario: 3, criar_musica: 1}
PAUSA = between(0, 0.1)


if PROTOCOLO == "grpc":
    class UsuarioGrpc(User):
        tasks = TAREFAS
        wait_time = PAUSA

        def on_start(self):
            self.cliente = criar_cliente(ALVO, eventos=self.environment.events)

        def on_stop(self):
            self.cliente.canal.close()
else:
    class UsuarioHttp(FastHttpUser):
        host = ENDERECO
        tasks = TAREFAS
        wait_time = PAUSA

        def on_start(self):
            self.cliente = criar_cliente(ALVO, sessao=self.client, locust=True)
