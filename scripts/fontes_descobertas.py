#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Manifesto e filtros compartilhados das fontes descobertas automaticamente.

A descoberta (`scripts/descobrir_fontes.py`) só aceita repositórios com licença
aberta explícita e playlists sem credenciais, adulto, hosts bloqueados, marcas
de TV paga ou VOD. As fontes aceitas ficam em dados/fontes_descobertas.json e
são baixadas para dados/cache/ pelo coletor; os builders as tratam como fontes
mistas (aplicando também os filtros de idioma/país/etc.).
"""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit

import m3u_core as m
from filtros import (
    adult_hit, br_mixed_reason, cred_hit, host_blocked, paid_hit,
)

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "dados" / "cache"
MANIFESTO = ROOT / "dados" / "fontes_descobertas.json"

MIN_ENTRADAS_FONTE = 8
MIN_MANTIDAS_FONTE = 8
MIN_PROPORCAO_FONTE = 0.35
MIN_URLS_NOVAS = 3
MAX_BYTES_PLAYLIST = 3 * 1024 * 1024
EXTENSOES_VOD = (".mp4", ".m4v", ".mkv", ".webm", ".avi", ".mov", ".flv")


def manifesto_vazio() -> dict:
    return {
        "schema": 1,
        "atualizado_em": "",
        "consultas": [],
        "fontes": [],
        "rejeitadas": [],
    }


def carregar_manifesto(caminho: Path | None = None) -> dict:
    alvo = caminho or MANIFESTO
    dados: dict = {}
    if alvo.is_file():
        try:
            dados = json.loads(alvo.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            dados = {}
    if not isinstance(dados, dict):
        dados = {}
    base = manifesto_vazio()
    base.update({k: v for k, v in dados.items() if k not in ("schema",)})
    base["schema"] = 1
    if not isinstance(base.get("consultas"), list):
        base["consultas"] = []
    if not isinstance(base.get("fontes"), list):
        base["fontes"] = []
    if not isinstance(base.get("rejeitadas"), list):
        base["rejeitadas"] = []
    base["fontes"] = [f for f in base["fontes"] if isinstance(f, dict) and f.get("chave")]
    base["rejeitadas"] = [r for r in base["rejeitadas"] if isinstance(r, dict) and r.get("repo")]
    return base


def salvar_manifesto(dados: dict, caminho: Path | None = None) -> None:
    alvo = caminho or MANIFESTO
    alvo.parent.mkdir(parents=True, exist_ok=True)
    tmp = alvo.with_name(alvo.name + ".tmp")
    tmp.write_text(json.dumps(dados, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(alvo)


def _url_vod(url: str) -> bool:
    try:
        caminho = urlsplit(url).path.lower()
    except Exception:
        caminho = (url or "").lower()
    return any(caminho.endswith(ext) for ext in EXTENSOES_VOD)


def motivo_rejeicao_descoberta(e: m.Entry) -> str | None:
    """Filtro estrito para entradas de fontes descobertas automaticamente."""
    url = (e.url or "").strip()
    if not url or not m.is_http_url(url) or not m.is_direct_stream(url) or m.is_youtube(url):
        return "nao-direto"
    if cred_hit(e):
        return "credenciais"
    if adult_hit(e):
        return "adulto"
    if host_blocked(e):
        return "host-bloqueado"
    if paid_hit(e):
        return "marca-paga"
    tipo = (e.get("tvg-type") or "").strip().lower()
    if tipo in ("movie", "series") or _url_vod(url):
        return "vod"
    motivo = br_mixed_reason(e)
    if motivo:
        return motivo
    return None


def motivos_fatais(entradas: list[m.Entry]) -> Counter[str]:
    """Conta problemas que reprovam a fonte inteira (não apenas a entrada)."""
    contagem: Counter[str] = Counter()
    for e in entradas:
        if cred_hit(e):
            contagem["credenciais"] += 1
        if adult_hit(e):
            contagem["adulto"] += 1
        if host_blocked(e):
            contagem["host-bloqueado"] += 1
        if paid_hit(e):
            contagem["marca-paga"] += 1
    return contagem


def avaliar_playlist_texto(texto: str, urls_existentes: set[str] | None = None) -> tuple[dict | None, str]:
    """Avalia uma playlist candidata para a descoberta automática.

    Devolve `(resumo, "")` quando aceita ou `(None, motivo)` quando rejeitada.
    `urls_existentes` são chaves `url_dedup_key` já presentes no projeto.
    """
    try:
        entradas = m.parse_m3u_text(texto)
    except Exception as exc:  # noqa: BLE001
        return None, f"M3U inválido ({exc})"
    total = len(entradas)
    if total < MIN_ENTRADAS_FONTE:
        return None, f"playlist pequena ({total} entradas; mínimo {MIN_ENTRADAS_FONTE})"
    fatais = motivos_fatais(entradas)
    rotulos = {
        "credenciais": "credenciais Xtream/login",
        "adulto": "conteúdo adulto",
        "host-bloqueado": "host de restream bloqueado",
        "marca-paga": "marca de TV paga",
    }
    for chave in ("credenciais", "adulto", "host-bloqueado", "marca-paga"):
        if fatais.get(chave):
            return None, f"{rotulos[chave]} detectado(s) em {fatais[chave]} entrada(s)"
    mantidas: list[m.Entry] = []
    rejeitadas: Counter[str] = Counter()
    for e in entradas:
        motivo = motivo_rejeicao_descoberta(e)
        if motivo:
            rejeitadas[motivo.split(":", 1)[0]] += 1
        else:
            mantidas.append(e)
    if len(mantidas) < MIN_MANTIDAS_FONTE:
        detalhe = ", ".join(f"{k}={v}" for k, v in rejeitadas.most_common(4))
        return None, (
            f"poucos canais legais/abertos após filtros ({len(mantidas)}/{total})"
            + (f" [{detalhe}]" if detalhe else "")
        )
    proporcao = len(mantidas) / total
    if proporcao < MIN_PROPORCAO_FONTE:
        return None, (
            f"proporção baixa de canais legais/abertos ({len(mantidas)}/{total} = "
            f"{proporcao:.0%}; mínimo {MIN_PROPORCAO_FONTE:.0%})"
        )
    unicas = {m.url_dedup_key(e.url) for e in mantidas}
    existentes = urls_existentes or set()
    novas = unicas - existentes
    if len(novas) < MIN_URLS_NOVAS:
        return None, (
            f"sem links novos em relação às fontes atuais ({len(novas)} novo(s) "
            f"de {len(unicas)} URL(s) única(s); mínimo {MIN_URLS_NOVAS})"
        )
    resumo = {
        "entradas": total,
        "mantidas": len(mantidas),
        "urls_unicas": len(unicas),
        "urls_novas": len(novas),
        "rejeitadas": dict(rejeitadas),
    }
    return resumo, ""


def chave_unica(base: str, usadas: set[str]) -> str:
    """Gera uma chave curta e estável para a fonte descoberta."""
    limpa = re.sub(r"[^a-z0-9-]+", "-", base.lower()).strip("-") or "desconhecida"
    chave = f"descoberta-{limpa[:48]}".rstrip("-")
    if chave not in usadas:
        return chave
    i = 2
    while f"{chave}-{i}" in usadas:
        i += 1
    return f"{chave}-{i}"
