#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Gera as listas VOD (filmes e séries sob demanda) de fontes públicas, gratuitas e legais.

Fontes:
- TV Brasil Play (EBC): API pública play.ebc.com.br/v2 + streams HLS oficiais
  (videos.ebc.com.br/play ou /geo), em PT-BR.
- Pluto TV Brasil: catálogo VOD público da API api.pluto.tv/v3 (filmes e séries
  com streams HLS oficiais), em PT-BR. O catálogo é solicitado com cabeçalho de
  região Brasil e as URLs usam os parâmetros fixos do dispositivo web.
- Retina Latina: cinema público latino-americano (retinalatina.org), catálogo
  ativo com streams MP4 diretos (storage.cdnmedia.tv); obras em espanhol (e
  eventuais versões em português/inglês).
- Internet Archive: curadoria restrita de filmes abertos da Blender Foundation /
  Blender Studio com licença Creative Commons explícita nos metadados
  (CC BY / CC BY-ND), baixados dos arquivos oficiais do archive.org.

O que entra:
- Filmes e especiais (não documentais)
- Séries (episódios no padrão S01E01)
- Documentários (filmes e séries documentais)
- Infantil (conteúdo infantil / Children & Family / animação infantil)
- Novelas (Telenovela / Super-série / Novela)

Cada entrada recebe ``tvg-type="movie"`` ou ``tvg-type="series"`` e um
``group-title`` com token reconhecido por apps como o Saimo TV (filmes, séries,
novelas etc.), além de nomes de episódios no padrão ``S01E01``.

Saída:
- listas-prontas/vod/VOD-Todas-Fontes.m3u (lista completa unificada)
- listas-prontas/vod/por-categoria/VOD-<Categoria>.m3u (categorias unificadas)
- listas-prontas/vod/<Fonte>-VOD.m3u (lista completa por fonte)
- listas-prontas/vod/por-categoria/TV-Brasil-Play-<Categoria>.m3u (EBC, compat.)
- dados/vod.json (índice usado pelo site e pelo listas.json)

Uso:
    python3 scripts/atualizar_vod.py
    python3 scripts/atualizar_vod.py --usar-cache
    python3 scripts/atualizar_vod.py --usar-cache --sem-verificar-streams
"""
from __future__ import annotations

import argparse
import concurrent.futures
import html as html_lib
import json
import random
import re
import sys
import time
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qsl, quote, urlencode, urljoin, urlsplit, urlunsplit
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parent))
from m3u_core import sanitize_attr, sanitize_name  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "listas-prontas" / "vod"
CAT_DIR = OUT_DIR / "por-categoria"
INDEX = ROOT / "dados" / "vod.json"
CACHE_DIR = ROOT / "dados" / "cache" / "vod"

UA_BROWSER = (
    "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Mobile Safari/537.36"
)
STREAM_HEADERS = {"User-Agent": UA_BROWSER, "Accept": "*/*"}
HTML_HEADERS = {
    "User-Agent": UA_BROWSER,
    "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
    "Accept-Language": "pt-BR,pt;q=0.9,es;q=0.8,en;q=0.7",
}
RETINA_UA_DIRECTIVA = "#EXTVLCOPT:http-user-agent=" + UA_BROWSER

# ---------------------------------------------------------------------------
# Metadados das fontes e categorias
# ---------------------------------------------------------------------------
FONTES_ORDEM = ["ebc", "pluto", "retina", "ia"]
FONTES = {
    "ebc": {
        "id": "ebc",
        "nome": "TV Brasil Play (EBC)",
        "fonte": "TV Brasil Play (EBC)",
        "url": "https://play.ebc.com.br/",
        "arquivo": "TV-Brasil-Play-VOD.m3u",
        "arquivo_base": "TV-Brasil-Play",
        "idiomas": "Português (PT-BR)",
        "pais": "BR",
        "licenca": "Conteúdo público oficial da EBC",
        "descricao": (
            "Filmes, séries, documentários, infantis e novelas em PT-BR do catálogo "
            "público da TV Brasil Play (EBC), com streams HLS oficiais da EBC."
        ),
        "categorias_proprias": True,
    },
    "pluto": {
        "id": "pluto",
        "nome": "Pluto TV Brasil",
        "fonte": "Pluto TV Brasil",
        "url": "https://pluto.tv/br/",
        "arquivo": "Pluto-TV-Brasil-VOD.m3u",
        "arquivo_base": "Pluto-TV-Brasil",
        "idiomas": "Português (PT-BR)",
        "pais": "BR",
        "licenca": "Catálogo público/gratuito da Pluto TV Brasil (streams HLS oficiais)",
        "descricao": (
            "Filmes e séries do catálogo VOD público da Pluto TV Brasil, com streams "
            "HLS oficiais da Pluto TV e parâmetros fixos de dispositivo web/região BR."
        ),
        "categorias_proprias": False,
    },
    "retina": {
        "id": "retina",
        "nome": "Retina Latina",
        "fonte": "Retina Latina",
        "url": "https://www.retinalatina.org/",
        "arquivo": "Retina-Latina-VOD.m3u",
        "arquivo_base": "Retina-Latina",
        "idiomas": "Espanhol (principal), português e inglês",
        "pais": "América Latina",
        "licenca": "Cinema público latino-americano (plataforma Retina Latina; streaming gratuito)",
        "descricao": (
            "Filmes, curtas, documentários e séries do catálogo ativo da Retina Latina "
            "(cinema público da América Latina), com streams MP4 diretos do CDN da plataforma."
        ),
        "categorias_proprias": False,
    },
    "ia": {
        "id": "ia",
        "nome": "Internet Archive (Blender Open Movies)",
        "fonte": "Internet Archive",
        "url": "https://archive.org/",
        "arquivo": "Internet-Archive-VOD.m3u",
        "arquivo_base": "Internet-Archive",
        "idiomas": "Inglês (maioria sem diálogos)",
        "pais": "Internacional",
        "licenca": "Creative Commons (CC BY / CC BY-ND) — curadoria Blender Foundation/Studio",
        "descricao": (
            "Curadoria restrita de filmes abertos oficiais da Blender Foundation/Studio "
            "no Internet Archive, com licença Creative Commons explícita (CC BY/CC BY-ND) "
            "e arquivos MP4 diretos."
        ),
        "categorias_proprias": False,
    },
}

ARQ_COMPLETA = "VOD-Todas-Fontes.m3u"
CATEGORIAS = [
    {"slug": "filmes", "nome": "Filmes", "arquivo": "VOD-Filmes.m3u", "arquivo_ebc": "TV-Brasil-Play-Filmes.m3u"},
    {"slug": "series", "nome": "Séries", "arquivo": "VOD-Series.m3u", "arquivo_ebc": "TV-Brasil-Play-Series.m3u"},
    {"slug": "documentarios", "nome": "Documentários", "arquivo": "VOD-Documentarios.m3u", "arquivo_ebc": "TV-Brasil-Play-Documentarios.m3u"},
    {"slug": "infantil", "nome": "Infantil", "arquivo": "VOD-Infantil.m3u", "arquivo_ebc": "TV-Brasil-Play-Infantil.m3u"},
    {"slug": "novelas", "nome": "Novelas", "arquivo": "VOD-Novelas.m3u", "arquivo_ebc": "TV-Brasil-Play-Novelas.m3u"},
]
ORDEM_CATEGORIA = {c["slug"]: i for i, c in enumerate(CATEGORIAS)}

# group-title com token reconhecido pelo classificador VOD do Saimo TV.
GRUPOS = {
    ("filmes", "movie"): "Filmes e Especiais",
    ("documentarios", "movie"): "Filmes - Documentários",
    ("documentarios", "series"): "Séries - Documentários",
    ("series", "series"): "Séries",
    ("infantil", "movie"): "Filmes Infantis",
    ("infantil", "series"): "Séries Infantis",
    ("novelas", "series"): "Novelas",
}

RE_EPISODIO_GENERICO = re.compile(
    r"^(?:epis[oó]dio|ep\.?|cap[ií]tulo|cap\.?|epis[oó]dio\s+\d+|temporada\s+\d+\s*epis[oó]dio\s+\d+)\s*\d*\s*$",
    re.I,
)
RE_ANO_FINAL = re.compile(r"\(\d{4}\)\s*$")
RE_SERIES_EP = re.compile(r"(?<![0-9A-Za-z])S(\d{2,3})E(\d{1,3})(?![0-9A-Za-z])")
RE_SUFIXO_EP = re.compile(r"-s\d{2,3}e\d{2,3}$")


# ---------------------------------------------------------------------------
# HTTP e cache
# ---------------------------------------------------------------------------
def http_get(url: str, timeout: int = 60, tries: int = 3,
             headers: dict | None = None, retry_status: tuple[int, ...] = (),
             data: bytes | None = None, method: str | None = None) -> bytes:
    """GET/POST com tentativas. Repete em erros de rede e em códigos específicos."""
    ultimo: Exception | None = None
    for tentativa in range(tries):
        try:
            req = Request(url, data=data, headers=headers or STREAM_HEADERS, method=method)
            with urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except HTTPError as exc:
            ultimo = exc
            if tentativa + 1 < tries and (exc.code not in (404, 410, 403, 451) or exc.code in retry_status):
                time.sleep(0.6 * (tentativa + 1))
                continue
            break
        except (URLError, TimeoutError, OSError) as exc:
            ultimo = exc
            if tentativa + 1 < tries:
                time.sleep(0.8 * (tentativa + 1))
    raise ultimo if ultimo else RuntimeError(f"falha ao baixar {url}")


def ler_cache(nome: str):
    caminho = CACHE_DIR / nome
    if not caminho.is_file():
        return None
    try:
        return json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def gravar_cache(nome: str, dados) -> None:
    caminho = CACHE_DIR / nome
    try:
        caminho.parent.mkdir(parents=True, exist_ok=True)
        caminho.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


def normalizar_espacos(texto) -> str:
    s = str(texto or "").replace("\u200b", " ").replace("\ufeff", " ")
    s = re.sub(r"[\r\n\t]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def norm_sort(texto: str) -> str:
    s = unicodedata.normalize("NFKD", texto or "")
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", s.lower()).strip()


def strip_accents(texto: str) -> str:
    s = unicodedata.normalize("NFKD", texto or "")
    s = "".join(c for c in s if not unicodedata.combining(c))
    # remove combining marks that NFKD left decomposed
    return "".join(c for c in s if not unicodedata.combining(c))


def base_conteudo(e: dict) -> str:
    return RE_SUFIXO_EP.sub("", e["tvg_id"])


# ---------------------------------------------------------------------------
# TV Brasil Play (EBC)
# ---------------------------------------------------------------------------
EBC_API_BASE = "https://play.ebc.com.br/v2"
EBC_STREAM_BASE = "https://videos.ebc.com.br"
EBC_API_HEADERS = {
    "User-Agent": UA_BROWSER,
    "Accept": "application/json, text/plain, */*",
    "Origin": "https://play.ebc.com.br",
    "Referer": "https://play.ebc.com.br/",
}
EBC_ENDPOINTS_CATALOGO = [
    ("recentes", "/conteudos?limit=500&sort=dt_episodio_mais_recente&order=desc"),
    ("todos", "/conteudos?limit=500"),
    ("tema_3_entretenimento", "/conteudos/tema/3?limit=500&sort=dt_episodio_mais_recente&order=desc"),
    ("tema_1_jornalismo", "/conteudos/tema/1?limit=500&sort=dt_episodio_mais_recente&order=desc"),
    ("tema_7_infantil", "/conteudos/tema/7?limit=500&sort=dt_episodio_mais_recente&order=desc"),
    ("priorizados", "/conteudos/priorizados?limit=500"),
]


def ebc_get_json(path: str, cache_nome: str, usar_cache: bool,
                 timeout: int = 90, tries: int = 3,
                 retry_status: tuple[int, ...] = (404, 410)):
    if usar_cache:
        em_cache = ler_cache(cache_nome)
        if em_cache is not None:
            return em_cache
    url = path if path.startswith("http") else EBC_API_BASE + path
    dados = json.loads(http_get(url, timeout=timeout, tries=tries, headers=EBC_API_HEADERS,
                                retry_status=retry_status))
    gravar_cache(cache_nome, dados)
    return dados


def ebc_coletar_conteudos(usar_cache: bool) -> list[dict]:
    por_id: dict[int, dict] = {}
    falhas = 0
    for nome, endpoint in EBC_ENDPOINTS_CATALOGO:
        try:
            dados = ebc_get_json(endpoint, f"catalogo_{nome}.json", usar_cache)
        except Exception as exc:  # noqa: BLE001
            falhas += 1
            print(f"AVISO EBC: falha ao consultar {endpoint}: {exc}", file=sys.stderr)
            continue
        if not isinstance(dados, list):
            falhas += 1
            continue
        for item in dados:
            if isinstance(item, dict) and item.get("id_conteudo"):
                por_id[int(item["id_conteudo"])] = item
    if falhas >= len(EBC_ENDPOINTS_CATALOGO) or len(por_id) < 100:
        raise RuntimeError(f"catálogo EBC incompleto ({len(por_id)} conteúdos, {falhas} falhas)")
    return [por_id[k] for k in sorted(por_id)]


def ebc_coletar_episodios(conteudos: list[dict], usar_cache: bool, workers: int = 12) -> dict[int, list[dict]]:
    def baixar(conteudo: dict):
        cid = int(conteudo["id_conteudo"])
        try:
            dados = ebc_get_json(f"/conteudos/{cid}/episodios", f"episodios_{cid}.json", usar_cache,
                                 timeout=90, tries=4)
            episodios: list[dict] = []
            if isinstance(dados, dict):
                for temporada in dados.get("temporada") or []:
                    for ep in temporada.get("episodios") or []:
                        if isinstance(ep, dict):
                            episodios.append(ep)
            elif isinstance(dados, list):
                episodios = [e for e in dados if isinstance(e, dict)]
            return cid, episodios, None
        except Exception as exc:  # noqa: BLE001
            return cid, None, str(exc)

    resultado: dict[int, list[dict]] = {}
    erros: list[str] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as ex:
        for cid, eps, erro in ex.map(baixar, conteudos):
            if erro is not None:
                erros.append(f"{cid}: {erro}")
                continue
            resultado[cid] = eps or []
    if erros:
        print(f"AVISO EBC: {len(erros)} conteúdos sem episódios: {erros[:3]}", file=sys.stderr)
        if len(erros) > max(5, len(conteudos) * 0.05):
            raise RuntimeError("muitas falhas ao baixar episódios da EBC; abortando sem alterar as listas")
    return resultado


def ebc_classificar(conteudo: dict) -> tuple[str, str] | None:
    tipo = normalizar_espacos(conteudo.get("nm_tipo_conteudo"))
    genero = normalizar_espacos(conteudo.get("nm_genero"))
    tema = normalizar_espacos(conteudo.get("ds_tema"))
    if tema == "Infantil" or genero in ("Infantil", "Animação"):
        return "infantil", ("movie" if tipo == "Unitário" else "series")
    if tipo == "Unitário":
        return ("documentarios" if genero == "Documentário" else "filmes"), "movie"
    if tipo in ("Série", "Mini-série"):
        return ("documentarios" if genero == "Documentário" else "series"), "series"
    if tipo == "Super-série/Novela":
        return "novelas", "series"
    return None


def ebc_url_stream(episodio: dict) -> tuple[str, bool]:
    code = str(episodio.get("cd_identificador") or "").strip()
    internacional = episodio.get("bl_licenciado_internacional")
    geo = internacional is False or internacional == 0 or internacional == "false"
    base = "geo" if geo else "play"
    return f"{EBC_STREAM_BASE}/{base}/{code}/hls/master.m3u8", geo


def ebc_montar_entradas(conteudos: list[dict], episodios_por_conteudo: dict[int, list[dict]]) -> list[dict]:
    entradas: list[dict] = []
    meta = FONTES["ebc"]
    for conteudo in conteudos:
        cid = int(conteudo["id_conteudo"])
        classe = ebc_classificar(conteudo)
        if classe is None:
            continue
        slug, media = classe
        grupo = GRUPOS[(slug, media)]
        titulo = normalizar_espacos(conteudo.get("nm_conteudo") or conteudo.get("nm_conteudo_curto") or f"Conteúdo {cid}")
        eps = episodios_por_conteudo.get(cid) or []
        ordenados = sorted(eps, key=lambda e: (int(e.get("id_episodio") or 0),))
        fallback_seq = {id(e): i + 1 for i, e in enumerate(ordenados)}

        for ep in eps:
            code = str(ep.get("cd_identificador") or "").strip()
            if not code:
                continue
            url, geo = ebc_url_stream(ep)
            duracao = int(ep.get("qt_duracao_segundos") or 0)
            logo = (
                ep.get("ds_caminho_capa_horizontal")
                or ep.get("ds_caminho_capa_vertical")
                or conteudo.get("ds_caminho_capa_horizontal")
                or conteudo.get("ds_caminho_capa_vertical")
                or ""
            )
            logo = normalizar_espacos(logo)

            if media == "movie":
                season = episode = 0
                display = titulo
                ano = conteudo.get("nr_ano_lancamento")
                if ano and not RE_ANO_FINAL.search(display):
                    display = f"{titulo} ({int(ano)})"
                tvg_id = f"ebc-vod-{cid}"
            else:
                season = int(ep.get("nr_temporada") or 0)
                episode = int(ep.get("nr_episodio") or 0)
                if season <= 0:
                    season = 1
                if episode <= 0:
                    episode = fallback_seq.get(id(ep), 1)
                ep_titulo = normalizar_espacos(ep.get("nm_episodio"))
                display = f"{titulo} - S{season:02d}E{episode:02d}"
                if (
                    ep_titulo
                    and ep_titulo.lower() != titulo.lower()
                    and not RE_EPISODIO_GENERICO.match(ep_titulo)
                ):
                    display += f" - {ep_titulo}"
                tvg_id = f"ebc-vod-{cid}-s{season:02d}e{episode:02d}"

            display = sanitize_name(display)[:300].strip()
            entradas.append({
                "source_id": "ebc",
                "content_id": cid,
                "content_key": RE_SUFIXO_EP.sub("", tvg_id),
                "id_episodio": int(ep.get("id_episodio") or 0),
                "code": code,
                "slug": slug,
                "media": media,
                "group": grupo,
                "season": season,
                "episode": episode,
                "display": display,
                "tvg_id": tvg_id,
                "logo": logo,
                "url": url,
                "geo": geo,
                "duracao": duracao,
                "titulo": titulo,
                "fonte": meta["fonte"],
                "language": "Portuguese",
                "country": "BR",
                "licenca": "",
                "directives": [],
            })
    return entradas


def ebc_detectar_pais() -> str:
    try:
        dados = json.loads(http_get("https://ipinfo.io/json", timeout=10, tries=1, headers=STREAM_HEADERS))
        return str(dados.get("country") or "").upper()
    except Exception:  # noqa: BLE001
        return ""


def ebc_verificar_url(url: str, timeout: int = 25) -> tuple[str, int]:
    codigo = 0
    for tentativa in range(2):
        try:
            req = Request(url, headers=STREAM_HEADERS)
            with urlopen(req, timeout=timeout) as resp:
                codigo = int(resp.status)
                inicio = resp.read(32)
                if codigo == 200 and inicio.startswith(b"#EXTM3U"):
                    return "ok", codigo
                return "unknown", codigo
        except HTTPError as exc:
            codigo = int(exc.code)
            if codigo in (404, 410):
                if tentativa == 0:
                    time.sleep(0.4)
                    continue
                return "dead", codigo
            return "unknown", codigo
        except (URLError, TimeoutError, OSError):
            if tentativa == 0:
                time.sleep(0.5)
                continue
            return "unknown", 0
    return "unknown", codigo


def ebc_duracao_hls(code: str, geo: bool, timeout: int = 30) -> int | None:
    base = "geo" if geo else "play"
    master_url = f"{EBC_STREAM_BASE}/{base}/{code}/hls/master.m3u8"
    try:
        texto = http_get(master_url, timeout=timeout, tries=2, headers=STREAM_HEADERS).decode("utf-8", "replace")
    except Exception:  # noqa: BLE001
        return None
    linhas = texto.splitlines()
    variantes: list[tuple[int, str]] = []
    for i, linha in enumerate(linhas):
        if linha.startswith("#EXT-X-STREAM-INF:"):
            m = re.search(r"BANDWIDTH=(\d+)", linha)
            bw = int(m.group(1)) if m else 0
            if i + 1 < len(linhas) and not linhas[i + 1].startswith("#"):
                variantes.append((bw, linhas[i + 1].strip()))
    alvo_url = master_url
    playlist = texto
    if variantes:
        variantes.sort(key=lambda x: x[0] if x[0] > 0 else 10**12)
        alvo_url = urljoin(master_url, variantes[0][1])
        try:
            playlist = http_get(alvo_url, timeout=timeout, tries=2, headers=STREAM_HEADERS).decode("utf-8", "replace")
        except Exception:  # noqa: BLE001
            return None
    total = sum(float(x) for x in re.findall(r"#EXTINF:([0-9.]+)", playlist))
    return round(total) if total > 0 else None


def ebc_chave_ordenacao(e: dict):
    return (
        ORDEM_CATEGORIA.get(e["slug"], 99),
        0 if e["media"] == "movie" else 1,
        norm_sort(e["titulo"]),
        e["season"],
        e["episode"],
        e["id_episodio"],
        e["content_id"],
    )


def ebc_resolver_duplicados(entradas: list[dict], status_url: dict[str, str],
                            verificar: bool) -> tuple[list[dict], dict]:
    vivas: list[dict] = []
    removidas_mortas = 0
    for e in entradas:
        if status_url.get(e["url"]) == "dead":
            removidas_mortas += 1
            continue
        vivas.append(e)

    por_url: dict[str, list[dict]] = defaultdict(list)
    for e in vivas:
        por_url[e["url"]].append(e)
    unicas: list[dict] = []
    removidas_url = 0
    for url in sorted(por_url, key=lambda u: (min(x["content_id"] for x in por_url[u]), u)):
        grupo = por_url[url]
        if len(grupo) == 1:
            unicas.append(grupo[0])
            continue
        ok = [e for e in grupo if status_url.get(e["url"]) == "ok"]
        candidatos = ok if ok else grupo
        if len(candidatos) == 1:
            escolhida = candidatos[0]
        else:
            total_hls = None
            if verificar:
                total_hls = ebc_duracao_hls(candidatos[0]["code"], candidatos[0]["geo"])

            def chave(e: dict):
                dur = e.get("duracao") or 0
                delta = abs(dur - total_hls) if (total_hls and dur) else 10**9
                return (delta, e.get("season") or 0, e.get("episode") or 0, e["id_episodio"], e["content_id"])

            escolhida = min(candidatos, key=chave)
        unicas.append(escolhida)
        removidas_url += len(grupo) - 1

    por_logica: dict[tuple, list[dict]] = defaultdict(list)
    for e in unicas:
        chave = (e["content_id"],) if e["media"] == "movie" else (e["content_id"], e["season"], e["episode"])
        por_logica[chave].append(e)
    finais: list[dict] = []
    removidas_logicas = 0
    for chave in sorted(por_logica, key=lambda k: str(k)):
        grupo = por_logica[chave]
        if len(grupo) == 1:
            finais.append(grupo[0])
            continue
        grupo = sorted(grupo, key=lambda e: (
            0 if status_url.get(e["url"]) == "ok" else 1,
            e["id_episodio"],
            e["code"],
        ))
        finais.append(grupo[0])
        removidas_logicas += len(grupo) - 1

    finais.sort(key=ebc_chave_ordenacao)
    resumo = {
        "entradas_removidas_indisponiveis": removidas_mortas,
        "entradas_removidas_stream_repetido": removidas_url,
        "entradas_removidas_duplicadas": removidas_logicas,
    }
    return finais, resumo


def coletar_fonte_ebc(args, pais_global: str) -> tuple[list[dict], dict]:
    t0 = time.time()
    conteudos = ebc_coletar_conteudos(args.usar_cache)
    episodios = ebc_coletar_episodios(conteudos, args.usar_cache)
    total_ep = sum(len(v) for v in episodios.values())
    print(f"EBC: {len(conteudos)} conteúdos, {total_ep} episódios")
    entradas = ebc_montar_entradas(conteudos, episodios)
    if not entradas:
        raise RuntimeError("nenhuma entrada EBC montada")
    print(f"EBC: {len(entradas)} entradas classificadas")

    status_url: dict[str, str] = {}
    verificar = not args.sem_verificar_streams
    resumo: dict = {"verificacao_habilitada": verificar}
    if verificar:
        pais = (args.pais or pais_global).upper()
        urls = sorted({e["url"] for e in entradas})
        pular_geo = pais != "BR"
        alvo = [u for u in urls if not (pular_geo and "/geo/" in u)]
        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.workers)) as ex:
            resultados = list(ex.map(ebc_verificar_url, alvo))
        for url, (status, _code) in zip(alvo, resultados):
            status_url[url] = status
        for u in urls:
            status_url.setdefault(u, "unknown")
        contagem = Counter(status_url.values())
        testados = [status_url[u] for u in alvo]
        mortos = contagem.get("dead", 0)
        if len(testados) >= 20 and mortos / len(testados) > 0.25:
            print(f"AVISO EBC: {mortos}/{len(testados)} streams retornaram 404/410; mantendo todas as entradas.", file=sys.stderr)
            status_url = {u: "unknown" for u in urls}
            contagem = Counter(status_url.values())
        resumo.update({
            "urls_unicas": len(urls),
            "urls_testadas": len(alvo),
            "urls_ok": contagem.get("ok", 0),
            "urls_indisponiveis_404": contagem.get("dead", 0),
            "urls_sem_resposta_ou_geo": contagem.get("unknown", 0),
            "pais_egresso": pais or "desconhecido",
            "streams_geo_nao_testados": sum(1 for u in urls if pular_geo and "/geo/" in u),
        })
        print(f"EBC: streams {contagem.get('ok', 0)} ok, {contagem.get('dead', 0)} 404/410, {contagem.get('unknown', 0)} sem resposta/geo")
    else:
        resumo["urls_unicas"] = len({e["url"] for e in entradas})
        print("EBC: verificação de streams desativada.")

    finais, removidos = ebc_resolver_duplicados(entradas, status_url, verificar)
    resumo.update(removidos)
    resumo["tempo_segundos"] = round(time.time() - t0, 1)
    return finais, resumo


# ---------------------------------------------------------------------------
# Pluto TV Brasil
# ---------------------------------------------------------------------------
PLUTO_API_BASE = "https://api.pluto.tv/v3/vod"
PLUTO_DEVICE_ID = "11111111-1111-4111-8111-111111111111"
PLUTO_SID = "22222222-2222-4222-8222-222222222222"
PLUTO_PARAMS_FIXOS = {
    "deviceType": "web",
    "deviceMake": "Chrome",
    "deviceModel": "Chrome",
    "deviceVersion": "124.0",
    "appName": "web",
    "appVersion": "unknown",
    "deviceDNT": "0",
    "deviceId": PLUTO_DEVICE_ID,
    "sid": PLUTO_SID,
    "marketingRegion": "BR",
    "deviceLat": "-23.5500",
    "deviceLon": "-46.6300",
}
PLUTO_HEADERS = {
    "User-Agent": UA_BROWSER,
    "Accept": "application/json, text/plain, */*",
    "Referer": "https://pluto.tv/",
    "Origin": "https://pluto.tv",
    # Força o catálogo brasileiro mesmo quando o pipeline roda fora do Brasil.
    "X-Forwarded-For": "200.160.2.3",
    "X-Real-IP": "200.160.2.3",
}
PLUTO_CATS_INFANTIL = {
    "infantil", "top 10 infantis", "desenhos", "desenhos classicos", "nick jr. club",
    "junior", "turma da monica", "colecao patati patata", "cineminha",
}
PLUTO_CATS_NOVELAS = {"novelas", "series novelescas"}


def pluto_fix_url(raw: str) -> str:
    parts = urlsplit(raw)
    q = dict(parse_qsl(parts.query, keep_blank_values=True))
    q.update(PLUTO_PARAMS_FIXOS)
    q.pop("clientTime", None)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(q), ""))


def pluto_api_get(url: str, timeout: int = 40, tries: int = 3) -> dict:
    dados = json.loads(http_get(url, timeout=timeout, tries=tries, headers=PLUTO_HEADERS,
                                retry_status=(429, 500, 502, 503)))
    if not isinstance(dados, dict):
        raise RuntimeError("resposta inesperada da API Pluto TV")
    return dados


def pluto_coletar_categorias(usar_cache: bool) -> list[dict]:
    cache_nome = "pluto_catalogo_paginas.json"
    if usar_cache:
        em_cache = ler_cache(cache_nome)
        if em_cache and em_cache.get("pages"):
            return em_cache["pages"]
    pages: list[dict] = []
    page = 1
    total_pages = 1
    while page <= min(total_pages, 50):
        url = (
            f"{PLUTO_API_BASE}/categories?includeItems=true&deviceType=web"
            f"&sid={PLUTO_SID}&deviceId={PLUTO_DEVICE_ID}&page={page}&marketingRegion=BR"
        )
        dados = pluto_api_get(url)
        pages.append(dados)
        total_pages = int(dados.get("totalPages") or 1)
        page += 1
    if not pages:
        raise RuntimeError("catálogo Pluto TV vazio")
    nomes = [str(c.get("name") or "") for c in (pages[0].get("categories") or [])]
    if not any(n in nomes for n in ("Em Destaque", "Top 10 Filmes", "Novidades Na Pluto")):
        raise RuntimeError(
            "catálogo Pluto TV não parece ser o do Brasil (categorias: "
            + ", ".join(nomes[:4]) + ")"
        )
    gravar_cache(cache_nome, {"pages": pages})
    return pages


def pluto_coletar_seasons(series_ids: list[str], usar_cache: bool, workers: int = 12) -> dict[str, dict]:
    cache_nome = "pluto_series_seasons.json"
    em_cache = ler_cache(cache_nome) if usar_cache else None
    resultado: dict[str, dict] = dict(em_cache) if isinstance(em_cache, dict) else {}
    faltando = [sid for sid in series_ids if sid not in resultado]
    if faltando:
        print(f"Pluto TV: baixando temporadas/episódios de {len(faltando)} séries...")

        def baixar(sid: str):
            url = (
                f"{PLUTO_API_BASE}/series/{sid}/seasons?includeItems=true"
                f"&deviceType=web&sid={PLUTO_SID}&deviceId={PLUTO_DEVICE_ID}"
            )
            try:
                return sid, pluto_api_get(url, timeout=45, tries=3), None
            except Exception as exc:  # noqa: BLE001
                return sid, None, str(exc)

        erros: list[str] = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
            for sid, dados, erro in ex.map(baixar, faltando):
                if erro is not None:
                    erros.append(f"{sid}: {erro}")
                    continue
                if isinstance(dados, dict):
                    resultado[sid] = dados
        if erros:
            print(f"AVISO Pluto TV: {len(erros)} séries sem temporadas: {erros[:3]}", file=sys.stderr)
            if len(erros) > max(10, len(series_ids) * 0.1):
                raise RuntimeError("muitas falhas ao baixar séries da Pluto TV; abortando")
    gravar_cache(cache_nome, resultado)
    return resultado


def pluto_logo(item: dict) -> str:
    for chave in ("poster16_9", "featuredImage"):
        obj = item.get(chave)
        if isinstance(obj, dict) and obj.get("path"):
            return normalizar_espacos(obj["path"])
    covers = item.get("covers") or []
    if isinstance(covers, list) and covers:
        primeiro = covers[0]
        if isinstance(primeiro, dict) and primeiro.get("url"):
            return normalizar_espacos(primeiro["url"])
    return ""


def pluto_ano_slug(slug: str) -> int | None:
    m = re.search(r"-(19\d{2}|20\d{2})-\d+-\d+(?:-|$)", str(slug or ""))
    if m:
        try:
            return int(m.group(1))
        except ValueError:
            return None
    return None


def pluto_classificar(item: dict, categorias: set[str]) -> str:
    genero = normalizar_espacos(item.get("genre"))
    cats = {strip_accents(c).lower() for c in categorias}
    if genero == "Telenovela" or (cats & PLUTO_CATS_NOVELAS):
        return "novelas"
    if genero == "Children & Family" or (cats & PLUTO_CATS_INFANTIL):
        return "infantil"
    if genero == "Documentary":
        return "documentarios"
    return "filmes"


def pluto_slug_por_media(slug: str, media: str) -> str:
    if slug == "novelas" and media == "movie":
        return "filmes"
    if slug == "filmes" and media == "series":
        return "series"
    return slug


def pluto_montar_entradas(pages: list[dict], seasons_por_serie: dict[str, dict]) -> list[dict]:
    itens: dict[str, dict] = {}
    cats_por_item: dict[str, set[str]] = defaultdict(set)
    for pg in pages:
        for cat in pg.get("categories") or []:
            nome_cat = str(cat.get("name") or "")
            for it in cat.get("items") or []:
                if not isinstance(it, dict):
                    continue
                iid = str(it.get("_id") or "")
                if not iid or it.get("type") not in ("movie", "series"):
                    continue
                itens.setdefault(iid, it)
                cats_por_item[iid].add(nome_cat)

    meta = FONTES["pluto"]
    entradas: list[dict] = []

    def montar_base(item: dict, *, tvg_id: str, display: str, slug: str, media: str,
                    season: int, episode: int, titulo: str, url: str, logo: str,
                    duracao: int, ep_titulo: str = "") -> dict:
        grupo = GRUPOS.get((slug, media), GRUPOS[(("filmes" if media == "movie" else "series"), media)])
        return {
            "source_id": "pluto",
            "content_id": str(item.get("_id") or ""),
            "content_key": RE_SUFIXO_EP.sub("", tvg_id),
            "id_episodio": 0,
            "slug": slug,
            "media": media,
            "group": grupo,
            "season": season,
            "episode": episode,
            "display": sanitize_name(display)[:300].strip(),
            "tvg_id": tvg_id,
            "logo": logo,
            "url": url,
            "duracao": duracao,
            "titulo": titulo,
            "ep_titulo": ep_titulo,
            "fonte": meta["fonte"],
            "language": "Portuguese",
            "country": "BR",
            "licenca": "",
            "directives": [],
        }

    for iid, item in itens.items():
        tipo = item.get("type")
        cats = cats_por_item.get(iid) or set()
        slug_base = pluto_classificar(item, cats)
        titulo = normalizar_espacos(item.get("name") or f"Pluto {iid}")
        logo = pluto_logo(item)

        if tipo == "movie":
            urls = ((item.get("stitched") or {}).get("urls") or [])
            if not urls or not urls[0].get("url"):
                continue
            url = pluto_fix_url(urls[0]["url"])
            slug = pluto_slug_por_media(slug_base, "movie")
            ano = pluto_ano_slug(item.get("slug", ""))
            display = titulo
            if ano and not RE_ANO_FINAL.search(display):
                display = f"{titulo} ({ano})"
            duracao = int(item.get("duration") or 0) // 1000
            entradas.append(montar_base(
                item, tvg_id=f"pluto-vod-{iid}", display=display, slug=slug, media="movie",
                season=0, episode=0, titulo=titulo, url=url, logo=logo, duracao=duracao,
            ))
            continue

        # Série: usa temporadas/episódios da API de seasons.
        dados = seasons_por_serie.get(iid)
        if not isinstance(dados, dict):
            continue
        slug = pluto_slug_por_media(slug_base, "series")
        temporadas = dados.get("seasons") or []
        if not isinstance(temporadas, list) or not temporadas:
            continue
        for temporada in temporadas:
            if not isinstance(temporada, dict):
                continue
            try:
                season_num = int(temporada.get("number") or 0)
            except (TypeError, ValueError):
                season_num = 0
            if season_num <= 0:
                season_num = 1
            eps = temporada.get("episodes") or []
            if not isinstance(eps, list):
                continue
            for idx, ep in enumerate(eps, start=1):
                if not isinstance(ep, dict):
                    continue
                urls = ((ep.get("stitched") or {}).get("urls") or [])
                if not urls or not urls[0].get("url"):
                    continue
                try:
                    episode_num = int(ep.get("number") or idx)
                except (TypeError, ValueError):
                    episode_num = idx
                if episode_num <= 0:
                    episode_num = idx
                url = pluto_fix_url(urls[0]["url"])
                ep_titulo = normalizar_espacos(ep.get("name"))
                display = f"{titulo} - S{season_num:02d}E{episode_num:02d}"
                if (
                    ep_titulo
                    and ep_titulo.lower() != titulo.lower()
                    and not RE_EPISODIO_GENERICO.match(ep_titulo)
                ):
                    display += f" - {ep_titulo}"
                ep_logo = pluto_logo(ep) or logo
                try:
                    duracao = int(ep.get("duration") or 0) // 1000
                except (TypeError, ValueError):
                    duracao = 0
                entradas.append(montar_base(
                    item,
                    tvg_id=f"pluto-vod-{iid}-s{season_num:02d}e{episode_num:02d}",
                    display=display, slug=slug, media="series",
                    season=season_num, episode=episode_num, titulo=titulo, url=url,
                    logo=ep_logo, duracao=duracao, ep_titulo=ep_titulo,
                ))
    return entradas


def coletar_fonte_pluto(args, pais_global: str, amostra: int) -> tuple[list[dict], dict]:
    t0 = time.time()
    pages = pluto_coletar_categorias(args.usar_cache)
    itens: dict[str, dict] = {}
    for pg in pages:
        for cat in pg.get("categories") or []:
            for it in cat.get("items") or []:
                if isinstance(it, dict) and it.get("_id") and it.get("type") in ("movie", "series"):
                    itens[str(it["_id"])] = it
    movies = [it for it in itens.values() if it.get("type") == "movie"]
    series = [it for it in itens.values() if it.get("type") == "series"]
    print(f"Pluto TV Brasil: {len(itens)} itens ({len(movies)} filmes, {len(series)} séries)")
    seasons = pluto_coletar_seasons([str(s["_id"]) for s in series], args.usar_cache, workers=args.workers)
    entradas = pluto_montar_entradas(pages, seasons)
    if not entradas:
        raise RuntimeError("nenhuma entrada Pluto TV montada")
    print(f"Pluto TV Brasil: {len(entradas)} entradas ({sum(1 for e in entradas if e['media'] == 'movie')} filmes, {sum(1 for e in entradas if e['media'] == 'series')} episódios)")

    resumo: dict = {"verificacao_habilitada": not args.sem_verificar_streams}
    status_url: dict[str, str] = {}
    urls = sorted({e["url"] for e in entradas})
    if not args.sem_verificar_streams:
        aleatorio = random.Random(20270101)
        if amostra <= 0 or amostra >= len(urls):
            alvo = urls
        else:
            alvo = sorted(aleatorio.sample(urls, amostra))
        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.workers)) as ex:
            resultados = list(ex.map(lambda u: verificar_url_generico(u, "pluto"), alvo))
        for url, (status, _code) in zip(alvo, resultados):
            status_url[url] = status
        contagem = Counter(status_url.values())
        mortos = contagem.get("dead", 0)
        if len(alvo) >= 20 and mortos / len(alvo) > 0.25:
            print(f"AVISO Pluto TV: {mortos}/{len(alvo)} streams da amostra retornaram 404/410; mantendo todas as entradas.", file=sys.stderr)
            status_url = {}
            contagem = Counter()
        resumo.update({
            "urls_unicas": len(urls),
            "urls_testadas": len(alvo),
            "urls_ok": contagem.get("ok", 0),
            "urls_indisponiveis_404": contagem.get("dead", 0),
            "urls_sem_resposta_ou_geo": len(urls) - sum(contagem.values()),
            "modo": "todos" if (amostra <= 0 or amostra >= len(urls)) else f"amostra de {len(alvo)}",
        })
        print(f"Pluto TV Brasil: verificação ({resumo['modo']}) {contagem.get('ok', 0)} ok, {contagem.get('dead', 0)} 404/410")
    else:
        resumo["urls_unicas"] = len(urls)

    finais, removidos = resolver_generico(entradas, status_url)
    resumo.update(removidos)
    resumo["tempo_segundos"] = round(time.time() - t0, 1)
    return finais, resumo


# ---------------------------------------------------------------------------
# Verificação genérica de streams (HLS/MP4)
# ---------------------------------------------------------------------------
def verificar_url_generico(url: str, source_id: str, timeout: int = 20) -> tuple[str, int]:
    codigo = 0
    headers = dict(STREAM_HEADERS)
    eh_mp4 = source_id in ("retina", "ia") or ".mp4" in url.lower()
    if eh_mp4:
        headers["Range"] = "bytes=0-1023"
    for tentativa in range(2):
        try:
            req = Request(url, headers=headers)
            with urlopen(req, timeout=timeout) as resp:
                codigo = int(resp.status)
                if codigo in (200, 206):
                    ct = (resp.headers.get("Content-Type") or "").lower()
                    if source_id == "pluto" or ".m3u8" in url.lower():
                        inicio = resp.read(64)
                        return ("ok", codigo) if inicio.startswith(b"#EXTM3U") else ("unknown", codigo)
                    if "html" in ct:
                        return "unknown", codigo
                    resp.read(32)
                    return "ok", codigo
                return "unknown", codigo
        except HTTPError as exc:
            codigo = int(exc.code)
            if codigo in (404, 410):
                if tentativa == 0:
                    time.sleep(0.4)
                    continue
                return "dead", codigo
            return "unknown", codigo
        except (URLError, TimeoutError, OSError):
            if tentativa == 0:
                time.sleep(0.5)
                continue
            return "unknown", 0
    return "unknown", codigo


# ---------------------------------------------------------------------------
# Retina Latina
# ---------------------------------------------------------------------------
RETINA_BASE = "https://www.retinalatina.org"
RETINA_AJAX = RETINA_BASE + "/wp-admin/admin-ajax.php?action=catalogofilter"
RETINA_CAPI = "https://capi.cdnmedia.tv/json/video/"
RETINA_STORAGE = "https://storage.cdnmedia.tv/video/retina/"
RETINA_HEADERS = {
    **HTML_HEADERS,
    "Content-Type": "application/json",
    "Origin": RETINA_BASE,
    "Referer": RETINA_BASE + "/catalogo/",
}
FLAGS_PAIS = {
    "🇦🇷": "AR", "🇧🇴": "BO", "🇧🇷": "BR", "🇨🇱": "CL", "🇨🇴": "CO",
    "🇨🇷": "CR", "🇨🇺": "CU", "🇩🇴": "DO", "🇪🇨": "EC", "🇸🇻": "SV",
    "🇬🇹": "GT", "🇭🇳": "HN", "🇲🇽": "MX", "🇳🇮": "NI", "🇵🇦": "PA",
    "🇵🇾": "PY", "🇵🇪": "PE", "🇵🇷": "PR", "🇪🇸": "ES", "🇺🇾": "UY",
    "🇻🇪": "VE",
}
PAISES_NOMES = {
    "colombia": "CO", "peru": "PE", "perú": "PE", "mexico": "MX", "méxico": "MX",
    "argentina": "AR", "bolivia": "BO", "chile": "CL", "ecuador": "EC",
    "uruguay": "UY", "cuba": "CU", "brasil": "BR", "brazil": "BR",
    "venezuela": "VE", "panama": "PA", "panamá": "PA", "costa rica": "CR",
    "republica dominicana": "DO", "república dominicana": "DO", "paraguay": "PY",
    "espana": "ES", "españa": "ES", "guatemala": "GT", "honduras": "HN",
    "nicaragua": "NI", "el salvador": "SV", "puerto rico": "PR",
}


def html_texto(html: str) -> str:
    s = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", html or "", flags=re.S | re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    return normalizar_espacos(html_lib.unescape(s))


def retina_titulo_h1(html: str) -> str:
    m = re.search(r"<h1[^>]*>(.*?)</h1>", html or "", re.S | re.I)
    if not m:
        return ""
    return normalizar_espacos(html_lib.unescape(re.sub(r"<[^>]+>", " ", m.group(1))))


def retina_pais(info_texto: str, html: str) -> str:
    for flag, cod in FLAGS_PAIS.items():
        if flag in info_texto:
            return cod
    m = re.search(r'Pa[ií]s de producci[oó]n:\s*([^|]+)', info_texto, re.I)
    if m:
        nome = normalizar_espacos(m.group(1)).lower()
        for chave, cod in PAISES_NOMES.items():
            if chave in nome:
                return cod
    for m in re.finditer(r'"countryOfOrigin".{0,600}?"name"\s*:\s*"([^"]+)"', html or "", re.S):
        nome = normalizar_espacos(m.group(1)).lower()
        for chave, cod in PAISES_NOMES.items():
            if chave == nome or chave in nome:
                return cod
    return ""


def retina_idioma(raw: str) -> str:
    s = strip_accents(raw or "").lower()
    if "portug" in s:
        return "Portuguese"
    if "ingl" in s:
        return "English"
    return "Spanish"


def retina_analisar_pagina(url: str, html: str) -> dict:
    info: dict = {"url": url, "erro": "", "ativo": False, "uuid": "", "h1": "", "ano": None,
                  "duracao_min": None, "documental": False, "animacao": False, "idioma": "Spanish",
                  "pais": "", "socket_br": False, "disponibilidade": "", "imagem": ""}
    if not html:
        info["erro"] = "vazio"
        return info
    texto = html_texto(html)
    info["h1"] = retina_titulo_h1(html)
    m_uuid = re.search(r"instantvideocloud\.net/#/embed/[a-f0-9]+/([0-9a-fA-F-]{36})", html)
    if m_uuid and "No disponible" not in texto[:4000]:
        info["ativo"] = True
        info["uuid"] = m_uuid.group(1).lower()
    elif m_uuid:
        # Páginas ativas podem citar "No disponible" em recomendações; o iframe manda.
        info["ativo"] = True
        info["uuid"] = m_uuid.group(1).lower()
    info["pais"] = retina_pais(texto, html)
    m_ano = re.search(r'"dateCreated"\s*:\s*"(\d{4})"', html)
    if m_ano:
        info["ano"] = int(m_ano.group(1))
    else:
        m_ano2 = re.search(r"(?:🇦🇷|🇧🇴|🇧🇷|🇨🇱|🇨🇴|🇨🇷|🇨🇺|🇩🇴|🇪🇨|🇸🇻|🇬🇹|🇭🇳|🇲🇽|🇳🇮|🇵🇦|🇵🇾|🇵🇪|🇵🇷|🇪🇸|🇺🇾|🇻🇪)[^|]{0,50}\|\s*(\d{4})\s*\|", texto)
        if m_ano2:
            info["ano"] = int(m_ano2.group(1))
    m_min = re.search(r"(\d+)\s*min\.", texto)
    if m_min:
        info["duracao_min"] = int(m_min.group(1))
    # Ficha técnica: "Dirección: ... | Cortometraje | Ficción | Animación | ... | Idioma: español"
    m_ficha = re.search(r"Direcci[oó]n:\s*(.*?Idioma:\s*[^|]{1,80})", texto, re.S)
    ficha = m_ficha.group(1) if m_ficha else ""
    if not ficha:
        idx = texto.find("Idioma:")
        if idx >= 0:
            ficha = texto[max(0, idx - 400):idx + 120]
    tokens = [t.strip() for t in ficha.split("|")] if ficha else []
    info["documental"] = any(re.fullmatch(r"Documental", t, re.I) for t in tokens)
    info["animacao"] = any(re.fullmatch(r"Animaci[oó]n", t, re.I) for t in tokens)
    if not ficha:
        m_gen = re.search(r'"genre"\s*:\s*\[([^\]]*)\]', html)
        if m_gen:
            g = m_gen.group(1)
            info["documental"] = "Documental" in g
            info["animacao"] = "Animación" in g or "Animacion" in g
    m_idioma = re.search(r"Idioma:\s*([^|]{1,80})", ficha or texto)
    if m_idioma:
        info["idioma"] = retina_idioma(m_idioma.group(1))
    m_disp = re.search(r"Disponible para\s*-\s*(.*?)\s*-\s*hasta", texto, re.I)
    if m_disp:
        disp = normalizar_espacos(m_disp.group(1))
        info["disponibilidade"] = disp
        dl = disp.lower()
        if "no disponible en brasil" in dl or "excepto brasil" in dl or "sin brasil" in dl:
            info["socket_br"] = True
    m_img = re.search(r'<meta[^>]+property="og:image"[^>]+content="([^"]+)"', html)
    if m_img:
        info["imagem"] = normalizar_espacos(html_lib.unescape(m_img.group(1)))
    return info


def retina_carregar_cache(usar_cache: bool) -> dict:
    if usar_cache:
        c = ler_cache("retina_cache.json")
        if isinstance(c, dict):
            base = {"catalogo_links": [], "series_slugs": [], "series_info": {}, "paginas": {}, "capi": {}}
            for k, v in base.items():
                if not isinstance(c.get(k), type(v)):
                    c[k] = v
            return c
    return {"catalogo_links": [], "series_slugs": [], "series_info": {}, "paginas": {}, "capi": {}}


def retina_catalogo_links(cache: dict, usar_cache: bool) -> list[str]:
    if usar_cache and cache.get("catalogo_links"):
        return cache["catalogo_links"]
    links: list[str] = []
    vistos: set[str] = set()
    page = 0
    paginas = 1
    while page < min(paginas, 80):
        payload = json.dumps({"pais": "", "genero": "", "duracion": "", "page": page}).encode("utf-8")
        try:
            bruto = http_get(RETINA_AJAX, timeout=40, tries=3, headers=RETINA_HEADERS,
                             data=payload, method="POST")
            dados = json.loads(bruto.decode("utf-8", "replace").strip())
        except Exception as exc:  # noqa: BLE001
            if page == 0:
                raise RuntimeError(f"falha ao consultar catálogo Retina Latina: {exc}")
            print(f"AVISO Retina Latina: falha na página {page} do catálogo: {exc}", file=sys.stderr)
            break
        info = dados.get("datos") or {}
        html = info.get("datos") or ""
        try:
            paginas = int(info.get("paginasresultado") or paginas)
        except (TypeError, ValueError):
            paginas = paginas
        novos = re.findall(r'href="(https://www\.retinalatina\.org/peliculas/[^"#?]+)"', html)
        if not novos:
            break
        for link in novos:
            link = link.rstrip("/") + "/"
            if link not in vistos:
                vistos.add(link)
                links.append(link)
        page += 1
    if not links:
        raise RuntimeError("catálogo Retina Latina vazio")
    cache["catalogo_links"] = links
    return links


def retina_series_slugs(cache: dict, usar_cache: bool) -> list[str]:
    if usar_cache and cache.get("series_slugs"):
        return cache["series_slugs"]
    slugs: list[str] = []
    vistos: set[str] = set()
    page = 1
    while page <= 30:
        url = RETINA_BASE + "/explora/series/" + ("" if page == 1 else f"page/{page}/")
        try:
            html = http_get(url, timeout=40, tries=2, headers=HTML_HEADERS).decode("utf-8", "replace")
        except Exception as exc:  # noqa: BLE001
            if page == 1:
                print(f"AVISO Retina Latina: falha ao listar séries: {exc}", file=sys.stderr)
                break
            break
        links = sorted(set(re.findall(r'href="https://www\.retinalatina\.org/series/([^"#?/]+)/?"', html)))
        novos = [s for s in links if s not in vistos]
        if not novos:
            break
        for slug in links:
            if slug not in vistos:
                vistos.add(slug)
                slugs.append(slug)
        page += 1
    cache["series_slugs"] = slugs
    return slugs


def retina_analisar_serie(url: str, html: str) -> dict:
    info = {"url": url, "titulo": retina_titulo_h1(html), "episodes": []}
    if not html:
        return info
    episodios: list[dict] = []
    vistos: set[str] = set()
    ultimo_fim = 0
    temporada = 1
    ultimo_cap = 0
    for m in re.finditer(r'<a\b[^>]*href="(https://www\.retinalatina\.org/peliculas/[^"#?]+)"[^>]*>(.*?)</a>',
                         html, re.S | re.I):
        href = m.group(1).rstrip("/") + "/"
        inner = m.group(2)
        inner_txt = html_texto(inner)
        if "Cap." not in inner_txt and "episodio" not in inner.lower():
            continue
        if href in vistos:
            continue
        gap = html[ultimo_fim:m.start()]
        mt = re.search(r"Temporada\s*(\d+)", gap, re.I)
        if mt:
            temporada = int(mt.group(1))
            ultimo_cap = 0
        mc = re.search(r"Cap\.?\s*(\d+)", inner_txt, re.I)
        if mc:
            cap = int(mc.group(1))
        else:
            cap = ultimo_cap + 1
        if cap < ultimo_cap:
            temporada += 1
            ultimo_cap = 0
        if cap <= 0:
            cap = ultimo_cap + 1
        ultimo_cap = cap
        titulo = ""
        m_alt = re.search(r'alt="Imagen destacada del episodio\s+([^"]+)"', inner, re.I)
        if m_alt:
            titulo = normalizar_espacos(html_lib.unescape(m_alt.group(1)))
        else:
            m_h3 = re.search(r"<h3[^>]*>(.*?)</h3>", inner, re.S | re.I)
            if m_h3:
                titulo = normalizar_espacos(html_lib.unescape(re.sub(r"<[^>]+>", " ", m_h3.group(1))))
        vistos.add(href)
        episodios.append({
            "season": temporada,
            "episode": cap,
            "url": href,
            "titulo": titulo,
        })
        ultimo_fim = m.end()
    info["episodes"] = episodios
    return info


def retina_series_info(cache: dict, usar_cache: bool, slugs: list[str], workers: int) -> dict[str, dict]:
    atual: dict = cache.get("series_info") if isinstance(cache.get("series_info"), dict) else {}
    faltando = [s for s in slugs if s not in atual]
    if faltando:
        def baixar(slug: str):
            url = f"{RETINA_BASE}/series/{slug}/"
            try:
                html = http_get(url, timeout=35, tries=3, headers=HTML_HEADERS).decode("utf-8", "replace")
                return slug, retina_analisar_serie(url, html), None
            except Exception as exc:  # noqa: BLE001
                return slug, None, str(exc)

        erros: list[str] = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
            for slug, info, erro in ex.map(baixar, faltando):
                if erro is not None:
                    erros.append(f"{slug}: {erro}")
                    continue
                if info:
                    atual[slug] = info
        if erros:
            print(f"AVISO Retina Latina: {len(erros)} séries sem página: {erros[:3]}", file=sys.stderr)
    cache["series_info"] = atual
    return atual


def retina_buscar_paginas(urls: list[str], cache: dict, usar_cache: bool, workers: int) -> dict[str, dict]:
    atual: dict = cache.get("paginas") if isinstance(cache.get("paginas"), dict) else {}
    faltando = [u for u in urls if u not in atual]
    if faltando:
        def baixar(url: str):
            try:
                html = http_get(url, timeout=35, tries=2, headers=HTML_HEADERS).decode("utf-8", "replace")
                return url, retina_analisar_pagina(url, html), None
            except Exception as exc:  # noqa: BLE001
                return url, {"url": url, "erro": str(exc), "ativo": False}, str(exc)

        erros: list[str] = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
            for url, info, erro in ex.map(baixar, faltando):
                if erro is not None:
                    erros.append(f"{url}: {erro}")
                atual[url] = info
        if erros:
            print(f"AVISO Retina Latina: {len(erros)} páginas falharam: {erros[:3]}", file=sys.stderr)
        cache["paginas"] = atual
    return atual


def retina_buscar_capi(uuids: list[str], cache: dict, usar_cache: bool, workers: int) -> dict[str, dict]:
    atual: dict = cache.get("capi") if isinstance(cache.get("capi"), dict) else {}
    faltando = [u for u in uuids if u not in atual]
    if faltando:
        def baixar(uuid: str):
            try:
                bruto = http_get(RETINA_CAPI + uuid, timeout=30, tries=2, headers=HTML_HEADERS)
                dados = json.loads(bruto.decode("utf-8", "replace"))
                if not isinstance(dados, dict):
                    dados = {"erro": "json inválido"}
                return uuid, dados, None
            except Exception as exc:  # noqa: BLE001
                return uuid, {"erro": str(exc)}, str(exc)

        erros = 0
        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
            for uuid, dados, erro in ex.map(baixar, faltando):
                atual[uuid] = dados
                if erro is not None:
                    erros += 1
        if erros:
            print(f"AVISO Retina Latina: {erros} metadados de vídeo falharam", file=sys.stderr)
        cache["capi"] = atual
    return atual


def retina_stream_url(capi: dict) -> str:
    if not isinstance(capi, dict):
        return ""
    if str(capi.get("videoIsActive", "1")).lower() in ("0", "false", "no", "none"):
        return ""
    streams = capi.get("streams") or []
    # Apenas MP4 direto: o HLS do CDN da Retina Latina exige Referer e não
    # funciona de forma confiável em players M3U.
    candidatos = [
        s for s in streams
        if isinstance(s, dict) and str(s.get("name") or "").lower().endswith((".mp4", ".m4v"))
    ]
    if not candidatos:
        return ""

    def rank(s: dict):
        try:
            tx = int(s.get("vdoTx") or 0)
        except (TypeError, ValueError):
            tx = 0
        return tx

    melhor = max(candidatos, key=rank)
    nome = str(melhor["name"]).strip().lstrip("/")
    return RETINA_STORAGE + quote(nome, safe="")


def retina_duracao(capi: dict, info: dict) -> int:
    valor = capi.get("duration") if isinstance(capi, dict) else None
    try:
        n = int(float(valor))
        if n > 0:
            return n
    except (TypeError, ValueError):
        pass
    if info.get("duracao_min"):
        return int(info["duracao_min"]) * 60
    return 0


def retina_slug_url(url: str) -> str:
    seg = urlsplit(url).path.rstrip("/").split("/")[-1] or "sem-slug"
    s = strip_accents(seg).lower()
    s = re.sub(r"[^a-z0-9-]+", "-", s).strip("-")
    return s or "sem-slug"


def retina_montar_entradas(catalog_links: list[str], series_info: dict[str, dict],
                           paginas: dict[str, dict], capi_map: dict[str, dict]) -> list[dict]:
    meta = FONTES["retina"]
    entradas: list[dict] = []
    usados_url: set[str] = set()
    usados_uuid: set[str] = set()

    def criar_entrada(*, tvg_id: str, display: str, slug: str, media: str,
                      season: int, episode: int, titulo: str, url: str, info: dict,
                      capi: dict, ep_titulo: str = "") -> dict:
        grupo = GRUPOS[(slug, media)]
        return {
            "source_id": "retina",
            "content_id": tvg_id,
            "content_key": RE_SUFIXO_EP.sub("", tvg_id),
            "id_episodio": 0,
            "slug": slug,
            "media": media,
            "group": grupo,
            "season": season,
            "episode": episode,
            "display": sanitize_name(display)[:300].strip(),
            "tvg_id": tvg_id,
            "logo": normalizar_espacos(capi.get("prevPic") or info.get("imagem") or ""),
            "url": url,
            "duracao": retina_duracao(capi, info),
            "titulo": titulo,
            "ep_titulo": ep_titulo,
            "fonte": meta["fonte"],
            "language": info.get("idioma") or "Spanish",
            "country": info.get("pais") or "",
            "licenca": "",
            "directives": [RETINA_UA_DIRECTIVA],
        }

    # Séries primeiro (para que seus episódios tenham prioridade sobre o catálogo de filmes).
    for series_slug in sorted(series_info.keys()):
        serie = series_info.get(series_slug) or {}
        titulo_serie = normalizar_espacos(serie.get("titulo") or series_slug)
        validos: list[dict] = []
        for ep in serie.get("episodes") or []:
            url_pag = ep.get("url", "")
            info = paginas.get(url_pag) or {}
            if not info.get("ativo") or info.get("socket_br") or not info.get("uuid"):
                continue
            if not info.get("pais"):
                continue
            capi = capi_map.get(info["uuid"]) or {}
            stream = retina_stream_url(capi)
            if not stream:
                continue
            validos.append({"ep": ep, "info": info, "capi": capi, "stream": stream})
        if not validos:
            continue
        doc = bool(validos[0]["info"].get("documental"))
        slug = "documentarios" if doc else "series"
        for item in validos:
            ep = item["ep"]
            info = item["info"]
            capi = item["capi"]
            season = int(ep.get("season") or 1)
            episode = int(ep.get("episode") or 1)
            ep_titulo = normalizar_espacos(ep.get("titulo") or info.get("h1") or "")
            display = f"{titulo_serie} - S{season:02d}E{episode:02d}"
            if ep_titulo and ep_titulo.lower() != titulo_serie.lower() and not RE_EPISODIO_GENERICO.match(ep_titulo):
                display += f" - {ep_titulo}"
            tvg_id = f"retina-vod-serie-{series_slug}-s{season:02d}e{episode:02d}"
            entradas.append(criar_entrada(
                tvg_id=tvg_id, display=display, slug=slug, media="series",
                season=season, episode=episode, titulo=titulo_serie,
                url=item["stream"], info=info, capi=capi, ep_titulo=ep_titulo,
            ))
            usados_url.add(ep.get("url", ""))
            usados_uuid.add(info["uuid"])

    # Filmes do catálogo ativo.
    for url_pag in catalog_links:
        if url_pag in usados_url:
            continue
        info = paginas.get(url_pag) or {}
        if not info.get("ativo") or info.get("socket_br") or not info.get("uuid"):
            continue
        if info["uuid"] in usados_uuid:
            continue
        if not info.get("pais"):
            continue
        capi = capi_map.get(info["uuid"]) or {}
        stream = retina_stream_url(capi)
        if not stream:
            continue
        titulo = normalizar_espacos(info.get("h1") or capi.get("title") or "Sem título")
        ano = info.get("ano")
        display = titulo
        if ano and not RE_ANO_FINAL.search(display):
            display = f"{titulo} ({int(ano)})"
        slug = "documentarios" if info.get("documental") else "filmes"
        film_slug = retina_slug_url(url_pag)
        tvg_id = f"retina-vod-{film_slug}"
        entradas.append(criar_entrada(
            tvg_id=tvg_id, display=display, slug=slug, media="movie",
            season=0, episode=0, titulo=titulo, url=stream, info=info, capi=capi,
        ))
        usados_url.add(url_pag)
        usados_uuid.add(info["uuid"])
    return entradas


def coletar_fonte_retina(args, pais_global: str) -> tuple[list[dict], dict]:
    t0 = time.time()
    cache = retina_carregar_cache(args.usar_cache)
    links = retina_catalogo_links(cache, args.usar_cache)
    slugs = retina_series_slugs(cache, args.usar_cache)
    series_info = retina_series_info(cache, args.usar_cache, slugs, workers=args.workers)
    urls_ep = sorted({ep["url"] for s in series_info.values() for ep in (s.get("episodes") or [])})
    urls_paginas = sorted(set(links) | set(urls_ep))
    print(f"Retina Latina: {len(links)} filmes no catálogo, {len(series_info)} séries ({len(urls_ep)} episódios listados); {len(urls_paginas)} páginas")
    paginas = retina_buscar_paginas(urls_paginas, cache, args.usar_cache, workers=args.workers)
    ativos = [info for info in paginas.values() if info.get("ativo") and info.get("uuid") and not info.get("socket_br")]
    uuids = sorted({info["uuid"] for info in ativos})
    print(f"Retina Latina: {len(ativos)} páginas ativas, consultando {len(uuids)} metadados de vídeo...")
    capi_map = retina_buscar_capi(uuids, cache, args.usar_cache, workers=args.workers)
    entradas = retina_montar_entradas(links, series_info, paginas, capi_map)
    gravar_cache("retina_cache.json", cache)
    if not entradas:
        raise RuntimeError("nenhuma entrada Retina Latina montada")
    print(f"Retina Latina: {len(entradas)} entradas ({sum(1 for e in entradas if e['media'] == 'movie')} filmes, {sum(1 for e in entradas if e['media'] == 'series')} episódios)")

    status_url: dict[str, str] = {}
    verificar = not args.sem_verificar_streams
    resumo: dict = {"verificacao_habilitada": verificar}
    urls = sorted({e["url"] for e in entradas})
    if verificar:
        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.workers)) as ex:
            resultados = list(ex.map(lambda u: verificar_url_generico(u, "retina", timeout=25), urls))
        for url, (status, _code) in zip(urls, resultados):
            status_url[url] = status
        contagem = Counter(status_url.values())
        mortos = contagem.get("dead", 0)
        if len(urls) >= 20 and mortos / len(urls) > 0.25:
            print(f"AVISO Retina Latina: {mortos}/{len(urls)} MP4 retornaram 404/410; mantendo todas as entradas.", file=sys.stderr)
            status_url = {u: "unknown" for u in urls}
            contagem = Counter(status_url.values())
        resumo.update({
            "urls_unicas": len(urls),
            "urls_testadas": len(urls),
            "urls_ok": contagem.get("ok", 0),
            "urls_indisponiveis_404": contagem.get("dead", 0),
            "urls_sem_resposta_ou_geo": contagem.get("unknown", 0),
        })
        print(f"Retina Latina: MP4 {contagem.get('ok', 0)} ok, {contagem.get('dead', 0)} 404/410, {contagem.get('unknown', 0)} sem resposta")
    else:
        resumo["urls_unicas"] = len(urls)

    finais, removidos = resolver_generico(entradas, status_url)
    resumo.update(removidos)
    resumo["tempo_segundos"] = round(time.time() - t0, 1)
    return finais, resumo


# ---------------------------------------------------------------------------
# Internet Archive: curadoria estrita de Blender Open Movies
# ---------------------------------------------------------------------------
IA_METADATA_BASE = "https://archive.org/metadata/"
IA_DOWNLOAD_BASE = "https://archive.org/download/"
IA_THUMB_BASE = "https://archive.org/services/img/"
IA_CURADORIA = [
    {
        "id": "BigBuckBunnyFULLHD60FPS",
        "titulo": "Big Buck Bunny",
        "ano": 2008,
        "arquivo": "Big Buck Bunny - FULL HD 60FPS.mp4",
    },
    {
        "id": "Sintel",
        "titulo": "Sintel",
        "ano": 2010,
        "arquivo": "sintel-2048-stereo.mp4",
    },
    {
        "id": "ElephantsDream_628",
        "titulo": "Elephants Dream",
        "ano": 2006,
        "arquivo": "ElephantsDream_720p_DivXPlus_512kb.mp4",
    },
    {
        "id": "CosmosLaundromatFirstCycle",
        "titulo": "Cosmos Laundromat: First Cycle",
        "ano": 2015,
        "arquivo": "Cosmos Laundromat - First Cycle (1080p).mp4",
    },
    {
        "id": "Glass_201703",
        "titulo": "Glass",
        "ano": 2015,
        "arquivo": "Glass.mp4",
    },
    {
        "id": "CaminandesLlamigos",
        "titulo": "Caminandes 3: Llamigos",
        "ano": 2016,
        "arquivo": "Caminandes_ Llamigos-1080p.mp4",
    },
    {
        "id": "agent327operationbarbershop",
        "titulo": "Agent 327: Operation Barbershop",
        "ano": 2017,
        "arquivo": "agent327-1080.mp4",
    },
    {
        "id": "hero_20260106",
        "titulo": "Hero",
        "ano": 2018,
        "arquivo": "hero.mp4",
    },
    {
        "id": "springopenmovie",
        "titulo": "Spring",
        "ano": 2019,
        "arquivo": "springopenmovie.mp4",
    },
    {
        "id": "sprite-fright",
        "titulo": "Sprite Fright",
        "ano": 2021,
        "arquivo": "Sprite Fright - Open Movie by Blender Studio-804p.mp4",
    },
    {
        "id": "wing_it",
        "titulo": "Wing It!",
        "ano": 2023,
        "arquivo": "wing_it.mp4",
    },
    {
        "id": "Tears-of-Steel",
        "titulo": "Tears of Steel",
        "ano": 2012,
        "arquivo": "tears_of_steel_1080p.mp4",
    },
    {
        "id": "charge_202601",
        "titulo": "Charge",
        "ano": 2022,
        "arquivo": "Charge.mp4",
    },
    {
        "id": "coffee-run",
        "titulo": "Coffee Run",
        "ano": 2020,
        "arquivo": "Coffee Run.mp4",
    },
]


def ia_licenca(raw_url: str) -> tuple[str, str] | None:
    """Valida URL Creative Commons e retorna (rótulo, url) ou None.

    Aceita apenas CC BY / CC BY-ND / CC BY-SA (sem NC), em creativecommons.org.
    """
    url = str(raw_url or "").strip()
    if not url:
        return None
    partes = urlsplit(url)
    host = (partes.hostname or "").lower()
    if host not in ("creativecommons.org", "www.creativecommons.org"):
        return None
    segs = [s for s in partes.path.split("/") if s]
    if len(segs) < 3 or segs[0].lower() != "licenses":
        return None
    codigo = segs[1].upper()
    versao = segs[2]
    if codigo not in ("BY", "BY-ND", "BY-SA"):
        return None
    if not re.fullmatch(r"\d\.\d", versao):
        return None
    juris = ""
    if len(segs) >= 4 and re.fullmatch(r"[a-z]{2}", segs[3].lower()):
        juris = " " + segs[3].upper()
    return f"CC {codigo} {versao}{juris}", url


def ia_coletar_metadata(usar_cache: bool, workers: int) -> dict[str, dict]:
    cache_nome = "ia_metadata.json"
    em_cache = ler_cache(cache_nome)
    resultado: dict[str, dict] = dict(em_cache) if isinstance(em_cache, dict) else {}
    ids = [r["id"] for r in IA_CURADORIA]
    if not usar_cache:
        resultado = {}
    faltando = [i for i in ids if i not in resultado]

    def baixar(iid: str):
        try:
            bruto = http_get(IA_METADATA_BASE + quote(iid, safe=""), timeout=35, tries=3,
                             headers=HTML_HEADERS)
            dados = json.loads(bruto.decode("utf-8", "replace"))
            if not isinstance(dados, dict) or not isinstance(dados.get("metadata"), dict):
                return iid, None, "metadados ausentes"
            return iid, dados, None
        except Exception as exc:  # noqa: BLE001
            return iid, None, str(exc)

    if faltando:
        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, min(workers, 8))) as ex:
            for iid, dados, erro in ex.map(baixar, faltando):
                if erro is not None:
                    print(f"AVISO Internet Archive: falha em {iid}: {erro}", file=sys.stderr)
                    continue
                resultado[iid] = dados
    gravar_cache(cache_nome, resultado)
    return resultado


def ia_montar_entradas(metadata: dict[str, dict]) -> list[dict]:
    meta = FONTES["ia"]
    entradas: list[dict] = []
    for reg in IA_CURADORIA:
        iid = reg["id"]
        dados = metadata.get(iid)
        if not isinstance(dados, dict):
            continue
        campos = dados.get("metadata") or {}
        licenca = ia_licenca(campos.get("licenseurl"))
        if licenca is None:
            print(f"AVISO Internet Archive: {iid} sem licença CC BY/BY-ND/BY-SA explícita; ignorado.", file=sys.stderr)
            continue
        rotulo_lic, _url_lic = licenca
        criador = f"{campos.get('creator') or ''} {campos.get('publisher') or ''}".lower()
        if "blender" not in criador and "roosendaal" not in criador:
            print(f"AVISO Internet Archive: {iid} não é criação oficial Blender; ignorado.", file=sys.stderr)
            continue
        arquivos = dados.get("files") or []
        alvo = None
        for f in arquivos:
            if isinstance(f, dict) and str(f.get("name") or "") == reg["arquivo"]:
                alvo = f
                break
        if alvo is None:
            print(f"AVISO Internet Archive: arquivo {reg['arquivo']!r} ausente em {iid}; ignorado.", file=sys.stderr)
            continue
        try:
            duracao = int(float(alvo.get("length") or 0))
        except (TypeError, ValueError):
            duracao = 0
        titulo = normalizar_espacos(reg["titulo"])
        display = titulo
        if reg.get("ano") and not RE_ANO_FINAL.search(display):
            display = f"{titulo} ({int(reg['ano'])})"
        url = f"{IA_DOWNLOAD_BASE}{quote(iid, safe='')}/{quote(reg['arquivo'], safe='')}"
        entradas.append({
            "source_id": "ia",
            "content_id": iid,
            "content_key": f"ia-vod-{iid}",
            "id_episodio": 0,
            "slug": "filmes",
            "media": "movie",
            "group": GRUPOS[("filmes", "movie")],
            "season": 0,
            "episode": 0,
            "display": sanitize_name(display)[:300].strip(),
            "tvg_id": f"ia-vod-{iid}",
            "logo": f"{IA_THUMB_BASE}{quote(iid, safe='')}",
            "url": url,
            "duracao": duracao,
            "titulo": titulo,
            "ep_titulo": "",
            "fonte": meta["fonte"],
            "language": "English",
            "country": "NL",
            "licenca": rotulo_lic,
            "licenca_url": _url_lic,
            "directives": [],
        })
    return entradas


def coletar_fonte_ia(args, pais_global: str) -> tuple[list[dict], dict]:
    t0 = time.time()
    metadata = ia_coletar_metadata(args.usar_cache, workers=args.workers)
    entradas = ia_montar_entradas(metadata)
    if not entradas:
        raise RuntimeError("nenhuma entrada do Internet Archive passou na curadoria")
    print(f"Internet Archive: {len(entradas)} filmes Blender com licença CC explícita")

    resumo: dict = {"verificacao_habilitada": not args.sem_verificar_streams}
    urls = sorted({e["url"] for e in entradas})
    status_url: dict[str, str] = {}
    if not args.sem_verificar_streams:
        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.workers)) as ex:
            resultados = list(ex.map(lambda u: verificar_url_generico(u, "ia", timeout=25), urls))
        for url, (status, _code) in zip(urls, resultados):
            status_url[url] = status
        contagem = Counter(status_url.values())
        mortos = contagem.get("dead", 0)
        if len(urls) >= 5 and mortos / len(urls) > 0.25:
            print(f"AVISO Internet Archive: {mortos}/{len(urls)} arquivos retornaram 404/410; mantendo todas as entradas.", file=sys.stderr)
            status_url = {u: "unknown" for u in urls}
            contagem = Counter(status_url.values())
        resumo.update({
            "urls_unicas": len(urls),
            "urls_testadas": len(urls),
            "urls_ok": contagem.get("ok", 0),
            "urls_indisponiveis_404": contagem.get("dead", 0),
            "urls_sem_resposta_ou_geo": contagem.get("unknown", 0),
        })
        print(f"Internet Archive: MP4 {contagem.get('ok', 0)} ok, {contagem.get('dead', 0)} 404/410, {contagem.get('unknown', 0)} sem resposta")
    else:
        resumo["urls_unicas"] = len(urls)

    finais, removidos = resolver_generico(entradas, status_url)
    resumo.update(removidos)
    resumo["tempo_segundos"] = round(time.time() - t0, 1)
    return finais, resumo


# ---------------------------------------------------------------------------
# Resolução de duplicados e ordenação global
# ---------------------------------------------------------------------------
def chave_ordenacao_global(e: dict):
    fonte_rank = FONTES_ORDEM.index(e["source_id"]) if e.get("source_id") in FONTES_ORDEM else 99
    return (
        ORDEM_CATEGORIA.get(e["slug"], 99),
        0 if e["media"] == "movie" else 1,
        norm_sort(e.get("titulo") or e.get("display") or ""),
        fonte_rank,
        int(e.get("season") or 0),
        int(e.get("episode") or 0),
        e.get("tvg_id") or "",
    )


def resolver_generico(entradas: list[dict], status_url: dict[str, str]) -> tuple[list[dict], dict]:
    """Remove streams mortos (404/410), URLs repetidas e duplicatas lógicas."""
    vivas: list[dict] = []
    removidas_mortas = 0
    for e in entradas:
        if status_url.get(e["url"]) == "dead":
            removidas_mortas += 1
            continue
        vivas.append(e)

    por_url: dict[str, list[dict]] = defaultdict(list)
    for e in vivas:
        por_url[e["url"]].append(e)
    unicas: list[dict] = []
    removidas_url = 0
    for url in sorted(por_url):
        grupo = por_url[url]
        if len(grupo) == 1:
            unicas.append(grupo[0])
            continue
        grupo = sorted(grupo, key=lambda e: (
            0 if status_url.get(e["url"]) == "ok" else 1,
            0 if e["media"] == "movie" else 1,
            -int(e.get("duracao") or 0),
            e.get("tvg_id") or "",
        ))
        unicas.append(grupo[0])
        removidas_url += len(grupo) - 1

    por_logica: dict[tuple, list[dict]] = defaultdict(list)
    for e in unicas:
        if e["media"] == "movie":
            chave = (e["source_id"], e["content_key"])
        else:
            chave = (e["source_id"], e["content_key"], int(e.get("season") or 0), int(e.get("episode") or 0))
        por_logica[chave].append(e)
    finais: list[dict] = []
    removidas_logicas = 0
    for chave in sorted(por_logica, key=lambda k: str(k)):
        grupo = por_logica[chave]
        if len(grupo) == 1:
            finais.append(grupo[0])
            continue
        grupo = sorted(grupo, key=lambda e: (
            0 if status_url.get(e["url"]) == "ok" else 1,
            -int(e.get("duracao") or 0),
            e.get("tvg_id") or "",
        ))
        finais.append(grupo[0])
        removidas_logicas += len(grupo) - 1

    finais.sort(key=chave_ordenacao_global)
    return finais, {
        "entradas_removidas_indisponiveis": removidas_mortas,
        "entradas_removidas_stream_repetido": removidas_url,
        "entradas_removidas_duplicadas": removidas_logicas,
    }


# ---------------------------------------------------------------------------
# Geração dos M3U e do índice
# ---------------------------------------------------------------------------
def formatar_extinf(e: dict) -> str:
    attrs = {
        "tvg-id": e["tvg_id"],
        "tvg-name": e["display"],
        "tvg-logo": e.get("logo") or "",
        "group-title": e["group"],
        "tvg-type": e["media"],
        "tvg-language": e.get("language") or "Portuguese",
        "tvg-country": e.get("country") or "BR",
        "tipo": "vod",
        "fonte": e.get("fonte") or "",
    }
    if e.get("licenca"):
        attrs["licenca"] = e["licenca"]
    partes = [f'{k}="{sanitize_attr(str(v))}"' for k, v in attrs.items() if v]
    duracao = e["duracao"] if e.get("duracao", 0) > 0 else -1
    return f"#EXTINF:{duracao} {' '.join(partes)},{sanitize_name(e['display'])}"


def escrever_m3u(caminho: Path, entradas: list[dict]) -> None:
    linhas = ["#EXTM3U"]
    for e in entradas:
        linhas.append(formatar_extinf(e))
        for d in e.get("directives") or []:
            d = str(d).replace("\r", " ").replace("\n", " ").strip()
            if d:
                linhas.append(d)
        linhas.append(e["url"])
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text("\n".join(linhas) + "\n", encoding="utf-8")


def _stats_arquivo(caminho: Path, entradas: list[dict]) -> dict:
    return {
        "arquivo": caminho.name,
        "caminho": caminho.relative_to(ROOT).as_posix(),
        "entradas": len(entradas),
        "filmes": sum(1 for e in entradas if e["media"] == "movie"),
        "episodios": sum(1 for e in entradas if e["media"] == "series"),
        "conteudos": len({e["content_key"] for e in entradas}),
        "bytes": caminho.stat().st_size,
    }


def _agregar_verificacao(resumos: dict[str, dict]) -> dict:
    agregado: dict = {
        "verificacao_habilitada": any(bool(r.get("verificacao_habilitada")) for r in resumos.values()),
        "por_fonte": {},
    }
    for sid in FONTES_ORDEM:
        if sid in resumos:
            agregado["por_fonte"][sid] = resumos[sid]
    for chave in (
        "urls_unicas",
        "urls_testadas",
        "urls_ok",
        "urls_indisponiveis_404",
        "urls_sem_resposta_ou_geo",
        "entradas_removidas_indisponiveis",
        "entradas_removidas_stream_repetido",
        "entradas_removidas_duplicadas",
    ):
        agregado[chave] = sum(int((r or {}).get(chave) or 0) for r in resumos.values())
    return agregado


def gerar_saidas(por_fonte: dict[str, list[dict]], resumos: dict[str, dict]) -> dict:
    completas: list[dict] = []
    for sid in FONTES_ORDEM:
        completas.extend(por_fonte.get(sid) or [])
    completas.sort(key=chave_ordenacao_global)

    # 1) Lista completa unificada.
    completa_path = OUT_DIR / ARQ_COMPLETA
    escrever_m3u(completa_path, completas)
    completa_info = _stats_arquivo(completa_path, completas)

    # 2) Listas completas por fonte.
    fontes_info: list[dict] = []
    for sid in FONTES_ORDEM:
        cfg = FONTES[sid]
        entradas_fonte = [e for e in completas if e["source_id"] == sid]
        caminho_fonte = OUT_DIR / cfg["arquivo"]
        escrever_m3u(caminho_fonte, entradas_fonte)
        stats = _stats_arquivo(caminho_fonte, entradas_fonte)
        fontes_info.append({
            "id": sid,
            "nome": cfg["nome"],
            "fonte": cfg["fonte"],
            "url": cfg["url"],
            "idiomas": cfg["idiomas"],
            "pais": cfg["pais"],
            "licenca": cfg["licenca"],
            "descricao": cfg["descricao"],
            **stats,
            "verificacao_streams": resumos.get(sid) or {},
            "categorias": [],
        })

    # 3) Categorias unificadas (merged).
    categorias_info: list[dict] = []
    for cat in CATEGORIAS:
        do_cat = [e for e in completas if e["slug"] == cat["slug"]]
        caminho_cat = CAT_DIR / cat["arquivo"]
        escrever_m3u(caminho_cat, do_cat)
        info = _stats_arquivo(caminho_cat, do_cat)
        info["slug"] = cat["slug"]
        info["nome"] = cat["nome"]
        info["por_fonte"] = [
            {"id": sid, "entradas": sum(1 for e in do_cat if e["source_id"] == sid)}
            for sid in FONTES_ORDEM
            if any(e["source_id"] == sid for e in do_cat)
        ]
        categorias_info.append({
            "slug": info["slug"],
            "nome": info["nome"],
            "arquivo": info["arquivo"],
            "caminho": info["caminho"],
            "entradas": info["entradas"],
            "filmes": info["filmes"],
            "episodios": info["episodios"],
            "conteudos": info["conteudos"],
            "bytes": info["bytes"],
            "por_fonte": info["por_fonte"],
        })

    # 4) Categorias por fonte da EBC (compatibilidade com os arquivos já publicados).
    ebc_cats_info: list[dict] = []
    for sid_info in fontes_info:
        if sid_info["id"] != "ebc":
            continue
        for cat in CATEGORIAS:
            do_cat = [
                e for e in completas
                if e["source_id"] == "ebc" and e["slug"] == cat["slug"]
            ]
            caminho_cat = CAT_DIR / cat["arquivo_ebc"]
            escrever_m3u(caminho_cat, do_cat)
            info = _stats_arquivo(caminho_cat, do_cat)
            ebc_cats_info.append({
                "slug": cat["slug"],
                "nome": cat["nome"],
                "arquivo": info["arquivo"],
                "caminho": info["caminho"],
                "entradas": info["entradas"],
                "filmes": info["filmes"],
                "episodios": info["episodios"],
                "conteudos": info["conteudos"],
                "bytes": info["bytes"],
            })
        sid_info["categorias"] = ebc_cats_info

    indice = {
        "gerado_em": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "fonte": "Múltiplas fontes públicas",
        "fontes": fontes_info,
        "descricao": (
            "Listas VOD (sob demanda) reunindo filmes, séries, documentários, infantis e "
            "novelas de fontes públicas, gratuitas e legais: TV Brasil Play (EBC), Pluto TV "
            "Brasil, Retina Latina e Internet Archive (filmes abertos da Blender com licença "
            "Creative Commons explícita). Sem EPG. Entradas com tvg-type=\"movie\"/\"series\" "
            "e group-title reconhecidos por apps como o Saimo TV."
        ),
        "observacao": (
            "O VOD fica separado das listas de canais lineares. Há uma lista completa "
            "unificada (VOD-Todas-Fontes.m3u), listas completas por fonte e categorias "
            "unificadas; a TV Brasil Play também mantém suas categorias próprias. Alguns "
            "streams são restritos ao Brasil (EBC /geo) ou podem variar por região; a Retina "
            "Latina usa MP4 direto com User-Agent de navegador (diretiva EXTVLCOPT) e o "
            "Internet Archive traz a licença no atributo licenca."
        ),
        "total_entradas": completa_info["entradas"],
        "total_filmes": completa_info["filmes"],
        "total_episodios": completa_info["episodios"],
        "total_conteudos": completa_info["conteudos"],
        "completa": completa_info,
        "categorias": categorias_info,
        "verificacao_streams": _agregar_verificacao(resumos),
    }
    INDEX.parent.mkdir(parents=True, exist_ok=True)
    INDEX.write_text(json.dumps(indice, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return indice


def limpar_arquivos_orfaos() -> None:
    """Remove M3U fora do conjunto atual de arquivos."""
    esperados = {ARQ_COMPLETA} | {FONTES[sid]["arquivo"] for sid in FONTES_ORDEM}
    if not OUT_DIR.is_dir():
        return
    for caminho in OUT_DIR.glob("*.m3u"):
        if caminho.name not in esperados:
            caminho.unlink()
    if CAT_DIR.is_dir():
        esperados_cat = {c["arquivo"] for c in CATEGORIAS} | {c["arquivo_ebc"] for c in CATEGORIAS}
        for caminho in CAT_DIR.glob("*.m3u"):
            if caminho.name not in esperados_cat:
                caminho.unlink()


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main() -> int:
    parser = argparse.ArgumentParser(
        description="Gera as listas VOD públicas (EBC, Pluto TV Brasil, Retina Latina e Internet Archive)."
    )
    parser.add_argument("--usar-cache", action="store_true",
                        help="Reutiliza respostas já salvas em dados/cache/vod/ (e baixa apenas o que faltar).")
    parser.add_argument("--sem-verificar-streams", action="store_true",
                        help="Não faz requisições aos streams (execução rápida; mantém possíveis links mortos).")
    parser.add_argument("--pais", default="",
                        help="País do egresso (ex.: BR). Detectado automaticamente; fora do BR os streams /geo da EBC não são descartados.")
    parser.add_argument("--workers", type=int, default=16,
                        help="Conexões simultâneas por etapa (padrão: 16).")
    parser.add_argument("--amostra-pluto", type=int, default=80,
                        help="Quantidade de streams Pluto TV testados (0 = todos; padrão: 80).")
    args = parser.parse_args()

    t0 = time.time()
    pais = (args.pais or "").strip().upper()
    if not pais and not args.sem_verificar_streams:
        pais = ebc_detectar_pais().upper()
    if not args.sem_verificar_streams:
        print(f"Egresso detectado: {pais or 'desconhecido'}")

    por_fonte: dict[str, list[dict]] = {}
    resumos: dict[str, dict] = {}
    por_fonte["ebc"], resumos["ebc"] = coletar_fonte_ebc(args, pais)
    por_fonte["pluto"], resumos["pluto"] = coletar_fonte_pluto(args, pais, args.amostra_pluto)
    por_fonte["retina"], resumos["retina"] = coletar_fonte_retina(args, pais)
    por_fonte["ia"], resumos["ia"] = coletar_fonte_ia(args, pais)

    limpar_arquivos_orfaos()
    indice = gerar_saidas(por_fonte, resumos)
    print(
        f"OK: {indice['total_entradas']} entradas VOD unificadas "
        f"({indice['total_filmes']} filmes + {indice['total_episodios']} episódios de séries, "
        f"{indice['total_conteudos']} conteúdos) em {time.time() - t0:.1f}s"
    )
    for f in indice["fontes"]:
        print(
            f"  - {f['nome']}: {f['entradas']} entradas "
            f"({f['filmes']} filmes + {f['episodios']} episódios, {f['conteudos']} conteúdos) "
            f"-> {f['arquivo']}"
        )
    for c in indice["categorias"]:
        detalhe = ", ".join(f"{p['id']}={p['entradas']}" for p in c.get("por_fonte") or [])
        print(f"  - Categoria {c['nome']}: {c['entradas']} entradas ({c['arquivo']}) [{detalhe}]")
    removidas = sum(
        int(v or 0)
        for r in resumos.values()
        for k, v in r.items()
        if k.startswith("entradas_removidas")
    )
    if removidas:
        print(f"  Duplicados/indisponíveis removidos: {removidas}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except RuntimeError as exc:
        print(f"ERRO: {exc}", file=sys.stderr)
        raise SystemExit(1)
