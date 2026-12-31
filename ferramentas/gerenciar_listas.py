#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CLI para gerenciar listas geradas: resumo, validar, filtrar, deduplicar, buscar."""
from __future__ import annotations
import sys, json, re
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
from m3u_core import parse_m3u_file, write_m3u, url_dedup_key, is_direct_stream, is_youtube

LISTAS_DIR = Path(__file__).parent.parent / "listas-prontas"

def cmd_resumo(_):
    for f in sorted(LISTAS_DIR.glob("*.m3u")):
        es = parse_m3u_file(f)
        streams = sum(1 for e in es if is_direct_stream(e.url))
        portals = sum(1 for e in es if is_youtube(e.url))
        print(f"{f.name:45}  total={len(es):4}  streams={streams:4}  portals={portals:4}")

def cmd_validar(args):
    f = LISTAS_DIR / args[0] if args else LISTAS_DIR / "Brasil-PT-BR-Completa.m3u"
    es = parse_m3u_file(f)
    print(f"Validando {f.name} ({len(es)} entradas)...")
    seen = {}
    for e in es:
        k = url_dedup_key(e.url)
        if k in seen:
            print(f"  DUP URL: {e.name} == {seen[k].name}")
        seen[k] = e
    for e in es:
        if not e.get("tvg-id"):
            print(f"  MISSING tvg-id: {e.name}")
        if not e.get("group-title"):
            print(f"  MISSING group-title: {e.name}")
    print("  OK")

def cmd_filtrar(args):
    if len(args) < 3:
        print("Uso: filtrar <arquivo.m3u> <campo> <valor> [saida.m3u]")
        return
    arq, campo, valor, *resto = args
    f = LISTAS_DIR / arq
    out = LISTAS_DIR / (resto[0] if resto else f"filtrado-{arq}")
    es = parse_m3u_file(f)
    kept = [e for e in es if valor.lower() in e.get(campo, "").lower()]
    rows = [{"name": e.name, "url": e.url, "attrs": e.attrs} for e in kept]
    write_m3u(out, rows)
    print(f"  {len(kept)}/{len(es)} -> {out.name}")

def cmd_buscar(args):
    if not args:
        print("Uso: buscar <termo> [arquivo.m3u]")
        return
    termo = args[0].lower()
    alvo = args[1] if len(args) > 1 else None
    files = [LISTAS_DIR / alvo] if alvo else sorted(LISTAS_DIR.glob("*.m3u"))
    for f in files:
        es = parse_m3u_file(f)
        hits = [e for e in es if termo in e.name.lower() or termo in e.url.lower() or termo in e.get("group-title","").lower()]
        if hits:
            print(f"
{f.name}: {len(hits)} resultados")
            for e in hits[:10]:
                print(f"  {e.name} | {e.get('group-title','')} | {e.url[:80]}")
            if len(hits) > 10:
                print(f"  ... e mais {len(hits)-10}")

def main():
    if len(sys.argv) < 2:
        print("Comandos: resumo | validar [arquivo] | filtrar <arq> <campo> <valor> [saida] | buscar <termo> [arquivo]")
        return
    cmd, *args = sys.argv[1:]
    {"resumo": cmd_resumo, "validar": cmd_validar, "filtrar": cmd_filtrar, "buscar": cmd_buscar}.get(cmd, lambda _: print("Comando desconhecido"))(args)

if __name__ == "__main__":
    main()
