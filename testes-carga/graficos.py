"""Gera os gráficos (PNG, prontos para os slides) e uma tabela em Markdown
a partir de resultados/resumo.csv.

Uso: python graficos.py   (o executar.py já chama no final)
"""
import csv
import os
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.ticker  # noqa: E402,F401

PASTA = os.path.dirname(os.path.abspath(__file__))
SAIDA = os.path.join(PASTA, "resultados")

PROTOCOLOS = ["rest", "graphql", "soap", "grpc"]
NOMES = {"rest": "REST", "graphql": "GraphQL", "soap": "SOAP", "grpc": "gRPC"}
LINGUAGENS = ["java", "python"]
CORES = {"java": "#257de0", "python": "#f47230"}   # mesma cor para a mesma linguagem em todos os gráficos
ROTULOS = {"java": "Java (Spring Boot)", "python": "Python"}
TEXTO, TEXTO2, GRADE = "#191919", "#666666", "#e6e6e6"

plt.rcParams.update({
    "font.family": "sans-serif", "font.size": 11, "text.color": TEXTO,
    "axes.labelcolor": TEXTO2, "xtick.color": TEXTO2, "ytick.color": TEXTO2,
    "axes.edgecolor": GRADE, "figure.facecolor": "white", "axes.facecolor": "white",
})


def ler(caminho):
    with open(caminho, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def valor(linhas, ling, proto, usuarios, campo, operacao="TOTAL"):
    for l in linhas:
        if (l["linguagem"], l["protocolo"], int(l["usuarios"]), l["operacao"]) == (ling, proto, usuarios, operacao):
            return float(l[campo])
    return None


def fmt(v):
    """Número curto em pt-BR para rótulo de barra."""
    return f"{v:.1f}".replace(".", ",") if v < 10 else f"{v:.0f}"


def barras_agrupadas(ax, linhas, campo, usuarios, operacao="TOTAL", rotulos=False):
    largura = 0.38
    for i, ling in enumerate(LINGUAGENS):
        xs, ys = [], []
        for j, proto in enumerate(PROTOCOLOS):
            v = valor(linhas, ling, proto, usuarios, campo, operacao)
            if v is not None:
                xs.append(j + (i - 0.5) * largura)
                ys.append(v)
        # contorno branco = espaço de 2 px entre barras vizinhas
        ax.bar(xs, ys, width=largura, color=CORES[ling], edgecolor="white", linewidth=2,
               label=ROTULOS[ling], zorder=3)
        if rotulos:
            for x, y in zip(xs, ys):
                ax.annotate(fmt(y), (x, y), xytext=(0, 3), textcoords="offset points",
                            ha="center", va="bottom", fontsize=8.5, color=TEXTO)
    ax.set_xticks(range(len(PROTOCOLOS)), [NOMES[p] for p in PROTOCOLOS])
    ax.grid(axis="y", color=GRADE, linewidth=0.8, zorder=0)
    for lado in ("top", "right", "left"):
        ax.spines[lado].set_visible(False)
    ax.tick_params(axis="both", length=0)


def grafico_por_carga(linhas, campo, titulo, eixo_y, arquivo, log=False):
    cargas = sorted({int(l["usuarios"]) for l in linhas})
    fig, eixos = plt.subplots(1, len(cargas), figsize=(4.2 * len(cargas), 4.6), sharey=True, squeeze=False)
    for ax, carga in zip(eixos[0], cargas):
        barras_agrupadas(ax, linhas, campo, carga, rotulos=log)
        if log:
            # escala logarítmica: sem ela, o pior caso esconde todas as outras barras
            ax.set_yscale("log")
            ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:g}"))
            ax.yaxis.set_minor_formatter(matplotlib.ticker.NullFormatter())
        ax.set_title(f"{carga} usuários simultâneos", fontsize=11, color=TEXTO2)
    eixos[0][0].set_ylabel(eixo_y)
    fig.suptitle(titulo, x=0.01, ha="left", fontsize=14, fontweight="bold")
    h, l = eixos[0][0].get_legend_handles_labels()
    fig.legend(h, l, loc="upper right", ncol=2, frameon=False)
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    fig.savefig(os.path.join(SAIDA, arquivo), dpi=150)
    plt.close(fig)


def grafico_tamanho(linhas, arquivo):
    carga = min(int(l["usuarios"]) for l in linhas)
    fig, ax = plt.subplots(figsize=(7.5, 4.6))
    barras_agrupadas(ax, linhas, "bytes_resposta", carga, operacao="MusicasDaPlaylist", rotulos=True)
    ax.set_ylabel("bytes por resposta")
    fig.suptitle("Tamanho da resposta: músicas de uma playlist (10 músicas)", x=0.01, ha="left",
                 fontsize=14, fontweight="bold")
    fig.legend(*ax.get_legend_handles_labels(), loc="upper right", ncol=2, frameon=False,
               bbox_to_anchor=(1, 0.93))
    fig.tight_layout(rect=(0, 0, 1, 0.86))
    fig.savefig(os.path.join(SAIDA, arquivo), dpi=150)
    plt.close(fig)


def tabela_markdown(linhas, arquivo):
    tot = [l for l in linhas if l["operacao"] == "TOTAL"]
    tot.sort(key=lambda l: (int(l["usuarios"]), l["linguagem"], PROTOCOLOS.index(l["protocolo"])))
    out = ["| Usuários | Linguagem | Protocolo | Req/s | Média (ms) | p95 (ms) | p99 (ms) | Falhas | Requisições |",
           "|---:|---|---|---:|---:|---:|---:|---:|---:|"]
    for l in tot:
        out.append(f"| {l['usuarios']} | {l['linguagem'].capitalize()} | {NOMES[l['protocolo']]} | {l['req_por_s']} | "
                   f"{l['media_ms']} | {l['p95_ms']:g} | {l['p99_ms']:g} | {l['falhas']} | {l['requisicoes']} |")
    with open(os.path.join(SAIDA, arquivo), "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")


def gerar(caminho=os.path.join(SAIDA, "resumo.csv")):
    linhas = ler(caminho)
    for l in linhas:
        l["p95_ms"], l["p99_ms"] = float(l["p95_ms"]), float(l["p99_ms"])
    grafico_por_carga(linhas, "req_por_s", "Vazão (maior é melhor)", "requisições por segundo", "vazao.png")
    grafico_por_carga(linhas, "media_ms", "Tempo de resposta médio (menor é melhor; escala logarítmica)",
                      "milissegundos", "latencia-media.png", log=True)
    grafico_por_carga(linhas, "p95_ms", "Tempo de resposta p95 (menor é melhor; escala logarítmica)",
                      "milissegundos", "latencia-p95.png", log=True)
    grafico_tamanho(linhas, "tamanho-resposta.png")
    tabela_markdown(linhas, "resumo.md")
    print(f"Gráficos e tabela salvos em {SAIDA}")


if __name__ == "__main__":
    gerar(*sys.argv[1:])
