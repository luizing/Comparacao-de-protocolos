"""Roda o teste de carga do Locust contra as 8 versões, em vários níveis de carga,
e junta tudo em resultados/resumo.csv. No fim gera os gráficos (graficos.py).

Antes, suba os servidores com rodar-tudo.bat (na raiz).

Uso:
    python executar.py                          # padrão: cargas 10,50,100 e 30 s cada
    python executar.py --cargas 10,50 --duracao 20
    python executar.py --alvos java-rest,python-rest
"""
import argparse
import csv
import os
import socket
import subprocess
import sys
import time
from urllib.parse import urlparse

from clientes import ALVOS

PASTA = os.path.dirname(os.path.abspath(__file__))
SAIDA = os.path.join(PASTA, "resultados")


def no_ar(endereco):
    if "://" in endereco:
        u = urlparse(endereco)
        host, porta = u.hostname, u.port
    else:
        host, porta = endereco.rsplit(":", 1)
    try:
        with socket.create_connection((host, int(porta)), timeout=2):
            return True
    except OSError:
        return False


def rodar_locust(alvo, usuarios, duracao, prefixo):
    cmd = [sys.executable, "-m", "locust", "-f", os.path.join(PASTA, "locustfile.py"),
           "--headless", "-u", str(usuarios), "-r", str(usuarios), "-t", f"{duracao}s",
           "--only-summary", "--loglevel", "ERROR"]
    if prefixo:
        cmd += ["--csv", prefixo]
    env = dict(os.environ, ALVO=alvo, PYTHONIOENCODING="utf-8")
    r = subprocess.run(cmd, cwd=PASTA, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
    # o Locust sai com código 1 quando houve falhas; isso é registrado, não é erro do script
    if r.returncode not in (0, 1):
        print(r.stdout[-2000:], r.stderr[-2000:])
        raise RuntimeError(f"Locust falhou para {alvo}")


def num(v):
    """O Locust escreve N/A quando não houve requisições."""
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def ler_stats(prefixo):
    """Linhas por operação + a linha 'Aggregated' do CSV do Locust."""
    with open(f"{prefixo}_stats.csv", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cargas", default="10,50,100", help="usuários simultâneos, separados por vírgula")
    ap.add_argument("--duracao", type=int, default=30, help="segundos de cada medição")
    ap.add_argument("--aquecimento", type=int, default=10, help="segundos de aquecimento (não medidos)")
    ap.add_argument("--alvos", default=",".join(ALVOS), help="versões a testar")
    args = ap.parse_args()

    cargas = [int(c) for c in args.cargas.split(",")]
    alvos = [a for a in args.alvos.split(",") if a]
    os.makedirs(os.path.join(SAIDA, "locust"), exist_ok=True)

    fora = [a for a in alvos if not no_ar(ALVOS[a][1])]
    if fora:
        print(f"Fora do ar (serão puladas): {', '.join(fora)}. Rode o rodar-tudo.bat antes.")
    alvos = [a for a in alvos if a not in fora]
    if not alvos:
        sys.exit(1)

    total = len(alvos) * (len(cargas) * args.duracao + args.aquecimento)
    print(f"{len(alvos)} versões x {len(cargas)} cargas: cerca de {total // 60 + 1} min.\n")

    linhas = []
    for alvo in alvos:
        linguagem, protocolo = alvo.split("-")
        # aquecimento: o Java (JIT) e as conexões ficam prontos antes de medir
        print(f"[{alvo}] aquecendo {args.aquecimento}s...", flush=True)
        rodar_locust(alvo, 10, args.aquecimento, None)
        for carga in cargas:
            print(f"[{alvo}] {carga} usuários por {args.duracao}s...", end=" ", flush=True)
            prefixo = os.path.join(SAIDA, "locust", f"{alvo}-{carga}")
            inicio = time.time()
            rodar_locust(alvo, carga, args.duracao, prefixo)
            for s in ler_stats(prefixo):
                linhas.append({
                    "linguagem": linguagem, "protocolo": protocolo, "usuarios": carga,
                    "operacao": "TOTAL" if s["Name"] == "Aggregated" else s["Name"],
                    "requisicoes": int(s["Request Count"]),
                    "falhas": int(s["Failure Count"]),
                    "req_por_s": round(num(s["Requests/s"]), 1),
                    "media_ms": round(num(s["Average Response Time"]), 2),
                    "mediana_ms": num(s["Median Response Time"]),
                    "p95_ms": num(s["95%"]),
                    "p99_ms": num(s["99%"]),
                    "bytes_resposta": round(num(s["Average Content Size"]), 1),
                })
            tot = linhas[-1]
            print(f"{tot['req_por_s']} req/s, média {tot['media_ms']} ms, p95 {tot['p95_ms']} ms, "
                  f"falhas {tot['falhas']} ({time.time() - inicio:.0f}s)")

    caminho = os.path.join(SAIDA, "resumo.csv")
    with open(caminho, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(linhas[0]))
        w.writeheader()
        w.writerows(linhas)
    print(f"\nResumo salvo em {caminho}")

    import graficos
    graficos.gerar(caminho)


if __name__ == "__main__":
    main()
