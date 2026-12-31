#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Valida as listas geradas antes de commitar/publicar.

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
SEM_EPG = LISTAS / "sem-epg"
POR_CATEGORIA = LISTAS / "por-categoria"

MINIMOS = {
    "Brasil-PT-BR-Oficial-Publico.m3u": 20,
    "Brasil-PT-BR-Portais-Oficiais.m3u": 50,
    "Brasil-PT-BR-Ampliada.m3u": 200,
    "Radios-PT-BR.m3u": 1,
}
PRINCIPAIS_TV = [k for k in MINIMOS if k != "Radios-PT-BR.m3u"]
PREFIXOS_DIRETIVA = ("#EXTVLCOPT", "#KODIPROP", "#EXTHTTP")


def validar_lista(caminho: Path, minimo: int = 1, exigir_epg: bool = False) -> list[str]:
    erros: list[str] = []
    if not caminho.is_file():
        return [f"{caminho.relative_to(ROOT)} não existe"]
    texto = caminho.read_text(encoding="utf-8")
    linhas = texto.splitlines()
    primeira = linhas[0] if linhas else ""
    if not primeira.startswith("#EXTM3U"):
        erros.append(f"{caminho.name}: primeira linha não é #EXTM3U")
    if exigir_epg and f'url-tvg="{m.EPG_URL}"' not in primeira:
        erros.append(f"{caminho.name}: cabeçalho sem url-tvg apontando para o EPG")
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


def main() -> int:
    erros: list[str] = []

    for nome, minimo in MINIMOS.items():
        caminho = LISTAS / nome
        erros += validar_lista(caminho, minimo, exigir_epg=nome in PRINCIPAIS_TV)
        if erros:
            continue
        if nome not in PRINCIPAIS_TV:
            # Rádios não têm contraparte sem EPG.
            continue

        # Contraparte sem EPG: mesmo conteúdo, só o cabeçalho muda.
        sem = SEM_EPG / nome
        if not sem.is_file():
            erros.append(f"sem-epg/{nome} não existe")
        else:
            com_txt = caminho.read_text(encoding="utf-8")
            sem_txt = sem.read_text(encoding="utf-8")
            if sem_txt.split("\n", 1)[0] != "#EXTM3U":
                erros.append(f"sem-epg/{nome}: cabeçalho deveria ser #EXTM3U puro")
            if com_txt.split("\n", 1)[1] != sem_txt.split("\n", 1)[1]:
                erros.append(f"sem-epg/{nome}: conteúdo difere da versão com EPG")
            erros += validar_lista(sem, minimo, exigir_epg=False)

    categorias = sorted(POR_CATEGORIA.glob("*.m3u")) if POR_CATEGORIA.is_dir() else []
    if not categorias:
        erros.append("nenhuma lista por categoria encontrada")
    for cat in categorias:
        erros += validar_lista(cat, 1, exigir_epg=True)
        sem = SEM_EPG / cat.name
        if not sem.is_file():
            erros.append(f"sem-epg/{cat.name} não existe")
            continue
        if cat.read_text(encoding="utf-8").split("\n", 1)[1] != sem.read_text(encoding="utf-8").split("\n", 1)[1]:
            erros.append(f"sem-epg/{cat.name}: conteúdo difere da versão com EPG")

    try:
        dados = json.loads((ROOT / "listas.json").read_text(encoding="utf-8"))
        for chave in ("listas_principais", "listas_por_categoria", "epg"):
            if chave not in dados:
                erros.append(f"listas.json: campo {chave!r} ausente")
    except (OSError, ValueError) as exc:
        erros.append(f"listas.json inválido: {exc}")

    index = ROOT / "index.html"
    if not index.is_file():
        erros.append("index.html não existe")
    elif m.EPG_URL not in index.read_text(encoding="utf-8"):
        erros.append("index.html não contém o link do EPG")

    if erros:
        print("VALIDAÇÃO FALHOU:")
        for e in erros[:50]:
            print(f"  - {e}")
        if len(erros) > 50:
            print(f"  ... e mais {len(erros) - 50} erro(s)")
        return 1
    total = sum(len(m.parse_m3u_file(LISTAS / n)) for n in MINIMOS)
    print(f"OK: validação passou ({len(MINIMOS)} listas principais, {len(categorias)} categorias, {total} entradas principais)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
