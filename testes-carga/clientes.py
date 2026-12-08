"""Clientes dos 4 protocolos com AS MESMAS operações.

Cada cliente expõe:
    criar_usuario(nome, idade) -> id
    criar_musica(nome, artista) -> id
    criar_playlist(nome, usuario_id, musica_ids) -> id
    buscar_usuario(id)
    musicas_da_playlist(id)

Os clientes HTTP (REST, GraphQL, SOAP) recebem uma sessão: a do Locust durante
o teste (que mede o tempo) ou uma requests.Session na hora de popular os dados.
O cliente gRPC mede o próprio tempo e avisa o Locust pelo evento "request".
"""
import os
import sys
import time
import xml.etree.ElementTree as ET

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "python", "grpc"))  # catalogo_pb2 (mesmo .proto do Java)

# nome -> (protocolo, endereço)
ALVOS = {
    "java-rest":      ("rest",    "http://127.0.0.1:9081"),
    "java-graphql":   ("graphql", "http://127.0.0.1:9082"),
    "java-soap":      ("soap",    "http://127.0.0.1:9083"),
    "java-grpc":      ("grpc",    "127.0.0.1:9090"),
    "python-rest":    ("rest",    "http://127.0.0.1:8001"),
    "python-graphql": ("graphql", "http://127.0.0.1:8002"),
    "python-soap":    ("soap",    "http://127.0.0.1:8003"),
    "python-grpc":    ("grpc",    "127.0.0.1:50051"),
}


class ErroServico(Exception):
    pass


class ClienteHttp:
    """Base: faz a chamada, valida e marca sucesso/falha no Locust."""

    def __init__(self, sessao, base, locust=False):
        self.http = sessao
        self.base = base
        self.locust = locust

    def _chamar(self, metodo, nome, url, validar, **kw):
        if self.locust:
            with self.http.request(metodo, url, name=nome, catch_response=True, **kw) as r:
                try:
                    dados = validar(r)
                except Exception as e:  # noqa: BLE001
                    r.failure(str(e)[:200])
                    return None
                r.success()
                return dados
        r = self.http.request(metodo, url, **kw)
        return validar(r)


# ---------------------------------------------------------------- REST
class ClienteRest(ClienteHttp):
    @staticmethod
    def _json(r):
        if not 200 <= r.status_code < 300:
            raise ErroServico(f"HTTP {r.status_code}")
        return r.json() if r.text else None

    def criar_usuario(self, nome, idade):
        return self._chamar("POST", "CriarUsuario", f"{self.base}/api/usuarios", self._json,
                            json={"nome": nome, "idade": idade})["id"]

    def criar_musica(self, nome, artista):
        d = self._chamar("POST", "CriarMusica", f"{self.base}/api/musicas", self._json,
                         json={"nome": nome, "artista": artista})
        return d and d["id"]

    def criar_playlist(self, nome, usuario_id, musica_ids):
        return self._chamar("POST", "CriarPlaylist", f"{self.base}/api/playlists", self._json,
                            json={"nome": nome, "usuarioId": usuario_id, "musicaIds": musica_ids})["id"]

    def buscar_usuario(self, id):
        return self._chamar("GET", "BuscarUsuario", f"{self.base}/api/usuarios/{id}", self._json)

    def musicas_da_playlist(self, id):
        return self._chamar("GET", "MusicasDaPlaylist", f"{self.base}/api/playlists/{id}/musicas", self._json)


# ---------------------------------------------------------------- GraphQL
class ClienteGraphql(ClienteHttp):
    def _gql(self, nome, query, variables, campo):
        def validar(r):
            if r.status_code != 200:
                raise ErroServico(f"HTTP {r.status_code}")
            j = r.json()
            if j.get("errors"):
                raise ErroServico(j["errors"][0].get("message", "erro GraphQL"))
            return j["data"][campo]
        return self._chamar("POST", nome, f"{self.base}/graphql", validar,
                            json={"query": query, "variables": variables})

    def criar_usuario(self, nome, idade):
        return int(self._gql("CriarUsuario", "mutation ($i: UsuarioInput!) { criarUsuario(input: $i) { id } }",
                             {"i": {"nome": nome, "idade": idade}}, "criarUsuario")["id"])

    def criar_musica(self, nome, artista):
        d = self._gql("CriarMusica", "mutation ($i: MusicaInput!) { criarMusica(input: $i) { id } }",
                      {"i": {"nome": nome, "artista": artista}}, "criarMusica")
        return d and int(d["id"])

    def criar_playlist(self, nome, usuario_id, musica_ids):
        return int(self._gql("CriarPlaylist", "mutation ($i: PlaylistInput!) { criarPlaylist(input: $i) { id } }",
                             {"i": {"nome": nome, "usuarioId": usuario_id, "musicaIds": musica_ids}},
                             "criarPlaylist")["id"])

    def buscar_usuario(self, id):
        return self._gql("BuscarUsuario", "query ($id: ID!) { usuario(id: $id) { id nome idade } }",
                         {"id": id}, "usuario")

    def musicas_da_playlist(self, id):
        return self._gql("MusicasDaPlaylist",
                         "query ($id: ID!) { musicasDaPlaylist(playlistId: $id) { id nome artista } }",
                         {"id": id}, "musicasDaPlaylist")


# ---------------------------------------------------------------- SOAP
NS_ENV = "http://schemas.xmlsoap.org/soap/envelope/"
NS_ST = "http://example.com/demo/streaming"


class ClienteSoap(ClienteHttp):
    def _soap(self, op, corpo_xml):
        envelope = (f'<soapenv:Envelope xmlns:soapenv="{NS_ENV}" xmlns:st="{NS_ST}"><soapenv:Body>'
                    f'<st:{op}Request>{corpo_xml}</st:{op}Request></soapenv:Body></soapenv:Envelope>')

        def validar(r):
            corpo = ET.fromstring(r.content)
            resposta = corpo.find(f"{{{NS_ENV}}}Body")[0]
            if resposta.tag.endswith("Fault"):
                raise ErroServico(resposta.findtext("faultstring") or "SOAP Fault")
            if r.status_code != 200:
                raise ErroServico(f"HTTP {r.status_code}")
            return resposta
        return self._chamar("POST", op, f"{self.base}/ws", validar, data=envelope.encode("utf-8"),
                            headers={"Content-Type": "text/xml; charset=utf-8", "SOAPAction": '""'})

    @staticmethod
    def _id(resposta):
        return int(resposta.find(f".//{{{NS_ST}}}id").text)

    def criar_usuario(self, nome, idade):
        return self._id(self._soap("CriarUsuario", f"<st:nome>{nome}</st:nome><st:idade>{idade}</st:idade>"))

    def criar_musica(self, nome, artista):
        r = self._soap("CriarMusica", f"<st:nome>{nome}</st:nome><st:artista>{artista}</st:artista>")
        return r is not None and self._id(r)

    def criar_playlist(self, nome, usuario_id, musica_ids):
        musicas = "".join(f"<st:musicaId>{m}</st:musicaId>" for m in musica_ids)
        return self._id(self._soap("CriarPlaylist",
                                   f"<st:nome>{nome}</st:nome><st:usuarioId>{usuario_id}</st:usuarioId>{musicas}"))

    def buscar_usuario(self, id):
        return self._soap("BuscarUsuario", f"<st:id>{id}</st:id>")

    def musicas_da_playlist(self, id):
        return self._soap("MusicasDaPlaylist", f"<st:id>{id}</st:id>")


# ---------------------------------------------------------------- gRPC
class ClienteGrpc:
    def __init__(self, endereco, eventos=None):
        import grpc
        from google.protobuf import empty_pb2  # noqa: F401  (registra o tipo Empty)

        import catalogo_pb2 as pb
        import catalogo_pb2_grpc as pb_grpc
        self.pb = pb
        self.grpc = grpc
        self.canal = grpc.insecure_channel(endereco)
        self.stub = pb_grpc.CatalogoStub(self.canal)
        self.eventos = eventos  # environment.events do Locust (None ao popular dados)

    def _chamar(self, nome, metodo, req):
        inicio = time.perf_counter()
        resposta, erro = None, None
        try:
            resposta = getattr(self.stub, metodo)(req, timeout=30)
        except self.grpc.RpcError as e:
            erro = ErroServico(f"{e.code().name}: {e.details()}")
        if self.eventos is None:
            if erro:
                raise erro
            return resposta
        self.eventos.request.fire(
            request_type="gRPC", name=nome,
            response_time=(time.perf_counter() - inicio) * 1000,
            response_length=resposta.ByteSize() if resposta is not None else 0,
            exception=erro, context={},
        )
        return resposta

    def criar_usuario(self, nome, idade):
        return self._chamar("CriarUsuario", "CriarUsuario", self.pb.UsuarioRequest(nome=nome, idade=idade)).id

    def criar_musica(self, nome, artista):
        r = self._chamar("CriarMusica", "CriarMusica", self.pb.MusicaRequest(nome=nome, artista=artista))
        return r is not None and r.id

    def criar_playlist(self, nome, usuario_id, musica_ids):
        return self._chamar("CriarPlaylist", "CriarPlaylist", self.pb.PlaylistRequest(
            nome=nome, usuario_id=usuario_id, musica_ids=musica_ids)).id

    def buscar_usuario(self, id):
        return self._chamar("BuscarUsuario", "BuscarUsuario", self.pb.IdRequest(id=id))

    def musicas_da_playlist(self, id):
        return self._chamar("MusicasDaPlaylist", "ListarMusicasDaPlaylist", self.pb.IdRequest(id=id))


def criar_cliente(alvo, sessao=None, locust=False, eventos=None):
    protocolo, endereco = ALVOS[alvo]
    if protocolo == "grpc":
        return ClienteGrpc(endereco, eventos)
    classe = {"rest": ClienteRest, "graphql": ClienteGraphql, "soap": ClienteSoap}[protocolo]
    return classe(sessao, endereco, locust)
