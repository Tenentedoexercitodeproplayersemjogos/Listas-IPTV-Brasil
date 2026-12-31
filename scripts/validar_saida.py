#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Valida as listas geradas antes de commitar/publicar.

Estrutura validada:
- Padrão (raiz de listas-prontas/ e por-categoria/): #EXTM3U sem EPG no cabeçalho.
- com-epg/ (espelhando a raiz e por-categoria/): mesmas entradas, cabeçalho com URL do EPG.
- Radios-PT-BR.m3u: apenas versão padrão (rádios não têm EPG).

Uso:
    python3 scripts/validar_saida.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import m3u_core as m  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
LISTAS = ROOT / "listas-prontas"
POR_CATEGORIA = LISTAS / "por-categoria"
COM_EPG = LISTAS / "com-epg"
COM_EPG_CATEGORIA = COM_EPG / "por-categoria"

MINIMOS = {
    "Brasil-PT-BR-Oficial-Publico.m3u": 20,
    "Brasil-PT-BR-Portais-Oficiais.m3u": 50,
    "Brasil-PT-BR-Completa.m3u": 200,
    "Radios-PT-BR.m3u": 1,
}
PRINCIPAIS_TV = [k for k in MINIMOS if k != "Radios-PT-BR.m3u"]
PREFIXOS_DIRETIVA = ("#EXTVLCOPT", "#KODIPROP", "#EXTHTTP")


def validar_lista(caminho: Path, minimo: int = 1, exigir_epg: bool = False,
                  proibir_epg: bool = False) -> list[str]:
    erros: list[str] = []
    if not caminho.is_file():
        return [f"{caminho.relative_to(ROOT)} não existe"]
    texto = caminho.read_text(encoding="utf-8")
    linhas = texto.splitlines()
    primeira = linhas[0] if linhas else ""
    if not primeira.startswith("#EXTM3U"):
        erros.append(f"{caminho.name}: primeira linha não é #EXTM3U")
    if exigir_epg:
        if f'url-tvg="{m.EPG_URL}"' not in primeira:
            erros.append(f"{caminho.name}: cabeçalho sem url-tvg apontando para o EPG")
        if f'x-tvg-url="{m.EPG_URL}"' not in primeira:
            erros.append(f"{caminho.name}: cabeçalho sem x-tvg-url apontando para o EPG")
    if proibir_epg and primeira != "#EXTM3U":
        erros.append(f"{caminho.name}: versão padrão deveria ter cabeçalho #EXTM3U puro (sem EPG)")
    entradas = m.parse_m3u_file(caminho)
    if len(entradas) < minimo:
        erros.append(f"{caminho.name}: apenas {len(entradas)} entradas (mínimo {minimo})")
    urls: set[str] = set()
    for e in entradas:
        nome = e.name.strip()
        if not nome:
            erros.append(f"{caminho.name}: entrada sem nome ({e.url[:60]})")
        if not e.url.strip():
            erros.append(f"{caminho.name}: entrada sem URL ({nome})")
        if not e.get("tvg-id"):
            erros.append(f"{caminho.name}: entrada sem tvg-id ({nome})")
        chave = m.url_dedup_key(e.url)
        if chave in urls:
            erros.append(f"{caminho.name}: URL duplicada ({nome})")
        urls.add(chave)
        for d in e.directives or []:
            if not d.startswith(PREFIXOS_DIRETIVA):
                erros.append(f"{caminho.name}: diretiva suspeita em {nome}: {d[:60]}")
    return erros


def validar_par(padrao: Path, com_epg: Path, minimo: int = 1) -> list[str]:
    """Valida a versão padrão (sem EPG) e a com EPG, conferindo que só o cabeçalho muda."""
    erros = validar_lista(padrao, minimo, proibir_epg=True)
    if not com_epg.is_file():
        return erros + [f"{com_epg.relative_to(ROOT)} não existe"]
    erros += validar_lista(com_epg, minimo, exigir_epg=True)
    if erros:
        return erros
    corpo_padrao = padrao.read_text(encoding="utf-8").split("\n", 1)[1]
    corpo_epg = com_epg.read_text(encoding="utf-8").split("\n", 1)[1]
    if corpo_padrao != corpo_epg:
        erros.append(f"{com_epg.relative_to(ROOT)}: conteúdo difere da versão padrão")
    return erros


def main() -> int:
    erros: list[str] = []

    for nome, minimo in MINIMOS.items():
        caminho = LISTAS / nome
        if nome in PRINCIPAIS_TV:
            erros += validar_par(caminho, COM_EPG / nome, minimo)
        else:
            erros += validar_lista(caminho, minimo, proibir_epg=True)

    categorias = sorted(POR_CATEGORIA.glob("*.m3u")) if POR_CATEGORIA.is_dir() else []
    if not categorias:
        erros.append("nenhuma lista por categoria encontrada")
    for cat in categorias:
        erros += validar_par(cat, COM_EPG_CATEGORIA / cat.name, 1)

    # Garante que não há versões com EPG órfãs nas pastas.
    if COM_EPG.is_dir():
        esperados_principais = set(PRINCIPAIS_TV)
        for arq in COM_EPG.glob("*.m3u"):
            if arq.name not in esperados_principais:
                erros.append(f"com-epg/{arq.name}: versão com EPG sem lista principal correspondente")
    if COM_EPG_CATEGORIA.is_dir():
        nomes_cat = {c.name for c in categorias}
        for arq in COM_EPG_CATEGORIA.glob("*.m3u"):
            if arq.name not in nomes_cat:
                erros.append(f"com-epg/por-categoria/{arq.name}: versão com EPG sem categoria correspondente")

    if (LISTAS / "sem-epg").exists():
        erros.append("listas-prontas/sem-epg/ é estrutura antiga e não deve existir (o padrão agora é sem EPG)")

    try:
        dados = json.loads((ROOT / "listas.json").read_text(encoding="utf-8"))
        for chave in ("listas_principais", "listas_por_categoria", "epg"):
            if chave not in dados:
                erros.append(f"listas.json: campo {chave!r} ausente")
        for item in dados.get("listas_principais", []):
            if item.get("arquivo") in PRINCIPAIS_TV:
                if not item.get("url_com_epg_raw"):
                    erros.append(f"listas.json: {item.get('arquivo')} sem url_com_epg_raw")
                if not item.get("url_raw"):
                    erros.append(f"listas.json: {item.get('arquivo')} sem url_raw")
    except (OSError, ValueError) as exc:
        erros.append(f"listas.json inválido: {exc}")

    index = ROOT / "index.html"
    if not index.is_file():
        erros.append("index.html não existe")
    else:
        html = index.read_text(encoding="utf-8")
        if m.EPG_URL not in html:
            erros.append("index.html não contém o link do EPG")
        if "Lista Completa" not in html:
            erros.append("index.html não menciona a Lista Completa")

    if erros:
        print("VALIDAÇÃO FALHOU:")
        for e in erros[:50]:
            print(f"  - {e}")
        if len(erros) > 50:
            print(f"  ... e mais {len(erros) - 50} erro(s)")
        return 1
    total = sum(len(m.parse_m3u_file(LISTAS / n)) for n in MINIMOS)
    print(f"OK: validação passou ({len(MINIMOS)} listas principais, {len(categorias)} categorias, {total} entradas principais; padrão sem EPG + com-epg conferem)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
