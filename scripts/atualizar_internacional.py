#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Gera a área "Outras línguas" (listas internacionais), separada das listas Brasil.

Classificação: idioma -> país/região -> tipo de fonte.
- Fontes públicas/oficiais (tipo="publico"): Free-TV/IPTV e M3UPT (Portugal).
- Fontes comunitárias filtradas (tipo="comunitario"): iptv-org/iptv e nexonic-iptv.

Saída:
- listas-prontas/internacional/<idioma>/<idioma>-<pais>.m3u
- dados/internacional.json (índice usado pelo site e pelo listas.json)

O EPG do projeto continua apenas para o Brasil (estas listas não têm cabeçalho EPG).
"""
from __future__ import annotations

import json
import re
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parent))

from m3u_core import (  # noqa: E402
    Entry, parse_m3u_file, parse_m3u_text, write_m3u, clean_channel_name,
    channel_identity, url_dedup_key, url_host, is_direct_stream, is_youtube,
    sanitize_attr, slugify,
)
from filtros import ADULT_RE, CRED_RE, BLOCKED_HOSTS, paid_hit  # noqa: E402
import fontes_internacional as fi  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "dados" / "cache" / "internacional"
OUT_DIR = ROOT / "listas-prontas" / "internacional"
INDEX = ROOT / "dados" / "internacional.json"

TIMEOUT = 30
TENTATIVAS = 3
MIN_CANAIS_PAIS = 2

# Marcas pagas internacionais que não devem entrar em fontes comunitárias.
INT_PAID_RE = re.compile(
    r"(?<![a-z0-9])(?:"
    r"canal\s*\+|sky(?:\s+(?:sport|sports|cinema|news|showtime|atlantic|italia|de|uk|max))?|"
    r"movistar(?:\s+\w+)?|bein\s*sports?|supersport|dstv|showmax|star\s*plus|paramount\+|"
    r"discovery\+|hbo\s*max|bt\s*sport|tnt\s*sports?|dazn|eurosport|sky\s*sports?"
    r")(?![a-z0-9])",
    re.I,
)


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
                time.sleep(1.5 * (tentativa + 1))
    raise RuntimeError(str(ultimo))


def carregar_m3u(chave: str, url: str) -> list[Entry] | None:
    """Baixa (com cache local de fallback) e devolve as entradas M3U."""
    destino = CACHE / f"{chave}.m3u"
    try:
        data = baixar(url)
        texto = data.decode("utf-8-sig", errors="replace")
        if "#EXTM3U" not in texto and "#EXTINF" not in texto:
            raise ValueError("conteúdo não parece M3U")
        CACHE.mkdir(parents=True, exist_ok=True)
        tmp = destino.with_suffix(".tmp")
        tmp.write_bytes(data)
        tmp.replace(destino)
        return parse_m3u_text(texto)
    except Exception as exc:  # noqa: BLE001
        if destino.is_file():
            print(f"  [fallback] {chave}: usando cache local ({exc})")
            return parse_m3u_file(destino)
        print(f"  [falhou] {chave}: {exc}")
        return None


def pais_do_entry(e: Entry) -> str | None:
    c = (e.get("tvg-country") or "").strip().upper()
    if re.fullmatch(r"[A-Z]{2}", c):
        return "UK" if c == "GB" else c
    tid = (e.get("tvg-id") or "").strip()
    m = re.search(r"\.([A-Za-z]{2})(?:@[^@]*)?$", tid)
    if m:
        c = m.group(1).upper()
        return "UK" if c == "GB" else c
    return None


def feed_brasil(e: Entry) -> bool:
    """Feed marcado como Brasil no tvg-id (ex.: Canal.us@BR, Canal.us@Brazil)."""
    tid = (e.get("tvg-id") or "").strip()
    if "@" not in tid:
        return False
    sufixo = tid.rsplit("@", 1)[1].strip().lower()
    return sufixo in {"br", "brazil", "brasil"}


def motivo_exclusao_comum(e: Entry) -> str | None:
    """Filtros de segurança aplicados a todas as fontes internacionais."""
    nome = clean_channel_name(e.name)
    if not nome or not e.url:
        return "vazio"
    if not is_direct_stream(e.url) or is_youtube(e.url):
        return "nao-direto"
    if not e.url.lower().startswith(("http://", "https://")):
        return "url-invalida"
    if CRED_RE.search(e.url):
        return "credenciais"
    grupo = e.get("group-title", "")
    if ADULT_RE.search(nome) or ADULT_RE.search(grupo):
        return "adulto"
    if url_host(e.url) in BLOCKED_HOSTS:
        return "host-bloqueado"
    return None


def motivo_exclusao_mista(e: Entry) -> str | None:
    """Filtros adicionais aplicados a fontes comunitárias (iptv-org, nexonic)."""
    comum = motivo_exclusao_comum(e)
    if comum:
        return comum
    if feed_brasil(e):
        return "feed-brasil"
    nome = clean_channel_name(e.name)
    pago = paid_hit(e) or (INT_PAID_RE.search(nome).group(0) if INT_PAID_RE.search(nome) else None)
    if pago:
        return f"pago:{pago}"
    return None


def montar_linha(e: Entry, lang: str, cc: str, fonte: str, tipo: str) -> dict:
    info = fi.LINGUAS_POR_CODIGO[lang]
    pais = fi.nome_pais(cc)
    nome = clean_channel_name(e.name).strip()
    tid = sanitize_attr(e.get("tvg-id") or f"{slugify(nome)}.{cc.lower()}")
    attrs = {
        "tvg-id": tid,
        "tvg-name": sanitize_attr(nome),
        "tvg-logo": sanitize_attr(e.get("tvg-logo", "")),
        "group-title": sanitize_attr(f"{info['nome']} · {pais}"),
        "tvg-language": info["en"],
        "tvg-country": "GB" if cc == "UK" else cc,
        "idioma": info["nome"],
        "pais": pais,
        "tipo": tipo,
        "fonte": fonte,
    }
    attrs = {k: v for k, v in attrs.items() if v}
    return {"name": nome, "url": e.url, "attrs": attrs,
            "directives": list(e.directives or [])}


def main() -> int:
    print("=== Atualizando listas internacionais (outras línguas) ===")
    pool: dict[tuple[str, str], list[tuple[int, Entry, str, str]]] = defaultdict(list)
    fontes_ok: list[str] = []

    # 1) Free-TV/IPTV: fonte pública/oficial por país (idioma principal do país).
    for arquivo, cc, lang in fi.FREE_TV:
        if lang not in fi.LINGUAS_POR_CODIGO or cc == "BR":
            continue
        chave = f"free-tv-{arquivo}"
        url = f"https://raw.githubusercontent.com/Free-TV/IPTV/master/playlists/playlist_{arquivo}.m3u8"
        entries = carregar_m3u(chave, url)
        if entries is None:
            continue
        n = 0
        for e in entries:
            if motivo_exclusao_comum(e):
                continue
            pool[(lang, cc)].append((0, e, "free-tv", "publico"))
            n += 1
        fontes_ok.append(f"{chave}:{n}")
        print(f"  Free-TV {arquivo}: {n} entradas -> {lang}/{cc}")

    # 2) M3UPT: lista legal de Portugal (canais dos países de língua portuguesa).
    entries = carregar_m3u("m3upt", "https://raw.githubusercontent.com/LITUATUI/M3UPT/main/M3U/M3UPT.m3u")
    if entries is not None:
        n = 0
        for e in entries:
            if (e.get("group-title") or "").strip() != "TV":
                continue
            if motivo_exclusao_comum(e):
                continue
            tid = (e.get("tvg-id") or "").strip()
            m = re.search(r"\.([A-Za-z]{2})(?:@[^@]*)?$", tid)
            if not m:
                continue
            cc = m.group(1).upper()
            if cc == "GB":
                cc = "UK"
            if cc == "BR" or cc not in fi.M3UPT_PAISES:
                continue
            pool[("por", cc)].append((1, e, "m3upt", "publico"))
            n += 1
        fontes_ok.append(f"m3upt:{n}")
        print(f"  M3UPT: {n} entradas de TV (PT/AO/MZ/CV/GW/ST/TL)")

    # 3) nexonic-iptv e 4) iptv-org: fontes comunitárias, por idioma (classifica país pelo metadado).
    for lang_item in fi.LINGUAS:
        lang, slug, nome, _en, nexonic_code = lang_item
        for fonte, prioridade, chave, url in (
            ("nexonic", 2, f"nexonic-{lang}",
             f"https://raw.githubusercontent.com/nexonic-technologies/nexonic-iptv/main/playlists/languages/{nexonic_code}.m3u"),
            ("iptv-org", 3, f"iptv-org-{lang}",
             f"https://iptv-org.github.io/iptv/languages/{lang}.m3u"),
        ):
            entries = carregar_m3u(chave, url)
            if entries is None:
                continue
            total = bloqueadas = 0
            for e in entries:
                cc = pais_do_entry(e)
                if not cc or cc == "BR":
                    continue
                motivo = motivo_exclusao_mista(e)
                if motivo:
                    bloqueadas += 1
                    continue
                pool[(lang, cc)].append((prioridade, e, fonte, "comunitario"))
                total += 1
            fontes_ok.append(f"{chave}:{total}")
            print(f"  {fonte} {lang}: {total} entradas ({bloqueadas} filtradas)")

    if not pool:
        print("AVISO: nenhuma fonte disponível; mantendo as listas internacionais atuais.")
        return 0

    # Deduplica por (idioma, país), agrupando e ordenando por prioridade da fonte.
    listas: dict[tuple[str, str], list[dict]] = {}
    for (lang, cc), itens in pool.items():
        itens.sort(key=lambda x: x[0])
        vistos_url: set[str] = set()
        vistos_id: set[str] = set()
        rows: list[dict] = []
        for _prio, e, fonte, tipo in itens:
            ukey = url_dedup_key(e.url)
            ident = channel_identity(clean_channel_name(e.name))
            if ukey in vistos_url or (ident and ident in vistos_id):
                continue
            vistos_url.add(ukey)
            if ident:
                vistos_id.add(ident)
            rows.append(montar_linha(e, lang, cc, fonte, tipo))
        if len(rows) >= MIN_CANAIS_PAIS:
            listas[(lang, cc)] = rows

    if not listas:
        print("AVISO: nenhuma lista com o mínimo de canais; mantendo as atuais.")
        return 0

    # Regrava a pasta gerada do zero (remove listas obsoletas).
    if OUT_DIR.exists():
        for arq in sorted(OUT_DIR.rglob("*"), reverse=True):
            if arq.is_file():
                arq.unlink()
            elif arq.is_dir():
                try:
                    arq.rmdir()
                except OSError:
                    pass

    por_idioma: dict[str, list[tuple[str, list[dict]]]] = defaultdict(list)
    for (lang, cc), rows in listas.items():
        por_idioma[lang].append((cc, rows))

    idiomas_out = []
    total_listas = total_canais = 0
    for lang_item in fi.LINGUAS:
        lang = lang_item[0]
        if lang not in por_idioma:
            continue
        info = fi.LINGUAS_POR_CODIGO[lang]
        dir_lang = OUT_DIR / info["slug"]
        dir_lang.mkdir(parents=True, exist_ok=True)
        paises = sorted(por_idioma[lang], key=lambda x: (-len(x[1]), fi.nome_pais(x[0])))
        out_paises = []
        for cc, rows in paises:
            pais = fi.nome_pais(cc)
            arquivo = f"{info['slug']}-{slugify(pais)}.m3u"
            caminho = dir_lang / arquivo
            write_m3u(caminho, rows)
            tipos = Counter(r["attrs"].get("tipo", "comunitario") for r in rows)
            fontes = Counter(r["attrs"].get("fonte", "") for r in rows)
            out_paises.append({
                "codigo": "GB" if cc == "UK" else cc,
                "slug": slugify(pais),
                "nome": pais,
                "bandeira": fi.bandeira(cc),
                "arquivo": arquivo,
                "caminho": caminho.relative_to(ROOT).as_posix(),
                "canais": len(rows),
                "publicos": tipos.get("publico", 0),
                "comunitarios": tipos.get("comunitario", 0),
                "fontes": dict(sorted(fontes.items())),
            })
            total_listas += 1
            total_canais += len(rows)
        idiomas_out.append({
            "codigo": lang,
            "slug": info["slug"],
            "nome": info["nome"],
            "idioma_en": info["en"],
            "total_listas": len(out_paises),
            "total_canais": sum(p["canais"] for p in out_paises),
            "paises": out_paises,
        })
        print(f"  Idioma {info['nome']}: {len(out_paises)} países, {sum(p['canais'] for p in out_paises)} canais")

    indice = {
        "gerado_em": datetime.now(timezone(timedelta(hours=-3))).strftime("%Y-%m-%d"),
        "total_idiomas": len(idiomas_out),
        "total_listas": total_listas,
        "total_canais": total_canais,
        "fontes": {
            "Free-TV/IPTV": "público/oficial (playlists por país)",
            "M3UPT": "público/oficial (Portugal e países de língua portuguesa)",
            "nexonic-iptv": "comunitário filtrado (playlists por idioma)",
            "iptv-org/iptv": "comunitário filtrado (playlists por idioma)",
        },
        "idiomas": idiomas_out,
    }
    INDEX.write_text(json.dumps(indice, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"OK: {total_listas} listas em {len(idiomas_out)} idiomas, {total_canais} canais")
    print(f"Índice: {INDEX.relative_to(ROOT)}")
    print(f"Pasta: {OUT_DIR.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
