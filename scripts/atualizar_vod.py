#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Gera as listas VOD (filmes e séries sob demanda) da TV Brasil Play (EBC).

Fonte pública, gratuita e legal: catálogo e episódios da API do TV Brasil Play
(https://play.ebc.com.br/v2) e streams HLS do EBC (https://videos.ebc.com.br).

O que entra:
- Filmes e especiais (Unitário não documental)
- Séries (Série/Mini-série não documental)
- Documentários (Unitário, Série e Mini-série documentais)
- Infantil (tema Infantil ou gêneros Infantil/Animação, incluindo programas infantis)
- Novelas (Super-série/Novela)

Programas jornalísticos e de entretenimento para adultos ficam de fora.
Cada entrada recebe ``tvg-type="movie"`` ou ``tvg-type="series"`` e um
``group-title`` com token reconhecido por apps como o Saimo TV (filmes, séries,
novelas etc.), além de nomes de episódios no padrão ``S01E01``.

Saída:
- listas-prontas/vod/TV-Brasil-Play-VOD.m3u (lista completa)
- listas-prontas/vod/por-categoria/TV-Brasil-Play-<Categoria>.m3u
- dados/vod.json (índice usado pelo site e pelo listas.json)

Uso:
    python3 scripts/atualizar_vod.py
    python3 scripts/atualizar_vod.py --usar-cache
    python3 scripts/atualizar_vod.py --usar-cache --sem-verificar-streams
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import re
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parent))
from m3u_core import sanitize_attr, sanitize_name  # noqa: E402

API_BASE = "https://play.ebc.com.br/v2"
STREAM_BASE = "https://videos.ebc.com.br"
ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "listas-prontas" / "vod"
CAT_DIR = OUT_DIR / "por-categoria"
INDEX = ROOT / "dados" / "vod.json"
CACHE_DIR = ROOT / "dados" / "cache" / "vod"

FONTE = "TV Brasil Play (EBC)"
FONTE_URL = "https://play.ebc.com.br/"
ARQ_COMPLETA = "TV-Brasil-Play-VOD.m3u"

UA = (
    "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Mobile Safari/537.36"
)
API_HEADERS = {
    "User-Agent": UA,
    "Accept": "application/json, text/plain, */*",
    "Origin": "https://play.ebc.com.br",
    "Referer": "https://play.ebc.com.br/",
}
STREAM_HEADERS = {
    "User-Agent": UA,
    "Accept": "*/*",
}

# Categorias exibidas no site/README e usadas nos arquivos por categoria.
CATEGORIAS = [
    {"slug": "filmes", "nome": "Filmes", "arquivo": "TV-Brasil-Play-Filmes.m3u"},
    {"slug": "series", "nome": "Séries", "arquivo": "TV-Brasil-Play-Series.m3u"},
    {"slug": "documentarios", "nome": "Documentários", "arquivo": "TV-Brasil-Play-Documentarios.m3u"},
    {"slug": "infantil", "nome": "Infantil", "arquivo": "TV-Brasil-Play-Infantil.m3u"},
    {"slug": "novelas", "nome": "Novelas", "arquivo": "TV-Brasil-Play-Novelas.m3u"},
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

ENDPOINTS_CATALOGO = [
    ("recentes", "/conteudos?limit=500&sort=dt_episodio_mais_recente&order=desc"),
    ("todos", "/conteudos?limit=500"),
    ("tema_3_entretenimento", "/conteudos/tema/3?limit=500&sort=dt_episodio_mais_recente&order=desc"),
    ("tema_1_jornalismo", "/conteudos/tema/1?limit=500&sort=dt_episodio_mais_recente&order=desc"),
    ("tema_7_infantil", "/conteudos/tema/7?limit=500&sort=dt_episodio_mais_recente&order=desc"),
    ("priorizados", "/conteudos/priorizados?limit=500"),
]

RE_EPISODIO_GENERICO = re.compile(
    r"^(?:epis[oó]dio|ep\.?|cap[ií]tulo|cap\.?)\s*\d+\s*$", re.I
)
RE_ANO_FINAL = re.compile(r"\(\d{4}\)\s*$")
RE_SERIES_EP = re.compile(r"(?<![0-9A-Za-z])S(\d{2,3})E(\d{1,3})(?![0-9A-Za-z])")
RE_URL_STREAM = re.compile(r"^https://videos\.ebc\.com\.br/(geo|play)/[A-Za-z0-9_-]+/hls/master\.m3u8$")


# ---------------------------------------------------------------------------
# HTTP e cache
# ---------------------------------------------------------------------------
def http_get(url: str, timeout: int = 60, tries: int = 3,
             headers: dict | None = None, retry_status: tuple[int, ...] = ()) -> bytes:
    """GET com tentativas. Por padrão repete em qualquer erro; ``retry_status``
    permite repetir também códigos HTTP específicos (ex.: 404)."""
    ultimo: Exception | None = None
    for tentativa in range(tries):
        try:
            req = Request(url, headers=headers or STREAM_HEADERS)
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


def ler_cache(nome: str) -> object | None:
    caminho = CACHE_DIR / nome
    if not caminho.is_file():
        return None
    try:
        return json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def gravar_cache(nome: str, dados: object) -> None:
    caminho = CACHE_DIR / nome
    caminho.parent.mkdir(parents=True, exist_ok=True)
    try:
        caminho.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


def get_json_api(path: str, cache_nome: str, usar_cache: bool,
                 timeout: int = 90, tries: int = 3,
                 retry_status: tuple[int, ...] = (404, 410)) -> object:
    if usar_cache:
        em_cache = ler_cache(cache_nome)
        if em_cache is not None:
            return em_cache
    url = path if path.startswith("http") else API_BASE + path
    dados = json.loads(http_get(url, timeout=timeout, tries=tries, headers=API_HEADERS,
                                retry_status=retry_status))
    gravar_cache(cache_nome, dados)
    return dados


# ---------------------------------------------------------------------------
# Coleta
# ---------------------------------------------------------------------------
def coletar_conteudos(usar_cache: bool) -> list[dict]:
    por_id: dict[int, dict] = {}
    falhas = 0
    for nome, endpoint in ENDPOINTS_CATALOGO:
        try:
            dados = get_json_api(endpoint, f"catalogo_{nome}.json", usar_cache)
        except Exception as exc:  # noqa: BLE001
            falhas += 1
            print(f"AVISO: falha ao consultar {endpoint}: {exc}", file=sys.stderr)
            continue
        if not isinstance(dados, list):
            falhas += 1
            continue
        for item in dados:
            if isinstance(item, dict) and item.get("id_conteudo"):
                por_id[int(item["id_conteudo"])] = item
    if falhas >= len(ENDPOINTS_CATALOGO) or len(por_id) < 100:
        raise RuntimeError(f"catálogo VOD incompleto ({len(por_id)} conteúdos, {falhas} falhas)")
    return [por_id[k] for k in sorted(por_id)]


def coletar_episodios(conteudos: list[dict], usar_cache: bool, workers: int = 12) -> dict[int, list[dict]]:
    def baixar(conteudo: dict) -> tuple[int, list[dict] | None, str | None]:
        cid = int(conteudo["id_conteudo"])
        try:
            dados = get_json_api(
                f"/conteudos/{cid}/episodios", f"episodios_{cid}.json", usar_cache,
                timeout=90, tries=4,
            )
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
        print(f"AVISO: {len(erros)} conteúdos sem episódios: {erros[:3]}", file=sys.stderr)
        if len(erros) > max(5, len(conteudos) * 0.05):
            raise RuntimeError("muitas falhas ao baixar episódios; abortando sem alterar as listas")
    return resultado


# ---------------------------------------------------------------------------
# Classificação e montagem das entradas
# ---------------------------------------------------------------------------
def normalizar_espacos(texto: object) -> str:
    s = str(texto or "").replace("\u200b", " ").replace("\ufeff", " ")
    s = re.sub(r"[\r\n\t]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def classificar(conteudo: dict) -> tuple[str, str] | None:
    """Retorna (slug_categoria, tvg_type) ou None quando não entra no VOD."""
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


def url_stream(episodio: dict) -> tuple[str, bool]:
    code = str(episodio.get("cd_identificador") or "").strip()
    internacional = episodio.get("bl_licenciado_internacional")
    geo = internacional is False or internacional == 0 or internacional == "false"
    base = "geo" if geo else "play"
    return f"{STREAM_BASE}/{base}/{code}/hls/master.m3u8", geo


def montar_entradas(conteudos: list[dict], episodios_por_conteudo: dict[int, list[dict]]) -> list[dict]:
    entradas: list[dict] = []
    for conteudo in conteudos:
        cid = int(conteudo["id_conteudo"])
        classe = classificar(conteudo)
        if classe is None:
            continue
        slug, media = classe
        grupo = GRUPOS[(slug, media)]
        titulo = normalizar_espacos(conteudo.get("nm_conteudo") or conteudo.get("nm_conteudo_curto") or f"Conteúdo {cid}")
        eps = episodios_por_conteudo.get(cid) or []

        # Ordem de fallback para episódios sem número.
        ordenados = sorted(eps, key=lambda e: (int(e.get("id_episodio") or 0),))
        fallback_seq = {id(e): i + 1 for i, e in enumerate(ordenados)}

        for ep in eps:
            code = str(ep.get("cd_identificador") or "").strip()
            if not code:
                continue
            url, geo = url_stream(ep)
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
                "content_id": cid,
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
            })
    return entradas


# ---------------------------------------------------------------------------
# Verificação de streams e duplicados
# ---------------------------------------------------------------------------
def detectar_pais() -> str:
    try:
        dados = json.loads(http_get("https://ipinfo.io/json", timeout=10, tries=1, headers=STREAM_HEADERS))
        return str(dados.get("country") or "").upper()
    except Exception:  # noqa: BLE001
        return ""


def verificar_url(url: str, timeout: int = 25) -> tuple[str, int]:
    """Retorna (status, http_code): ``ok``, ``dead`` (404/410) ou ``unknown``."""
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


def duracao_hls(code: str, geo: bool, timeout: int = 30) -> int | None:
    """Soma dos segmentos do variante de menor banda (para desempatar streams
    repetidos entre episódios/títulos diferentes)."""
    base = "geo" if geo else "play"
    master_url = f"{STREAM_BASE}/{base}/{code}/hls/master.m3u8"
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


def escolher_duplicado_url(candidatos: list[dict], verificar: bool) -> dict:
    """Escolhe uma entrada quando vários episódios/títulos apontam para o mesmo stream."""
    if len(candidatos) == 1:
        return candidatos[0]
    total_hls = None
    if verificar:
        total_hls = duracao_hls(candidatos[0]["code"], candidatos[0]["geo"])

    def chave(e: dict):
        dur = e.get("duracao") or 0
        if total_hls and dur:
            delta = abs(dur - total_hls)
        else:
            delta = 10**9
        return (delta, e.get("season") or 0, e.get("episode") or 0, e["id_episodio"], e["content_id"])

    return min(candidatos, key=chave)


def chave_logica(e: dict) -> tuple:
    if e["media"] == "movie":
        return (e["content_id"],)
    return (e["content_id"], e["season"], e["episode"])


def resolver_duplicados(entradas: list[dict], status_url: dict[str, str],
                        verificar: bool) -> tuple[list[dict], dict]:
    # 1) Remove streams mortos (404/410).
    vivas: list[dict] = []
    removidas_mortas = 0
    for e in entradas:
        if status_url.get(e["url"]) == "dead":
            removidas_mortas += 1
            continue
        vivas.append(e)

    # 2) Mesmo stream em mais de uma entrada: mantém a de duração mais compatível.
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
        # Se uma delas está ok e as outras não têm resposta, prefere a ok.
        ok = [e for e in grupo if status_url.get(e["url"]) == "ok"]
        candidatos = ok if ok else grupo
        escolhida = escolher_duplicado_url(candidatos, verificar)
        unicas.append(escolhida)
        removidas_url += len(grupo) - 1

    # 3) Mesmo conteúdo/temporada/episódio com streams diferentes (dados duplicados).
    por_logica: dict[tuple, list[dict]] = defaultdict(list)
    for e in unicas:
        por_logica[chave_logica(e)].append(e)
    finais: list[dict] = []
    removidas_logicas = 0
    for chave in sorted(por_logica, key=lambda k: str(k)):
        grupo = por_logica[chave]
        if len(grupo) == 1:
            finais.append(grupo[0])
            continue
        grupo = sorted(
            grupo,
            key=lambda e: (
                0 if status_url.get(e["url"]) == "ok" else 1,
                e["id_episodio"],
                e["code"],
            ),
        )
        finais.append(grupo[0])
        removidas_logicas += len(grupo) - 1

    finais.sort(key=chave_ordenacao)
    resumo = {
        "entradas_removidas_indisponiveis": removidas_mortas,
        "entradas_removidas_stream_repetido": removidas_url,
        "entradas_removidas_duplicadas": removidas_logicas,
    }
    return finais, resumo


def chave_ordenacao(e: dict):
    return (
        ORDEM_CATEGORIA.get(e["slug"], 99),
        0 if e["media"] == "movie" else 1,
        norm_sort(e["titulo"]),
        e["season"],
        e["episode"],
        e["id_episodio"],
        e["content_id"],
    )


def norm_sort(texto: str) -> str:
    import unicodedata
    s = unicodedata.normalize("NFKD", texto or "")
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", s.lower()).strip()


# ---------------------------------------------------------------------------
# Geração dos M3U e do índice
# ---------------------------------------------------------------------------
def formatar_extinf(e: dict) -> str:
    attrs = {
        "tvg-id": e["tvg_id"],
        "tvg-name": e["display"],
        "tvg-logo": e["logo"],
        "group-title": e["group"],
        "tvg-type": e["media"],
        "tvg-language": "Portuguese",
        "tvg-country": "BR",
        "tipo": "vod",
        "fonte": FONTE,
    }
    partes = [f'{k}="{sanitize_attr(str(v))}"' for k, v in attrs.items() if v]
    duracao = e["duracao"] if e.get("duracao", 0) > 0 else -1
    return f"#EXTINF:{duracao} {' '.join(partes)},{sanitize_name(e['display'])}"


def escrever_m3u(caminho: Path, entradas: list[dict]) -> None:
    linhas = ["#EXTM3U"]
    for e in entradas:
        linhas.append(formatar_extinf(e))
        linhas.append(e["url"])
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text("\n".join(linhas) + "\n", encoding="utf-8")


def gerar_saidas(entradas: list[dict], resumo_verif: dict, removidos: dict) -> dict:
    completas = sorted(entradas, key=chave_ordenacao)
    escrever_m3u(OUT_DIR / ARQ_COMPLETA, completas)

    categorias_info = []
    for cat in CATEGORIAS:
        do_cat = [e for e in completas if e["slug"] == cat["slug"]]
        caminho = CAT_DIR / cat["arquivo"]
        escrever_m3u(caminho, do_cat)
        categorias_info.append({
            "slug": cat["slug"],
            "nome": cat["nome"],
            "arquivo": cat["arquivo"],
            "caminho": caminho.relative_to(ROOT).as_posix(),
            "entradas": len(do_cat),
            "filmes": sum(1 for e in do_cat if e["media"] == "movie"),
            "episodios": sum(1 for e in do_cat if e["media"] == "series"),
            "conteudos": len({e["content_id"] for e in do_cat}),
            "bytes": caminho.stat().st_size,
        })

    completa_path = OUT_DIR / ARQ_COMPLETA
    completa_info = {
        "arquivo": ARQ_COMPLETA,
        "caminho": completa_path.relative_to(ROOT).as_posix(),
        "entradas": len(completas),
        "filmes": sum(1 for e in completas if e["media"] == "movie"),
        "episodios": sum(1 for e in completas if e["media"] == "series"),
        "conteudos": len({e["content_id"] for e in completas}),
        "bytes": completa_path.stat().st_size,
    }

    indice = {
        "gerado_em": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "fonte": FONTE,
        "fonte_url": FONTE_URL,
        "descricao": (
            "Listas VOD (sob demanda) com filmes, séries, documentários, infantis e novelas "
            "da TV Brasil Play (EBC), conteúdo público, gratuito e legal em PT-BR. "
            "Sem EPG. Entradas com tvg-type=\"movie\"/\"series\" e group-title reconhecidos "
            "por apps como o Saimo TV."
        ),
        "observacao": (
            "O VOD fica separado das listas de canais lineares. Alguns títulos usam streams "
            "restritos ao Brasil (videos.ebc.com.br/geo); os demais usam /play (internacional)."
        ),
        "total_entradas": len(completas),
        "total_filmes": completa_info["filmes"],
        "total_episodios": completa_info["episodios"],
        "total_conteudos": completa_info["conteudos"],
        "completa": completa_info,
        "categorias": categorias_info,
        "verificacao_streams": {**resumo_verif, **removidos},
    }
    INDEX.parent.mkdir(parents=True, exist_ok=True)
    INDEX.write_text(json.dumps(indice, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return indice


def limpar_arquivos_orfaos() -> None:
    """Remove M3U fora do índice atual (ex.: categoria renomeada em versões antigas)."""
    esperados = {ARQ_COMPLETA} | {c["arquivo"] for c in CATEGORIAS}
    if not OUT_DIR.is_dir():
        return
    for caminho in OUT_DIR.glob("*.m3u"):
        if caminho.name not in esperados:
            caminho.unlink()
    if CAT_DIR.is_dir():
        esperados_cat = {c["arquivo"] for c in CATEGORIAS}
        for caminho in CAT_DIR.glob("*.m3u"):
            if caminho.name not in esperados_cat:
                caminho.unlink()


def main() -> int:
    parser = argparse.ArgumentParser(description="Gera as listas VOD da TV Brasil Play (EBC).")
    parser.add_argument("--usar-cache", action="store_true", help="Reutiliza respostas da API já salvas em dados/cache/vod/.")
    parser.add_argument("--sem-verificar-streams", action="store_true", help="Não faz requisições aos streams (execução rápida; mantém possíveis links mortos).")
    parser.add_argument("--pais", default="", help="País do egresso (ex.: BR). Detectado automaticamente; fora do BR os streams /geo não são descartados.")
    parser.add_argument("--workers", type=int, default=16, help="Conexões simultâneas na verificação de streams (padrão: 16).")
    args = parser.parse_args()

    t0 = time.time()
    conteudos = coletar_conteudos(args.usar_cache)
    episodios = coletar_episodios(conteudos, args.usar_cache)
    total_ep = sum(len(v) for v in episodios.values())
    print(f"Catálogo TV Brasil Play: {len(conteudos)} conteúdos, {total_ep} episódios")

    entradas = montar_entradas(conteudos, episodios)
    if not entradas:
        raise RuntimeError("nenhuma entrada VOD montada; abortando")
    print(f"Entradas VOD classificadas: {len(entradas)} ({sum(1 for e in entradas if e['media'] == 'movie')} filmes, {sum(1 for e in entradas if e['media'] == 'series')} episódios)")

    status_url: dict[str, str] = {}
    verificar = not args.sem_verificar_streams
    resumo_verif: dict = {"verificacao_habilitada": verificar}
    if verificar:
        pais = (args.pais or detectar_pais()).upper()
        urls = sorted({e["url"] for e in entradas})
        pular_geo = pais != "BR"
        if pular_geo:
            print(f"Verificação de streams: egresso {pais or 'desconhecido'} (fora do Brasil); streams /geo serão mantidos sem teste.")
        alvo = [u for u in urls if not (pular_geo and "/geo/" in u)]
        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.workers)) as ex:
            resultados = list(ex.map(verificar_url, alvo))
        for url, (status, _code) in zip(alvo, resultados):
            status_url[url] = status
        for u in urls:
            status_url.setdefault(u, "unknown")

        contagem = Counter(status_url.values())
        # Proteção contra bloqueio geográfico/rate limit: se quase tudo falhar, mantém tudo.
        testados = [status_url[u] for u in alvo]
        mortos = contagem.get("dead", 0)
        if len(testados) >= 20 and mortos / len(testados) > 0.25:
            print(f"AVISO: {mortos}/{len(testados)} streams retornaram 404/410; possível bloqueio do ambiente. Mantendo todas as entradas.", file=sys.stderr)
            status_url = {u: "unknown" for u in urls}
            contagem = Counter(status_url.values())
        resumo_verif.update({
            "urls_unicas": len(urls),
            "urls_testadas": len(alvo),
            "urls_ok": contagem.get("ok", 0),
            "urls_indisponiveis_404": contagem.get("dead", 0),
            "urls_sem_resposta_ou_geo": contagem.get("unknown", 0),
            "pais_egresso": pais or "desconhecido",
            "streams_geo_nao_testados": sum(1 for u in urls if pular_geo and "/geo/" in u),
        })
        print(f"Streams: {contagem.get('ok', 0)} ok, {contagem.get('dead', 0)} 404/410, {contagem.get('unknown', 0)} sem resposta/geo (de {len(urls)} URLs únicas)")
    else:
        print("Verificação de streams desativada (--sem-verificar-streams).")

    finais, removidos = resolver_duplicados(entradas, status_url, verificar)
    limpar_arquivos_orfaos()
    indice = gerar_saidas(finais, resumo_verif, removidos)
    print(
        f"OK: {indice['total_entradas']} entradas VOD "
        f"({indice['total_filmes']} filmes + {indice['total_episodios']} episódios de séries, "
        f"{indice['total_conteudos']} conteúdos) em {time.time() - t0:.1f}s"
    )
    for c in indice["categorias"]:
        print(f"  - {c['nome']}: {c['entradas']} entradas ({c['arquivo']})")
    removidas = sum(v for k, v in removidos.items() if k.startswith("entradas_removidas"))
    if removidas:
        print(f"  Duplicados/indisponíveis removidos: {removidos}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except RuntimeError as exc:
        print(f"ERRO: {exc}", file=sys.stderr)
        raise SystemExit(1)
