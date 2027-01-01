#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Baixa os arquivos-fonte externos para dados/cache/ e atualiza a data de coleta.

Uso:
    python3 scripts/coletar_fontes.py            # baixa e grava os caches alterados
    python3 scripts/coletar_fontes.py --dry-run  # só verifica, sem gravar nada

Regras:
- Fontes locais (curadoria-oficial-br) não são baixadas; ficam como estão.
- Se o download falhar ou o conteúdo for inválido, o cache antigo é mantido.
- DATA_COLETA em scripts/fontes_manifesto.py só muda se algum cache mudar.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fontes_manifesto as fm  # noqa: E402
import fontes_descobertas as fd  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "dados" / "cache"
TIMEOUT = 30
TENTATIVAS = 3
FONTES_LOCAIS = {"curadoria-oficial-br", "portais-web-br"}


def baixar(url: str, timeout: int = TIMEOUT, tentativas: int = TENTATIVAS) -> bytes:
    ultimo: Exception | None = None
    for tentativa in range(tentativas):
        try:
            req = Request(url, headers={
                "User-Agent": "Mozilla/5.0 (compatible; Listas-IPTV-Brasil/1.0; +https://github.com/Tenentedoexercitodeproplayersemjogos/Listas-IPTV-Brasil)",
                "Accept": "*/*",
            })
            with urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except (HTTPError, URLError, TimeoutError, OSError) as exc:
            ultimo = exc
            if tentativa + 1 < tentativas:
                time.sleep(2 * (tentativa + 1))
    raise RuntimeError(f"falha ao baixar {url}: {ultimo}")


def conteudo_valido(cache: str, data: bytes) -> tuple[bool, str]:
    if not data or len(data) < 20:
        return False, "conteúdo vazio ou muito pequeno"
    if cache.endswith(".json"):
        try:
            json.loads(data.decode("utf-8-sig"))
        except (UnicodeDecodeError, ValueError) as exc:
            return False, f"JSON inválido: {exc}"
        return True, ""
    txt = data.decode("utf-8", errors="replace")
    if "#EXTM3U" in txt or "#EXTINF" in txt:
        return True, ""
    return False, "não parece M3U (#EXTM3U/#EXTINF ausente)"


def atualizar_data_coleta() -> str:
    hoje = datetime.now(timezone(timedelta(hours=-3))).date().isoformat()
    p = Path(fm.__file__)
    txt = p.read_text(encoding="utf-8")
    novo = re.sub(r'^DATA_COLETA = "[^"]*"', f'DATA_COLETA = "{hoje}"', txt, count=1, flags=re.M)
    if novo != txt:
        p.write_text(novo, encoding="utf-8")
        print(f"  DATA_COLETA -> {hoje}")
    return hoje


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dry-run", action="store_true", help="não grava arquivos")
    args = ap.parse_args()

    CACHE.mkdir(parents=True, exist_ok=True)
    print(f"=== Coletando fontes externas ({len(fm.ARQUIVOS)} no manifesto) ===")

    novos = alterados = iguais = falhas = 0
    erros: list[str] = []

    for item in fm.ARQUIVOS:
        repo = item["repo"]
        chave = item["chave"]
        cache = item["cache"]
        if repo in FONTES_LOCAIS:
            print(f"  [local] {chave}: mantido (curadoria própria)")
            continue
        if repo not in fm.REPOS:
            print(f"  [ignorado] {chave}: repo {repo!r} sem metadados")
            continue

        url = fm.url_raw(item)
        destino = CACHE / cache
        try:
            data = baixar(url)
        except RuntimeError as exc:
            falhas += 1
            erros.append(f"{chave}: {exc}")
            print(f"  [falhou] {chave}: mantendo cache atual ({exc})")
            continue

        ok, motivo = conteudo_valido(cache, data)
        if not ok:
            falhas += 1
            erros.append(f"{chave}: conteúdo inválido ({motivo})")
            print(f"  [inválido] {chave}: {motivo}; mantendo cache atual")
            continue

        atual = destino.read_bytes() if destino.is_file() else None
        if atual == data:
            iguais += 1
            print(f"  [igual] {chave}: {len(data)} bytes")
            continue
        if args.dry_run:
            alterados += 1
            print(f"  [mudaria] {chave}: {len(data)} bytes (atual {len(atual) if atual else 0})")
            continue

        tmp = destino.with_suffix(destino.suffix + ".tmp")
        tmp.write_bytes(data)
        tmp.replace(destino)
        if atual is None:
            novos += 1
            print(f"  [novo] {chave}: {len(data)} bytes")
        else:
            alterados += 1
            print(f"  [atualizado] {chave}: {len(atual)} -> {len(data)} bytes")

    # Fontes descobertas automaticamente (dados/fontes_descobertas.json).
    # São baixadas para dados/cache/ como as demais; em caso de falha o cache
    # anterior é mantido e o erro fica registrado no próprio manifesto.
    manifesto_descobertas = fd.carregar_manifesto()
    fontes_descobertas = manifesto_descobertas.get("fontes") or []
    mudou_manifesto = False
    hoje_iso = datetime.now(timezone(timedelta(hours=-3))).date().isoformat()
    if fontes_descobertas:
        print(f"\n--- Fontes descobertas automaticamente ({len(fontes_descobertas)}) ---")
    for fonte in fontes_descobertas:
        if not isinstance(fonte, dict):
            continue
        chave = str(fonte.get("chave") or "desconhecida")
        cache_bruto = str(fonte.get("cache") or "")
        cache = Path(cache_bruto).name
        url = str(fonte.get("url_raw") or "")
        if not cache or cache != cache_bruto or not url.startswith("https://raw.githubusercontent.com/"):
            falhas += 1
            msg = "metadados inválidos no manifesto (cache/url_raw)"
            erros.append(f"{chave}: {msg}")
            if fonte.get("ultimo_erro") != msg:
                fonte["ultimo_erro"] = msg
                mudou_manifesto = True
            print(f"  [inválido] {chave}: {msg}")
            continue
        destino = CACHE / cache
        try:
            data = baixar(url)
        except RuntimeError as exc:
            falhas += 1
            erros.append(f"{chave}: {exc}")
            msg = str(exc)
            if fonte.get("ultimo_erro") != msg:
                fonte["ultimo_erro"] = msg
                fonte["ultima_verificacao"] = hoje_iso
                mudou_manifesto = True
            print(f"  [falhou] {chave}: mantendo cache atual ({exc})")
            continue
        ok, motivo = conteudo_valido(cache, data)
        if not ok:
            falhas += 1
            erros.append(f"{chave}: conteúdo inválido ({motivo})")
            msg = f"conteúdo inválido ({motivo})"
            if fonte.get("ultimo_erro") != msg:
                fonte["ultimo_erro"] = msg
                fonte["ultima_verificacao"] = hoje_iso
                mudou_manifesto = True
            print(f"  [inválido] {chave}: {motivo}; mantendo cache atual")
            continue
        atual = destino.read_bytes() if destino.is_file() else None
        if atual == data:
            iguais += 1
            if fonte.get("ultimo_erro") or fonte.get("bytes") != len(data):
                fonte.pop("ultimo_erro", None)
                fonte["bytes"] = len(data)
                fonte["ultima_verificacao"] = hoje_iso
                mudou_manifesto = True
            print(f"  [igual] {chave}: {len(data)} bytes")
            continue
        if args.dry_run:
            alterados += 1
            print(f"  [mudaria] {chave}: {len(data)} bytes (atual {len(atual) if atual else 0})")
            continue
        tmp = destino.with_suffix(destino.suffix + ".tmp")
        tmp.write_bytes(data)
        tmp.replace(destino)
        if atual is None:
            novos += 1
            print(f"  [novo] {chave}: {len(data)} bytes")
        else:
            alterados += 1
            print(f"  [atualizado] {chave}: {len(atual)} -> {len(data)} bytes")
        fonte.pop("ultimo_erro", None)
        fonte["bytes"] = len(data)
        fonte["ultima_verificacao"] = hoje_iso
        mudou_manifesto = True

    if mudou_manifesto and not args.dry_run:
        fd.salvar_manifesto(manifesto_descobertas)

    print(f"\nResumo: {novos} novo(s), {alterados} atualizado(s), {iguais} igual(is), {falhas} falha(s)")
    if erros:
        print("Falhas (cache antigo preservado):")
        for e in erros:
            print(f"  - {e}")
    if alterados + novos + iguais == 0 and falhas > 0:
        print("ERRO: nenhuma fonte externa pôde ser baixada.", file=sys.stderr)
        return 1

    if not args.dry_run:
        atualizar_data_coleta()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
