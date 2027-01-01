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
- Internet Archive: filmes abertos da Blender Foundation/Blender Studio e uma
  curadoria de acervos de domínio público / Creative Commons (Prelinger,
  FedFlix/usgovfilms, feature_films, silent_films, classic_cartoons,
  animationandcartoons, classic_tv e ficção científica/terror), sempre com
  licença explícita PD/CC0/CC BY (sem NC) nos metadados.
- Wikimedia Commons: filmes, curtas, animações e documentários livres
  (domínio público / CC0 / CC BY / CC BY-SA / CC BY-ND), com URLs diretas
  upload.wikimedia.org (preferencialmente WebM/OGV/MP4).
- NASA Image and Video Library: vídeos e documentários oficiais da NASA
  (domínio público dos EUA), com arquivos MP4 diretos de images-assets.nasa.gov.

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
import hashlib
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
from urllib.parse import parse_qsl, quote, unquote, urlencode, urljoin, urlsplit, urlunsplit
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
FONTES_ORDEM = ["ebc", "pluto", "retina", "ia", "wikimedia", "nasa"]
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
        "nome": "Internet Archive (Domínio Público e CC)",
        "fonte": "Internet Archive",
        "url": "https://archive.org/",
        "arquivo": "Internet-Archive-VOD.m3u",
        "arquivo_base": "Internet-Archive",
        "idiomas": "Inglês (principal), português, espanhol e outros",
        "pais": "Internacional",
        "licenca": "Domínio público / CC0 / Creative Commons (CC BY, BY-SA, BY-ND) — curadoria",
        "descricao": (
            "Filmes abertos da Blender Foundation/Studio e curadoria de acervos públicos "
            "no Internet Archive (Prelinger, FedFlix/usgovfilms, feature_films, silent_films, "
            "classic_cartoons, animationandcartoons, classic_tv e ficção científica/terror), "
            "com licença PD/CC0/CC BY explícita nos metadados e arquivos MP4 diretos."
        ),
        "categorias_proprias": False,
    },
    "wikimedia": {
        "id": "wikimedia",
        "nome": "Wikimedia Commons",
        "fonte": "Wikimedia Commons",
        "url": "https://commons.wikimedia.org/",
        "arquivo": "Wikimedia-Commons-VOD.m3u",
        "arquivo_base": "Wikimedia-Commons",
        "idiomas": "Vários (inglês, espanhol, português e outros; inclui obras mudas)",
        "pais": "Internacional",
        "licenca": "Domínio público / CC0 / Creative Commons (CC BY, BY-SA, BY-ND)",
        "descricao": (
            "Filmes, curtas, animações clássicas e documentários livres do Wikimedia Commons "
            "(domínio público e Creative Commons), com URLs diretas e estáveis do acervo "
            "upload.wikimedia.org e diretiva de User-Agent."
        ),
        "categorias_proprias": False,
    },
    "nasa": {
        "id": "nasa",
        "nome": "NASA Image and Video Library",
        "fonte": "NASA",
        "url": "https://images.nasa.gov/",
        "arquivo": "NASA-VOD.m3u",
        "arquivo_base": "NASA",
        "idiomas": "Inglês",
        "pais": "US",
        "licenca": "Domínio público (NASA / governo dos EUA)",
        "descricao": (
            "Vídeos e documentários espaciais e científicos oficiais da NASA Image and Video "
            "Library, com arquivos MP4 diretos de images-assets.nasa.gov."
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

# Subcategorias de gênero (criadas dentro de Filmes e Séries).
GENEROS = [
    ("acao", "Ação"),
    ("aventura", "Aventura"),
    ("comedia", "Comédia"),
    ("drama", "Drama"),
    ("romance", "Romance"),
    ("suspense", "Suspense"),
    ("terror", "Terror"),
    ("ficcao-cientifica", "Ficção Científica"),
    ("fantasia", "Fantasia"),
    ("ficcao", "Ficção"),
    ("animacao", "Animação"),
    ("anime", "Anime"),
    ("crime", "Crime"),
    ("faroeste", "Faroeste"),
    ("guerra", "Guerra"),
    ("musical", "Musical"),
    ("infantil", "Infantil"),
    ("familia", "Família"),
    ("religioso", "Religioso"),
    ("esportes", "Esportes"),
    ("noticias", "Notícias"),
    ("jornalismo", "Jornalismo"),
    ("reality", "Reality"),
    ("variedades", "Variedades"),
    ("entretenimento", "Entretenimento"),
    ("talk-show", "Talk Show"),
    ("game-show", "Game Show"),
    ("culinaria", "Culinária"),
    ("educativo", "Educativo"),
    ("estilo-de-vida", "Estilo de Vida"),
    ("jovem-adulto", "Jovem Adulto"),
    ("experimental", "Experimental"),
]
GENERO_NOME = dict(GENEROS)
GENERO_ORDEM = {slug: i for i, (slug, _nome) in enumerate(GENEROS)}
CATEGORIAS_COM_SUBCATEGORIAS = ("filmes", "series")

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
# Gêneros (metadados das fontes -> subcategorias PT-BR)
# ---------------------------------------------------------------------------
GENERO_MAPA = {
    # Inglês (Pluto TV etc.)
    "action adventure": ["acao", "aventura"],
    "action": ["acao"],
    "adventure": ["aventura"],
    "comedy": ["comedia"],
    "drama": ["drama"],
    "romance": ["romance"],
    "thriller": ["suspense"],
    "mystery": ["suspense"],
    "horror": ["terror"],
    "sci fi fantasy": ["ficcao-cientifica", "fantasia"],
    "sci fi": ["ficcao-cientifica"],
    "science fiction": ["ficcao-cientifica"],
    "fantasy": ["fantasia"],
    "fiction": ["ficcao"],
    "animation": ["animacao"],
    "anime": ["anime", "animacao"],
    "crime": ["crime"],
    "western": ["faroeste"],
    "war": ["guerra"],
    "music": ["musical"],
    "musical": ["musical"],
    "children family": ["infantil", "familia"],
    "children": ["infantil"],
    "kids": ["infantil"],
    "family": ["familia"],
    "faith spirituality": ["religioso"],
    "faith": ["religioso"],
    "religion": ["religioso"],
    "sports": ["esportes"],
    "sport": ["esportes"],
    "news information": ["noticias"],
    "news": ["noticias"],
    "reality": ["reality"],
    "variety show": ["variedades"],
    "variety": ["variedades"],
    "entertainment": ["entretenimento"],
    "talk show": ["talk-show"],
    "game show": ["game-show"],
    "food cooking": ["culinaria"],
    "cooking": ["culinaria"],
    "instructional educational": ["educativo"],
    "educational": ["educativo"],
    "home lifestyle": ["estilo-de-vida"],
    "lifestyle": ["estilo-de-vida"],
    "young adult": ["jovem-adulto"],
    "experimental": ["experimental"],
    # Português
    "acao": ["acao"],
    "aventura": ["aventura"],
    "comedia": ["comedia"],
    "drama": ["drama"],
    "romance": ["romance"],
    "suspense": ["suspense"],
    "terror": ["terror"],
    "horror": ["terror"],
    "ficcao cientifica": ["ficcao-cientifica"],
    "ficcao": ["ficcao"],
    "fantasia": ["fantasia"],
    "animacao": ["animacao"],
    "anime": ["anime", "animacao"],
    "crime": ["crime"],
    "policial": ["crime"],
    "faroeste": ["faroeste"],
    "bang bang": ["faroeste"],
    "guerra": ["guerra"],
    "musical": ["musical"],
    "musica": ["musical"],
    "infantil": ["infantil"],
    "familia": ["familia"],
    "religioso": ["religioso"],
    "esportes": ["esportes"],
    "esporte": ["esportes"],
    "noticias": ["noticias"],
    "jornalismo": ["jornalismo"],
    "reality": ["reality"],
    "variedades": ["variedades"],
    "entretenimento": ["entretenimento"],
    "talk show": ["talk-show"],
    "game show": ["game-show"],
    "culinaria": ["culinaria"],
    "educativo": ["educativo"],
    "estilo de vida": ["estilo-de-vida"],
    "jovem adulto": ["jovem-adulto"],
    "experimental": ["experimental"],
    # Espanhol (Retina Latina e afins)
    "ficcion": ["ficcao"],
    "animacion": ["animacao"],
    "misterio": ["suspense"],
    "suspenso": ["suspense"],
    "ciencia ficcion": ["ficcao-cientifica"],
    "belico": ["guerra"],
    "policiaca": ["crime"],
    "policiaco": ["crime"],
    "deporte": ["esportes"],
    "deportes": ["esportes"],
    "noticiero": ["noticias"],
}

# Palavras-chave usadas apenas quando a fonte não traz gênero específico
# (ex.: EBC com nm_genero "Entretenimento" ou vazio).
GENERO_PALAVRAS = [
    ("ficcao-cientifica", re.compile(r"\b(ficcao cientifica|nave espacial|espacia[lr]|alienigena|rob[oô]|inteligencia artificial|futurista)\b")),
    ("terror", re.compile(r"\b(terror|horror|assombrad[oa]|zumbi|demonio|sobrenatural)\b")),
    ("suspense", re.compile(r"\b(suspense|misterio|investigac[aã]o|detetive|serial killer|sequestrad[oa]|assassino)\b")),
    ("romance", re.compile(r"\b(romance|romantico|apaixonad[oa]s?|se apaixona|historia de amor|casal)\b")),
    ("comedia", re.compile(r"\b(comedia|humor|engracad[oa]|divertid[oa]|situacao comica)\b")),
    ("acao", re.compile(r"\b(acao|policial|vinganca|assalto|sequestro|resgate|explosao|perseguic[aã]o|artes marciais|heroi|heroina|combate)\b")),
    ("faroeste", re.compile(r"\b(faroeste|velho oeste|cangaco|cangaceir[oa])\b")),
    ("guerra", re.compile(r"\b(guerra|batalha|soldado|militar|exercito|conflito armado)\b")),
    ("aventura", re.compile(r"\b(aventura|jornada|expedic[aã]o|explorac[aã]o|tesouro)\b")),
    ("musical", re.compile(r"\b(musical|show|concerto|orquestra|samba|bossa nova|rock|mpb|forro|sertanejo|festival de musica|bailar)\b")),
    ("esportes", re.compile(r"\b(futebol|esporte|esportiv[oa]|olimpiada|olimpic[oa]|campeonato|atletismo|boxe|surfe|skate)\b")),
    ("religioso", re.compile(r"\b(religios[oa]|espiritual|igreja|deus|fe|crista[oa]|evangelic[oa])\b")),
    ("educativo", re.compile(r"\b(educativ[oa]|documentario|aprendizagem|escola|professor|aula)\b")),
    ("familia", re.compile(r"\b(familia|infantil|criancas?|filhos?)\b")),
]


def _normalizar_chave_genero(texto) -> str:
    s = strip_accents(normalizar_espacos(texto)).lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def generos_de_texto(texto) -> list[str]:
    chave = _normalizar_chave_genero(texto)
    if not chave:
        return []
    if chave in GENERO_MAPA:
        return list(GENERO_MAPA[chave])
    saida: list[str] = []
    for termo, slugs in GENERO_MAPA.items():
        if len(termo) >= 4 and re.search(r"(?<![a-z0-9])" + re.escape(termo) + r"(?![a-z0-9])", chave):
            saida.extend(slugs)
    return sorted(set(saida), key=lambda g: GENERO_ORDEM.get(g, 999))


def normalizar_generos(valores) -> list[str]:
    saida: set[str] = set()
    for valor in valores or []:
        for slug in generos_de_texto(valor):
            if slug in GENERO_ORDEM:
                saida.add(slug)
    return sorted(saida, key=lambda g: GENERO_ORDEM[g])


def generos_por_palavras(texto) -> list[str]:
    base = strip_accents(normalizar_espacos(texto)).lower()
    if not base:
        return []
    saida: list[str] = []
    for slug, rx in GENERO_PALAVRAS:
        if rx.search(base):
            saida.append(slug)
    return sorted(set(saida), key=lambda g: GENERO_ORDEM[g])


def ebc_generos(conteudo: dict) -> list[str]:
    genero = _normalizar_chave_genero(conteudo.get("nm_genero"))
    diretos = {
        "acao": ["acao"],
        "animacao": ["animacao"],
        "infantil": ["infantil"],
        "musical": ["musical"],
        "esportes": ["esportes"],
        "jornalismo": ["jornalismo"],
        "entretenimento": ["entretenimento"],
    }.get(genero, [])
    if diretos and diretos != ["entretenimento"]:
        return normalizar_generos(diretos)
    texto = " ".join(
        str(x or "")
        for x in (
            conteudo.get("nm_conteudo"),
            conteudo.get("ds_sinopse"),
            conteudo.get("ds_sinopse_reduzida"),
            conteudo.get("descritores"),
        )
    )
    inferidos = generos_por_palavras(texto)
    if inferidos:
        return normalizar_generos(inferidos)
    return normalizar_generos(diretos)


def pluto_generos(item: dict, categorias: set[str]) -> list[str]:
    valores: list[str] = []
    if item.get("genre"):
        valores.append(str(item["genre"]))
    mapa_cats = {
        "cine suspense": ["suspense"],
        "cine romance": ["romance"],
        "cine comedia": ["comedia"],
        "cine acao": ["acao"],
        "cine drama": ["drama"],
        "cine familia": ["familia"],
        "cine crime": ["crime"],
        "cine terror": ["terror"],
        "cine terror trash": ["terror"],
        "classicos do terror": ["terror"],
        "cine bang bang": ["faroeste"],
        "ficcao cientifica": ["ficcao-cientifica"],
        "cine comedia romantica": ["comedia", "romance"],
        "dramas de guerra": ["drama", "guerra"],
        "anime": ["anime", "animacao"],
        "cine anime": ["anime", "animacao"],
        "saga naruto shippuden": ["anime", "animacao"],
        "saga boruto naruto next generations": ["anime", "animacao"],
        "desenhos": ["animacao", "infantil"],
        "cineminha": ["infantil", "animacao"],
        "turma da monica": ["infantil", "animacao"],
        "nick jr club": ["infantil", "animacao"],
        "junior": ["infantil"],
        "infantil": ["infantil"],
        "esportes": ["esportes"],
        "musica sertaneja": ["musical"],
        "investigacao": ["crime", "suspense"],
        "serial killers": ["crime", "suspense"],
        "vida real": ["reality"],
        "adrenalina pura tv": ["acao"],
        "estrelas de acao": ["acao"],
        "filmes aventura": ["aventura"],
    }
    for cat in categorias:
        chave = _normalizar_chave_genero(cat)
        slugs = mapa_cats.get(chave)
        if slugs:
            valores.extend(slugs)
    return normalizar_generos(valores)


def retina_generos(info: dict) -> list[str]:
    return normalizar_generos(info.get("generos") or [])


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
        generos = ebc_generos(conteudo)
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
                "generos": list(generos),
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
                    duracao: int, ep_titulo: str = "", generos: list[str] | None = None) -> dict:
        grupo = GRUPOS.get((slug, media), GRUPOS[(("filmes" if media == "movie" else "series"), media)])
        return {
            "source_id": "pluto",
            "content_id": str(item.get("_id") or ""),
            "content_key": RE_SUFIXO_EP.sub("", tvg_id),
            "id_episodio": 0,
            "slug": slug,
            "media": media,
            "group": grupo,
            "generos": list(generos or []),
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
        generos = pluto_generos(item, cats)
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
                generos=generos,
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
                    logo=ep_logo, duracao=duracao, ep_titulo=ep_titulo, generos=generos,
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
    eh_mp4 = (
        source_id in ("retina", "ia", "wikimedia", "nasa")
        or ".mp4" in url.lower()
        or ".webm" in url.lower()
        or ".ogv" in url.lower()
    )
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


def verificar_lote_amostra(entradas: list[dict], source_id: str, workers: int,
                         max_testes: int = 60, timeout: int = 12) -> tuple[dict[str, str], dict]:
    """Verifica uma amostra determinística de URLs (limita o tempo em catálogos grandes)."""
    urls = sorted({e["url"] for e in entradas})
    if not urls:
        return {}, {"urls_unicas": 0, "urls_testadas": 0}
    if len(urls) > max_testes:
        passo = len(urls) / max_testes
        testar = sorted({urls[min(len(urls) - 1, int(i * passo))] for i in range(max_testes)})
    else:
        testar = urls
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, min(workers, 32))) as ex:
        resultados = list(ex.map(
            lambda u: verificar_url_generico(u, source_id, timeout=timeout), testar
        ))
    status_url = {u: st for u, (st, _code) in zip(testar, resultados)}
    contagem = Counter(status_url.values())
    mortos = contagem.get("dead", 0)
    if len(testar) >= 5 and mortos / len(testar) > 0.25:
        print(
            f"AVISO {source_id}: {mortos}/{len(testar)} URLs testadas retornaram 404/410; "
            "mantendo todas as entradas.",
            file=sys.stderr,
        )
        status_url = {u: "unknown" for u in urls}
        contagem = Counter(status_url.values())
    resumo = {
        "urls_unicas": len(urls),
        "urls_testadas": len(testar),
        "urls_ok": contagem.get("ok", 0),
        "urls_indisponiveis_404": contagem.get("dead", 0),
        "urls_sem_resposta_ou_geo": contagem.get("unknown", 0),
        "amostra_limitada": len(testar) < len(urls),
    }
    return status_url, resumo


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
                  "generos": [], "pais": "", "socket_br": False, "disponibilidade": "", "imagem": ""}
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
    generos_brutos: list[str] = []
    m_gen = re.search(r'"genre"\s*:\s*\[([^\]]*)\]', html or "")
    if m_gen:
        for bruto in re.findall(r'"([^"]+)"', m_gen.group(1)):
            valor = normalizar_espacos(html_lib.unescape(bruto))
            if valor:
                generos_brutos.append(valor)
    for t in tokens:
        chave = _normalizar_chave_genero(t)
        if chave in GENERO_MAPA or re.fullmatch(r"Documental", t, re.I):
            generos_brutos.append(t)
    info["generos"] = list(dict.fromkeys(generos_brutos))
    info["documental"] = (
        any(re.fullmatch(r"Documental", t, re.I) for t in tokens)
        or any(re.fullmatch(r"Documental", g, re.I) for g in info["generos"])
        or "Documental" in (m_gen.group(1) if m_gen else "")
    )
    info["animacao"] = (
        any(re.fullmatch(r"Animaci[oó]n", t, re.I) for t in tokens)
        or any(re.fullmatch(r"Animaci[oó]n", g, re.I) for g in info["generos"])
        or ("Animación" in (m_gen.group(1) if m_gen else "") or "Animacion" in (m_gen.group(1) if m_gen else ""))
    )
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
    # Caches antigos não tinham 'generos'; rebaixa uma vez para preencher os gêneros.
    faltando = [
        u for u in urls
        if u not in atual or not isinstance(atual.get(u), dict) or "generos" not in atual[u]
    ]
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
            "generos": retina_generos(info),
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
# Internet Archive: curadoria Blender + acervos públicos/CC
# ---------------------------------------------------------------------------
IA_METADATA_BASE = "https://archive.org/metadata/"
IA_DOWNLOAD_BASE = "https://archive.org/download/"
IA_THUMB_BASE = "https://archive.org/services/img/"
IA_SEARCH_BASE = "https://archive.org/advancedsearch.php"
IA_CURADORIA = [
    {
        "id": "BigBuckBunnyFULLHD60FPS",
        "titulo": "Big Buck Bunny",
        "ano": 2008,
        "arquivo": "Big Buck Bunny - FULL HD 60FPS.mp4",
        "generos": ["animacao", "comedia", "infantil"],
    },
    {
        "id": "Sintel",
        "titulo": "Sintel",
        "ano": 2010,
        "arquivo": "sintel-2048-stereo.mp4",
        "generos": ["animacao", "fantasia", "aventura"],
    },
    {
        "id": "ElephantsDream_628",
        "titulo": "Elephants Dream",
        "ano": 2006,
        "arquivo": "ElephantsDream_720p_DivXPlus_512kb.mp4",
        "generos": ["animacao", "ficcao-cientifica"],
    },
    {
        "id": "CosmosLaundromatFirstCycle",
        "titulo": "Cosmos Laundromat: First Cycle",
        "ano": 2015,
        "arquivo": "Cosmos Laundromat - First Cycle (1080p).mp4",
        "generos": ["animacao", "drama", "ficcao"],
    },
    {
        "id": "Glass_201703",
        "titulo": "Glass",
        "ano": 2015,
        "arquivo": "Glass.mp4",
        "generos": ["animacao", "drama"],
    },
    {
        "id": "CaminandesLlamigos",
        "titulo": "Caminandes 3: Llamigos",
        "ano": 2016,
        "arquivo": "Caminandes_ Llamigos-1080p.mp4",
        "generos": ["animacao", "comedia", "infantil"],
    },
    {
        "id": "agent327operationbarbershop",
        "titulo": "Agent 327: Operation Barbershop",
        "ano": 2017,
        "arquivo": "agent327-1080.mp4",
        "generos": ["animacao", "acao", "comedia"],
    },
    {
        "id": "hero_20260106",
        "titulo": "Hero",
        "ano": 2018,
        "arquivo": "hero.mp4",
        "generos": ["animacao", "acao"],
    },
    {
        "id": "springopenmovie",
        "titulo": "Spring",
        "ano": 2019,
        "arquivo": "springopenmovie.mp4",
        "generos": ["animacao", "fantasia"],
    },
    {
        "id": "sprite-fright",
        "titulo": "Sprite Fright",
        "ano": 2021,
        "arquivo": "Sprite Fright - Open Movie by Blender Studio-804p.mp4",
        "generos": ["animacao", "terror", "comedia"],
    },
    {
        "id": "wing_it",
        "titulo": "Wing It!",
        "ano": 2023,
        "arquivo": "wing_it.mp4",
        "generos": ["animacao", "infantil", "aventura"],
    },
    {
        "id": "Tears-of-Steel",
        "titulo": "Tears of Steel",
        "ano": 2012,
        "arquivo": "tears_of_steel_1080p.mp4",
        "generos": ["ficcao-cientifica", "acao"],
    },
    {
        "id": "charge_202601",
        "titulo": "Charge",
        "ano": 2022,
        "arquivo": "Charge.mp4",
        "generos": ["animacao", "ficcao-cientifica", "acao"],
    },
    {
        "id": "coffee-run",
        "titulo": "Coffee Run",
        "ano": 2020,
        "arquivo": "Coffee Run.mp4",
        "generos": ["animacao", "comedia"],
    },
]

# Grupos de acervos do Internet Archive. Só entram itens com licença aberta
# (domínio público, CC0 ou CC BY/BY-SA/BY-ND; NC é sempre rejeitada).
IA_GRUPOS = [
    {
        "chave": "prelinger",
        "consulta": "collection:prelinger AND mediatype:movies AND licenseurl:*creativecommons*",
        "limite": 110,
        "ordenar": "downloads desc",
        "categoria": "documentarios",
        "generos_base": ["educativo"],
    },
    {
        "chave": "feature_films",
        "consulta": "collection:feature_films AND mediatype:movies AND licenseurl:*creativecommons*",
        "limite": 150,
        "ordenar": "downloads desc",
    },
    {
        "chave": "silent_films",
        "consulta": "collection:silent_films AND mediatype:movies AND licenseurl:*creativecommons*",
        "limite": 55,
        "ordenar": "downloads desc",
    },
    {
        "chave": "scifi_horror",
        "consulta": "collection:(SciFi_Horror OR film_scifi) AND mediatype:movies AND licenseurl:*creativecommons*",
        "limite": 80,
        "ordenar": "downloads desc",
    },
    {
        "chave": "cartoons",
        "consulta": "collection:(classic_cartoons OR animationandcartoons OR more_animation) AND mediatype:movies AND licenseurl:*creativecommons*",
        "limite": 70,
        "ordenar": "downloads desc",
        "generos_base": ["animacao", "infantil", "comedia"],
    },
    {
        "chave": "usgovfilms",
        "consulta": "collection:usgovfilms AND mediatype:movies",
        "limite": 70,
        "ordenar": "downloads desc",
        "categoria": "documentarios",
        "generos_base": ["educativo"],
        "licenca_padrao": ("Domínio público (EUA)", ""),
    },
    {
        "chave": "classic_tv",
        "consulta": "collection:classic_tv AND mediatype:movies AND licenseurl:*creativecommons*",
        "limite": 60,
        "linhas": 300,
        "ordenar": "downloads desc",
        "episodios": True,
    },
    {
        "chave": "portugues",
        "consulta": (
            'language:(por OR Portuguese OR "Português") AND mediatype:movies '
            "AND licenseurl:*creativecommons* AND collection:(feature_films OR silent_films "
            "OR prelinger OR classic_cartoons OR animationandcartoons OR classic_tv OR usgovfilms)"
        ),
        "limite": 30,
        "ordenar": "downloads desc",
    },
]

IA_IDIOMAS = {
    "eng": "English", "english": "English", "en": "English",
    "por": "Portuguese", "portuguese": "Portuguese", "português": "Portuguese",
    "portugues": "Portuguese", "pt": "Portuguese",
    "spa": "Spanish", "spanish": "Spanish", "español": "Spanish", "espanol": "Spanish", "es": "Spanish",
    "fre": "French", "fra": "French", "french": "French", "français": "French", "fr": "French",
    "deu": "German", "ger": "German", "german": "German", "deutsch": "German", "de": "German",
    "ita": "Italian", "italian": "Italian", "it": "Italian",
    "rus": "Russian", "russian": "Russian", "ru": "Russian",
    "jpn": "Japanese", "japanese": "Japanese", "ja": "Japanese",
    "silent": "English",
}
IA_PAIS_IDIOMA = {
    "English": "US",
    "Portuguese": "BR",
    "Spanish": "ES",
    "French": "FR",
    "German": "DE",
    "Italian": "IT",
    "Russian": "RU",
    "Japanese": "JP",
}
IA_GENERO_COLECOES = (
    ("comedy", ["comedia"]),
    ("scifi", ["ficcao-cientifica"]),
    ("sci fi", ["ficcao-cientifica"]),
    ("sci_fi", ["ficcao-cientifica"]),
    ("horror", ["terror"]),
    ("western", ["faroeste"]),
    ("romance", ["romance"]),
    ("drama", ["drama"]),
    ("action", ["acao"]),
    ("war", ["guerra"]),
    ("animation", ["animacao"]),
    ("cartoon", ["animacao"]),
)


def licenca_aberta(raw_url: str) -> tuple[str, str] | None:
    """Classifica licenseurl em rótulo padronizado ou None (rejeita NC/desconhecida)."""
    url = str(raw_url or "").strip()
    if not url:
        return None
    partes = urlsplit(url)
    host = (partes.hostname or "").lower()
    if host not in ("creativecommons.org", "www.creativecommons.org"):
        return None
    segs = [s for s in partes.path.split("/") if s]
    if not segs:
        return None
    low = [s.lower() for s in segs]
    if low[0] == "publicdomain":
        if len(low) >= 2 and low[1] == "zero":
            return "CC0 1.0", url
        return "Domínio público", url
    if low[0] == "licenses":
        if len(low) >= 2 and low[1] == "publicdomain":
            return "Domínio público", url
        if len(low) < 3:
            return None
        codigo = low[1].upper()
        if codigo not in ("BY", "BY-ND", "BY-SA"):
            return None
        versao = low[2]
        if not re.fullmatch(r"\d\.\d", versao):
            return None
        juris = ""
        if len(low) >= 4 and not low[3].startswith("deed"):
            seg = low[3]
            if seg == "igo":
                juris = " IGO"
            elif re.fullmatch(r"[a-z]{2}", seg):
                juris = " " + seg.upper()
            else:
                return None
        return f"CC {codigo} {versao}{juris}", url
    return None


def ia_licenca(raw_url: str) -> tuple[str, str] | None:
    """Compatibilidade: valida licença aberta (PD/CC0/CC BY/BY-SA/BY-ND, sem NC)."""
    return licenca_aberta(raw_url)


def ia_titulo(valor) -> str:
    if isinstance(valor, list):
        valor = valor[0] if valor else ""
    return normalizar_espacos(valor)


def ia_ano(valor) -> int | None:
    m = re.search(r"(?:^|\D)((?:18|19|20)\d{2})(?:\D|$)", str(valor or ""))
    if not m:
        return None
    ano = int(m.group(1))
    return ano if 1880 <= ano <= 2030 else None


def ia_normalizar_idioma(valor) -> tuple[str, str]:
    if isinstance(valor, list):
        texto = " ".join(str(v) for v in valor)
    else:
        texto = str(valor or "")
    chave = strip_accents(texto).lower().strip()
    if chave in IA_IDIOMAS:
        idioma = IA_IDIOMAS[chave]
    else:
        idioma = "English"
        for termo, nome in (
            ("portug", "Portuguese"), ("spanish", "Spanish"), ("espanol", "Spanish"),
            ("french", "French"), ("francais", "French"), ("german", "German"),
            ("italian", "Italian"), ("russian", "Russian"), ("japanese", "Japanese"),
            ("english", "English"),
        ):
            if termo in chave:
                idioma = nome
                break
    return idioma, IA_PAIS_IDIOMA.get(idioma, "US")


def ia_parse_episodio(titulo: str) -> tuple[str, int, int, str] | None:
    """Extrai (série, temporada, episódio, título do episódio) de títulos de TV clássica."""
    t = normalizar_espacos(titulo)
    if not t:
        return None
    baixo = strip_accents(t).lower()
    if re.search(r"\b(complete series|complete collection|all episodes|todos os episodios|colecao completa)\b", baixo):
        return None
    show = ep_titulo = ""
    season = episode = 0
    m = re.search(r"(?<![0-9A-Za-z])S\s*(\d{1,2})\s*[Ee]\s*(\d{1,3})(?![0-9A-Za-z])", t)
    if m:
        season, episode = int(m.group(1)), int(m.group(2))
        show = t[:m.start()]
        ep_titulo = t[m.end():]
    else:
        m = re.search(
            r"(?<![0-9A-Za-z])(?:temporada|season)\s*(\d{1,2})\s*(?:episodio|episode|ep\.?)\s*(\d{1,3})(?![0-9A-Za-z])",
            t, re.I,
        )
        if m:
            season, episode = int(m.group(1)), int(m.group(2))
            show = t[:m.start()]
            ep_titulo = t[m.end():]
        else:
            m = re.search(r"(?<![0-9A-Za-z])Ep(?:isode)?\.?\s*(\d{1,3})(?![0-9A-Za-z])", t, re.I)
            if m:
                season, episode = 1, int(m.group(1))
                show = t[:m.start()]
                ep_titulo = t[m.end():]
    if not episode:
        return None
    show = re.sub(r"^\s*(?:\d{2,4}[ .-]\d{1,2}[ .-]\d{1,2}\s+|\d{2,4}\s+)", "", show)
    show = re.sub(r"[\s\-–—:|,;]+$", "", normalizar_espacos(show)).strip(" \"'()[]")
    show = re.sub(r"^(?:the\s+)?(?=\w)", lambda mm: mm.group(0), show)
    if len(show) < 2 or len(show) > 90:
        return None
    if re.fullmatch(r"[\d .-]+", show):
        return None
    ep_titulo = re.sub(r"^[\s\-–—:,;|]+", "", normalizar_espacos(ep_titulo)).strip(" \"'()[]")
    if episode > 999 or season > 99:
        return None
    return show, season, episode, ep_titulo


def ia_escolher_arquivo(arquivos) -> tuple[dict | None, int]:
    candidatos: list[tuple[int, int, str, dict]] = []
    for f in arquivos or []:
        if not isinstance(f, dict):
            continue
        if f.get("private"):
            continue
        nome = str(f.get("name") or "")
        baixo = nome.lower()
        if not baixo.endswith(".mp4"):
            continue
        if any(x in baixo for x in ("_64kb.mp4", "_256kb.mp4", "thumb", "sample")):
            continue
        if baixo.endswith("_512kb.mp4"):
            rank = 0
        elif baixo.endswith(".ia.mp4"):
            rank = 1
        elif baixo.endswith("_edit.mp4"):
            rank = 4
        else:
            rank = 2
        try:
            tamanho = int(float(f.get("size") or 0))
        except (TypeError, ValueError):
            tamanho = 0
        candidatos.append((rank, tamanho, nome, f))
    if not candidatos:
        return None, 0
    candidatos.sort(key=lambda x: (x[0], x[1], x[2]))
    _rank, _tam, _nome, melhor = candidatos[0]
    try:
        duracao = int(float(melhor.get("length") or 0))
    except (TypeError, ValueError):
        duracao = 0
    return melhor, duracao


def ia_buscar_grupo(consulta: str, linhas: int, ordenar: str) -> list[dict]:
    pares = [
        ("q", consulta),
        ("rows", str(max(1, linhas))),
        ("page", "1"),
        ("output", "json"),
        ("sort[]", ordenar),
    ]
    for campo in ("identifier", "title", "year", "licenseurl", "collection", "language", "subject", "downloads"):
        pares.append(("fl[]", campo))
    url = IA_SEARCH_BASE + "?" + urlencode(pares)
    bruto = http_get(url, timeout=45, tries=3, headers=HTML_HEADERS)
    dados = json.loads(bruto.decode("utf-8", "replace"))
    resp = dados.get("response") if isinstance(dados, dict) else None
    docs = resp.get("docs") if isinstance(resp, dict) else None
    return [d for d in (docs or []) if isinstance(d, dict) and d.get("identifier")]


def ia_coletar_catalogo(usar_cache: bool, workers: int) -> list[dict]:
    cache_nome = "ia_catalogo.json"
    em_cache = ler_cache(cache_nome)
    if usar_cache and isinstance(em_cache, dict) and isinstance(em_cache.get("itens"), list):
        itens_cache = [x for x in em_cache["itens"] if isinstance(x, dict) and x.get("id")]
        if itens_cache:
            return itens_cache
    fixos = {r["id"] for r in IA_CURADORIA}
    vistos = set(fixos)
    itens: list[dict] = []
    for grupo in IA_GRUPOS:
        chave = grupo["chave"]
        linhas = int(grupo.get("linhas") or grupo["limite"])
        try:
            docs = ia_buscar_grupo(grupo["consulta"], linhas, grupo.get("ordenar") or "downloads desc")
        except Exception as exc:  # noqa: BLE001
            print(f"AVISO Internet Archive: busca do grupo {chave} falhou: {exc}", file=sys.stderr)
            continue
        aceitos = 0
        for doc in docs:
            if aceitos >= int(grupo["limite"]):
                break
            iid = str(doc.get("identifier") or "").strip()
            if not iid or iid in vistos:
                continue
            titulo = ia_titulo(doc.get("title"))
            if not titulo:
                continue
            if grupo.get("episodios"):
                ep = ia_parse_episodio(titulo)
                if ep is None:
                    continue
                item = {
                    "id": iid, "titulo": titulo, "ano": ia_ano(doc.get("year")),
                    "grupo": chave, "ep_show": ep[0], "ep_season": ep[1],
                    "ep_episode": ep[2], "ep_titulo": ep[3],
                }
            else:
                item = {
                    "id": iid, "titulo": titulo, "ano": ia_ano(doc.get("year")),
                    "grupo": chave,
                }
            vistos.add(iid)
            itens.append(item)
            aceitos += 1
        print(f"Internet Archive catálogo [{chave}]: {aceitos} itens selecionados")
    gravar_cache(cache_nome, {"itens": itens})
    return itens


def ia_coletar_metadata(usar_cache: bool, workers: int, ids: list[str] | None = None) -> dict[str, dict]:
    cache_nome = "ia_metadata.json"
    em_cache = ler_cache(cache_nome)
    resultado: dict[str, dict] = dict(em_cache) if isinstance(em_cache, dict) else {}
    if ids is None:
        ids = [r["id"] for r in IA_CURADORIA]
    ids = list(dict.fromkeys(str(i) for i in ids if i))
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
        print(f"Internet Archive: baixando metadados de {len(faltando)} itens...")
        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, min(workers, 16))) as ex:
            for iid, dados, erro in ex.map(baixar, faltando):
                if erro is not None:
                    print(f"AVISO Internet Archive: falha em {iid}: {erro}", file=sys.stderr)
                    continue
                resultado[iid] = dados
    gravar_cache(cache_nome, resultado)
    return resultado


def ia_colecoes(campos: dict) -> list[str]:
    valor = campos.get("collection")
    if isinstance(valor, list):
        vals = [str(v) for v in valor]
    else:
        vals = [str(valor or "")]
    return [strip_accents(v).lower() for v in vals if v]


def ia_generos(campos: dict, titulo: str, grupo: dict, colecoes: list[str]) -> list[str]:
    valores: list[str] = []
    subject = campos.get("subject")
    if isinstance(subject, list):
        valores.extend(str(s) for s in subject)
    elif subject:
        valores.append(str(subject))
    descricao = ia_titulo(campos.get("description"))[:400]
    texto = " ".join([titulo, descricao])
    valores.extend(normalizar_generos(valores))
    valores.extend(normalizar_generos([texto]))
    for termo, slugs in IA_GENERO_COLECOES:
        if any(termo in c for c in colecoes):
            valores.extend(slugs)
    if any("scifi" in c or "sci-fi" in c or "sci_fi" in c for c in colecoes):
        valores.append("ficcao-cientifica")
    if any("horror" in c for c in colecoes):
        if re.search(r"\b(horror|terror|vampire|zombie|ghost|haunted|monster|vampiro|assombrad)\b", strip_accents(texto).lower()):
            valores.append("terror")
    base = grupo.get("generos_base") or []
    if base:
        valores.extend(base)
    return normalizar_generos(valores)


def ia_montar_entradas(metadata: dict[str, dict], catalogo: list[dict] | None = None) -> list[dict]:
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
            print(f"AVISO Internet Archive: {iid} sem licença aberta explícita; ignorado.", file=sys.stderr)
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
        url = f"{IA_DOWNLOAD_BASE}{quote(iid, safe='')}/{quote(reg['arquivo'], safe='/')}"
        entradas.append({
            "source_id": "ia",
            "content_id": iid,
            "content_key": f"ia-vod-{iid}",
            "id_episodio": 0,
            "slug": "filmes",
            "media": "movie",
            "group": GRUPOS[("filmes", "movie")],
            "generos": normalizar_generos(reg.get("generos") or []),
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

    grupos_por_chave = {g["chave"]: g for g in IA_GRUPOS}
    fixos = {r["id"] for r in IA_CURADORIA}
    for cand in catalogo or []:
        iid = str(cand.get("id") or "").strip()
        if not iid or iid in fixos:
            continue
        dados = metadata.get(iid)
        if not isinstance(dados, dict):
            continue
        campos = dados.get("metadata") or {}
        grupo = grupos_por_chave.get(str(cand.get("grupo") or ""), {})
        colecoes = ia_colecoes(campos)
        lic_raw = campos.get("licenseurl")
        licenca = licenca_aberta(lic_raw) if lic_raw else None
        if licenca is None and not lic_raw and grupo.get("licenca_padrao"):
            lp = grupo["licenca_padrao"]
            if any(("usgovfilms" in c or "fedflix" in c) for c in colecoes):
                licenca = (lp[0], lp[1])
        if licenca is None:
            continue
        rotulo_lic, url_lic = licenca
        alvo, duracao = ia_escolher_arquivo(dados.get("files") or [])
        if alvo is None:
            continue
        nome_arq = str(alvo.get("name") or "")
        url = f"{IA_DOWNLOAD_BASE}{quote(iid, safe='')}/{quote(nome_arq, safe='/')}"
        titulo_base = ia_titulo(campos.get("title")) or str(cand.get("titulo") or "").strip()
        if not titulo_base:
            continue
        ano = ia_ano(campos.get("year")) or ia_ano(campos.get("date")) or cand.get("ano")
        idioma, pais = ia_normalizar_idioma(campos.get("language"))
        generos = ia_generos(campos, titulo_base, grupo, colecoes)
        ep = ia_parse_episodio(titulo_base) if grupo.get("episodios") else None
        if grupo.get("episodios") and ep is None:
            continue
        if ep is not None:
            show, season, episode, ep_titulo = ep
            if season <= 0:
                season = 1
            if episode <= 0:
                continue
            show_hash = hashlib.sha1(norm_sort(show).encode("utf-8")).hexdigest()[:10]
            base_key = f"ia-vod-serie-{show_hash}"
            tvg_id = f"{base_key}-s{season:02d}e{episode:02d}"
            display = f"{show} - S{season:02d}E{episode:02d}"
            if ep_titulo:
                display += f" - {ep_titulo}"
            entradas.append({
                "source_id": "ia",
                "content_id": iid,
                "content_key": base_key,
                "id_episodio": 0,
                "slug": "series",
                "media": "series",
                "group": GRUPOS[("series", "series")],
                "generos": generos,
                "season": season,
                "episode": episode,
                "display": sanitize_name(display)[:300].strip(),
                "tvg_id": tvg_id,
                "logo": f"{IA_THUMB_BASE}{quote(iid, safe='')}",
                "url": url,
                "duracao": duracao,
                "titulo": show,
                "ep_titulo": ep_titulo,
                "fonte": meta["fonte"],
                "language": idioma,
                "country": pais,
                "licenca": rotulo_lic,
                "licenca_url": url_lic,
                "directives": [],
            })
            continue
        slug = grupo.get("categoria") or "filmes"
        texto_cat = strip_accents(" ".join([titulo_base, ia_titulo(campos.get("description"))[:200]])).lower()
        if slug == "filmes" and re.search(r"\b(documentary|documentario|documentário)\b", texto_cat):
            slug = "documentarios"
        if slug == "filmes" and (generos and "animacao" in generos) and any(
            x in " ".join(colecoes) for x in ("cartoon", "animation")
        ):
            # Curtas de animação clássicos ficam em Filmes com subcategorias de gênero.
            pass
        display = titulo_base
        if ano and not RE_ANO_FINAL.search(display):
            display = f"{titulo_base} ({int(ano)})"
        id_limpo = re.sub(r"[^A-Za-z0-9_.-]+", "-", iid).strip("-")
        if not id_limpo or len(id_limpo) > 80:
            id_limpo = "ia-" + hashlib.sha1(iid.encode("utf-8")).hexdigest()[:12]
        tvg_id = f"ia-vod-{id_limpo}"
        entradas.append({
            "source_id": "ia",
            "content_id": iid,
            "content_key": tvg_id,
            "id_episodio": 0,
            "slug": slug,
            "media": "movie",
            "group": GRUPOS[(slug, "movie")],
            "generos": generos,
            "season": 0,
            "episode": 0,
            "display": sanitize_name(display)[:300].strip(),
            "tvg_id": tvg_id,
            "logo": f"{IA_THUMB_BASE}{quote(iid, safe='')}",
            "url": url,
            "duracao": duracao,
            "titulo": titulo_base,
            "ep_titulo": "",
            "fonte": meta["fonte"],
            "language": idioma,
            "country": pais,
            "licenca": rotulo_lic,
            "licenca_url": url_lic,
            "directives": [],
        })
    return entradas


def coletar_fonte_ia(args, pais_global: str) -> tuple[list[dict], dict]:
    t0 = time.time()
    catalogo = ia_coletar_catalogo(args.usar_cache, workers=args.workers)
    ids = [r["id"] for r in IA_CURADORIA] + [str(c["id"]) for c in catalogo if c.get("id")]
    metadata = ia_coletar_metadata(args.usar_cache, workers=args.workers, ids=ids)
    entradas = ia_montar_entradas(metadata, catalogo)
    if not entradas:
        raise RuntimeError("nenhuma entrada do Internet Archive passou na curadoria")
    por_grupo = Counter()
    grupos_por_id = {c["id"]: c.get("grupo") for c in catalogo if isinstance(c, dict)}
    curados = {r["id"] for r in IA_CURADORIA}
    for e in entradas:
        por_grupo[grupos_por_id.get(e.get("content_id")) or ("blender" if e.get("content_id") in curados else "outros")] += 1
    detalhe = ", ".join(f"{k}={v}" for k, v in sorted(por_grupo.items()))
    print(f"Internet Archive: {len(entradas)} entradas ({detalhe})")

    resumo: dict = {"verificacao_habilitada": not args.sem_verificar_streams}
    urls = sorted({e["url"] for e in entradas})
    if not args.sem_verificar_streams:
        status_url, resumo_v = verificar_lote_amostra(
            entradas, "ia", max(16, args.workers), max_testes=80, timeout=12
        )
        resumo.update(resumo_v)
        print(
            f"Internet Archive: MP4 {resumo_v.get('urls_ok', 0)} ok, "
            f"{resumo_v.get('urls_indisponiveis_404', 0)} 404/410, "
            f"{resumo_v.get('urls_sem_resposta_ou_geo', 0)} sem resposta "
            f"(amostra de {resumo_v.get('urls_testadas', 0)}/{len(urls)})"
        )
    else:
        status_url = {}
        resumo["urls_unicas"] = len(urls)

    finais, removidos = resolver_generico(entradas, status_url)
    resumo.update(removidos)
    resumo["tempo_segundos"] = round(time.time() - t0, 1)
    return finais, resumo


# ---------------------------------------------------------------------------
# Wikimedia Commons: filmes, animações e documentários livres
# ---------------------------------------------------------------------------
WIKIMEDIA_API = "https://commons.wikimedia.org/w/api.php"
WIKIMEDIA_HEADERS = {
    "User-Agent": (
        "Listas-IPTV-Brasil/1.0 (https://github.com/Tenentedoexercitodeproproplayersemjogos/"
        "Listas-IPTV-Brasil)"
    ),
    "Accept": "application/json",
}
WIKIMEDIA_GRUPOS = [
    {
        "chave": "pd_films",
        "consulta": 'filetype:video incategory:"Films in the public domain"',
        "limite": 30,
        "categoria": "filmes",
    },
    {
        "chave": "pd_us",
        "consulta": 'filetype:video hastemplate:"PD-US"',
        "limite": 80,
        "categoria": "filmes",
    },
    {
        "chave": "pd_old",
        "consulta": 'filetype:video hastemplate:"PD-old"',
        "limite": 50,
        "categoria": "filmes",
    },
    {
        "chave": "silent",
        "consulta": 'filetype:video incategory:"Silent films"',
        "limite": 20,
        "categoria": "filmes",
    },
    {
        "chave": "cartoons",
        "consulta": 'filetype:video incategory:"PD cartoons"',
        "limite": 20,
        "categoria": "filmes",
        "generos_base": ["animacao", "infantil", "comedia"],
    },
    {
        "chave": "mickey",
        "consulta": 'filetype:video incategory:"Mickey Mouse Public Domain"',
        "limite": 20,
        "categoria": "filmes",
        "generos_base": ["animacao", "infantil", "comedia"],
    },
    {
        "chave": "doc",
        "consulta": 'filetype:video incategory:"Documentary films"',
        "limite": 15,
        "categoria": "documentarios",
        "generos_base": ["educativo"],
    },
    {
        "chave": "gov",
        "consulta": 'filetype:video hastemplate:"PD-USGov"',
        "limite": 50,
        "categoria": "documentarios",
        "generos_base": ["educativo"],
    },
]
WIKIMEDIA_IDIOMAS = (
    ("portuguese-language", "Portuguese", "BR"),
    ("spanish-language", "Spanish", "ES"),
    ("french-language", "French", "FR"),
    ("german-language", "German", "DE"),
    ("italian-language", "Italian", "IT"),
    ("english-language", "English", "US"),
)


def wikimedia_limpo(valor) -> str:
    texto = html_lib.unescape(str(valor or ""))
    texto = re.sub(r"<[^>]+>", " ", texto)
    return normalizar_espacos(texto)


def wikimedia_licenca(extmeta: dict) -> tuple[str, str] | None:
    extmeta = extmeta or {}

    def campo(nome: str) -> str:
        item = extmeta.get(nome)
        if isinstance(item, dict):
            return wikimedia_limpo(item.get("value"))
        return wikimedia_limpo(item)

    curto = campo("LicenseShortName")
    termos = campo("UsageTerms")
    bruto = " ".join(x for x in (curto, termos) if x)
    low = bruto.lower()
    if not low:
        return None
    if re.search(r"\b(?:by[- ]nc|nc[- ]by|noncommercial|non-commercial|non-free|fair use)\b", low):
        return None
    url_lic = campo("LicenseUrl")
    if "public domain" in low or re.match(r"^pd(?:[- ]|$)", curto.lower()):
        return "Domínio público", url_lic
    if re.search(r"\bcc0\b|cc[- ]zero", low):
        return "CC0 1.0", url_lic
    base = curto or termos
    m = re.search(r"CC[ -]BY(?:[ -](SA|ND))?[ -](\d\.\d)", base, re.I)
    if not m:
        m = re.search(r"Creative Commons Attribution(?:[ -](Share ?Alike|No ?Derivatives))?[ ,-]*(\d\.\d)", base, re.I)
        if not m:
            return None
        tipo = (m.group(1) or "").lower()
        sufixo_tipo = "-SA" if "share" in tipo else ("-ND" if "no" in tipo else "")
        return f"CC BY{sufixo_tipo} {m.group(2)}", url_lic
    codigo = "BY" + (("-" + m.group(1).upper()) if m.group(1) else "")
    return f"CC {codigo} {m.group(2)}", url_lic


def wikimedia_api(params: dict, timeout: int = 35) -> dict:
    pares = [(k, str(v)) for k, v in params.items()]
    pares.append(("format", "json"))
    url = WIKIMEDIA_API + "?" + urlencode(pares)
    bruto = http_get(url, timeout=timeout, tries=3, headers=WIKIMEDIA_HEADERS)
    dados = json.loads(bruto.decode("utf-8", "replace"))
    return dados if isinstance(dados, dict) else {}


def wikimedia_buscar_titulos(consulta: str, limite: int) -> list[str]:
    titulos: list[str] = []
    offset = 0
    while len(titulos) < limite and offset < 500:
        dados = wikimedia_api({
            "action": "query",
            "list": "search",
            "srsearch": consulta,
            "srnamespace": "6",
            "srlimit": str(min(50, max(1, limite - len(titulos)))),
            "sroffset": str(offset),
        })
        busca = (dados.get("query") or {}).get("search") or []
        if not busca:
            break
        for item in busca:
            if isinstance(item, dict) and item.get("title"):
                titulos.append(str(item["title"]))
        if "continue" in dados and isinstance(dados["continue"], dict):
            try:
                offset = int(dados["continue"].get("sroffset") or (offset + len(busca)))
            except (TypeError, ValueError):
                break
        else:
            break
    return list(dict.fromkeys(titulos))


def wikimedia_info_titulos(titulos: list[str], timeout: int = 35) -> dict[str, dict]:
    resultado: dict[str, dict] = {}
    for i in range(0, len(titulos), 20):
        lote = titulos[i:i + 20]
        dados = wikimedia_api({
            "action": "query",
            "titles": "|".join(lote),
            "prop": "videoinfo",
            "viprop": "url|size|mime|extmetadata",
        }, timeout=timeout)
        paginas = (dados.get("query") or {}).get("pages") or {}
        normalizacao = {}
        # A API pode normalizar títulos (espaços/underscores); casa por índice quando preciso.
        for p in paginas.values():
            if not isinstance(p, dict):
                continue
            titulo = str(p.get("title") or "")
            vi = p.get("videoinfo")
            if isinstance(vi, list) and vi and isinstance(vi[0], dict):
                resultado[titulo] = vi[0]
    return resultado


def wikimedia_coletar_catalogo(usar_cache: bool, workers: int) -> list[dict]:
    cache_nome = "wikimedia_catalogo.json"
    em_cache = ler_cache(cache_nome)
    if usar_cache and isinstance(em_cache, dict) and isinstance(em_cache.get("itens"), list):
        itens_cache = [x for x in em_cache["itens"] if isinstance(x, dict) and x.get("url")]
        if itens_cache:
            return itens_cache
    vistos: set[str] = set()
    itens: list[dict] = []
    for grupo in WIKIMEDIA_GRUPOS:
        try:
            titulos = wikimedia_buscar_titulos(grupo["consulta"], int(grupo["limite"]) * 2)
        except Exception as exc:  # noqa: BLE001
            print(f"AVISO Wikimedia Commons: busca {grupo['chave']} falhou: {exc}", file=sys.stderr)
            continue
        info = wikimedia_info_titulos(titulos)
        aceitos = 0
        for titulo in titulos:
            if aceitos >= int(grupo["limite"]):
                break
            chave = titulo[5:] if titulo.startswith("File:") else titulo
            if chave in vistos:
                continue
            vi = info.get(titulo) or info.get(titulo.replace("_", " ")) or info.get(titulo.replace(" ", "_"))
            if not vi:
                # A API normaliza o título; procura por sufixo comum.
                for k, v in info.items():
                    if k.lower() == titulo.lower() or k.lower().replace("_", " ") == titulo.lower().replace("_", " "):
                        vi = v
                        break
            if not isinstance(vi, dict):
                continue
            url = str(vi.get("url") or "").strip()
            if not url:
                continue
            partes = urlsplit(url)
            url_limpa = urlunsplit((partes.scheme, partes.netloc, partes.path, "", ""))
            mime = str(vi.get("mime") or "").lower()
            ext = url_limpa.lower().rsplit(".", 1)[-1] if "." in url_limpa else ""
            if not (mime.startswith("video/") or ext in ("webm", "ogv", "ogg", "mp4")):
                continue
            host = (partes.hostname or "").lower()
            if host != "upload.wikimedia.org":
                continue
            em = vi.get("extmetadata") if isinstance(vi.get("extmetadata"), dict) else {}
            lic = wikimedia_licenca(em)
            if lic is None:
                continue
            categorias_val = em.get("Categories")
            if isinstance(categorias_val, dict):
                categorias = wikimedia_limpo(categorias_val.get("value"))
            else:
                categorias = wikimedia_limpo(categorias_val)
            descricao_val = em.get("ImageDescription")
            if isinstance(descricao_val, dict):
                descricao = wikimedia_limpo(descricao_val.get("value"))[:600]
            else:
                descricao = wikimedia_limpo(descricao_val)[:600]
            vistos.add(chave)
            item = {
                "titulo": titulo,
                "arquivo": chave,
                "url": url_limpa,
                "mime": mime,
                "tamanho": vi.get("size"),
                "duracao": vi.get("duration"),
                "licenca": lic[0],
                "licenca_url": lic[1] or str(vi.get("descriptionurl") or ""),
                "categorias": categorias,
                "descricao": descricao,
                "grupo": grupo["chave"],
                "categoria": grupo.get("categoria") or "filmes",
                "generos_base": grupo.get("generos_base") or [],
            }
            itens.append(item)
            aceitos += 1
        print(f"Wikimedia Commons catálogo [{grupo['chave']}]: {aceitos} itens")
    gravar_cache(cache_nome, {"itens": itens})
    return itens


def wikimedia_idioma(texto: str) -> tuple[str, str]:
    baixo = strip_accents(texto).lower()
    for marca, idioma, pais in WIKIMEDIA_IDIOMAS:
        if marca in baixo:
            return idioma, pais
    return "English", "US"


def wikimedia_generos(item: dict, texto_cats: str) -> list[str]:
    texto = " ".join([
        item.get("titulo") or "",
        item.get("descricao") or "",
        texto_cats,
    ])
    valores = normalizar_generos([texto])
    baixo = strip_accents(texto).lower()
    extras = []
    for termo, slugs in (
        ("cartoon", ["animacao", "infantil"]),
        ("animated", ["animacao"]),
        ("animation", ["animacao"]),
        ("comedy", ["comedia"]),
        ("horror", ["terror"]),
        ("science fiction", ["ficcao-cientifica"]),
        ("western", ["faroeste"]),
        ("romance", ["romance"]),
        ("drama", ["drama"]),
        ("war", ["guerra"]),
        ("action", ["acao"]),
        ("documentary", ["educativo"]),
        ("silent", []),
    ):
        if termo in baixo:
            extras.extend(slugs)
    base = item.get("generos_base") or []
    return normalizar_generos(valores + extras + list(base))


def wikimedia_montar_entradas(catalogo: list[dict]) -> list[dict]:
    meta = FONTES["wikimedia"]
    entradas: list[dict] = []
    for item in catalogo or []:
        titulo_arquivo = str(item.get("titulo") or "")
        if not titulo_arquivo:
            continue
        base = titulo_arquivo[5:] if titulo_arquivo.startswith("File:") else titulo_arquivo
        display = re.sub(r"\.(webm|ogv|ogg|mp4)$", "", base, flags=re.I)
        display = normalizar_espacos(display.replace("_", " "))
        if not display:
            continue
        url = str(item.get("url") or "")
        if not re.match(r"^https://upload\.wikimedia\.org/wikipedia/commons/[0-9a-f]/[0-9a-f]{2}/", url):
            continue
        h = hashlib.sha1(titulo_arquivo.encode("utf-8")).hexdigest()[:12]
        tvg_id = f"wikimedia-vod-{h}"
        cats = str(item.get("categorias") or "")
        slug = item.get("categoria") or "filmes"
        texto = " ".join([display, item.get("descricao") or "", cats])
        if slug == "filmes" and re.search(r"\b(documentary|documentario)\b", strip_accents(texto).lower()):
            slug = "documentarios"
        elif slug == "documentarios":
            slug = "documentarios"
        generos = wikimedia_generos(item, cats)
        idioma, pais = wikimedia_idioma(texto)
        try:
            duracao = int(float(item.get("duracao") or 0))
        except (TypeError, ValueError):
            duracao = 0
        entradas.append({
            "source_id": "wikimedia",
            "content_id": str(item.get("arquivo") or base),
            "content_key": tvg_id,
            "id_episodio": 0,
            "slug": slug,
            "media": "movie",
            "group": GRUPOS[(slug, "movie")],
            "generos": generos,
            "season": 0,
            "episode": 0,
            "display": sanitize_name(display)[:300].strip(),
            "tvg_id": tvg_id,
            "logo": "",
            "url": url,
            "duracao": duracao,
            "titulo": display,
            "ep_titulo": "",
            "fonte": meta["fonte"],
            "language": idioma,
            "country": pais,
            "licenca": item.get("licenca") or "Domínio público",
            "licenca_url": item.get("licenca_url") or "",
            "directives": [f"#EXTVLCOPT:http-user-agent={UA_BROWSER}"],
        })
    return entradas


def coletar_fonte_wikimedia(args, pais_global: str) -> tuple[list[dict], dict]:
    t0 = time.time()
    catalogo = wikimedia_coletar_catalogo(args.usar_cache, workers=args.workers)
    entradas = wikimedia_montar_entradas(catalogo)
    if not entradas:
        raise RuntimeError("nenhuma entrada do Wikimedia Commons passou na curadoria")
    print(f"Wikimedia Commons: {len(entradas)} entradas (WebM/OGV/MP4 com licença livre)")
    resumo: dict = {"verificacao_habilitada": not args.sem_verificar_streams}
    urls = sorted({e["url"] for e in entradas})
    if not args.sem_verificar_streams:
        status_url, resumo_v = verificar_lote_amostra(
            entradas, "wikimedia", max(16, args.workers), max_testes=60, timeout=12
        )
        resumo.update(resumo_v)
        print(
            f"Wikimedia Commons: {resumo_v.get('urls_ok', 0)} ok, "
            f"{resumo_v.get('urls_indisponiveis_404', 0)} 404/410 "
            f"(amostra de {resumo_v.get('urls_testadas', 0)}/{len(urls)})"
        )
    else:
        status_url = {}
        resumo["urls_unicas"] = len(urls)
    finais, removidos = resolver_generico(entradas, status_url)
    resumo.update(removidos)
    resumo["tempo_segundos"] = round(time.time() - t0, 1)
    return finais, resumo


# ---------------------------------------------------------------------------
# NASA Image and Video Library: vídeos oficiais em domínio público
# ---------------------------------------------------------------------------
NASA_SEARCH_BASE = "https://images-api.nasa.gov/search"
NASA_ASSET_BASE = "https://images-api.nasa.gov/asset/"
NASA_CONSULTAS = [
    ("documentary", 10),
    ("Apollo", 12),
    ("Artemis", 10),
    ("Mars", 12),
    ("Hubble", 10),
    ("James Webb", 10),
    ("International Space Station", 10),
    ("Earth", 10),
    ("science", 10),
    ("animation", 8),
    ("history", 8),
    ("exploration", 10),
]


def nasa_url_limpa(href: str) -> str:
    url = str(href or "").strip()
    if url.startswith("http://"):
        url = "https://" + url[len("http://"):]
    partes = urlsplit(url)
    if (partes.hostname or "").lower() != "images-assets.nasa.gov":
        return url
    caminho = quote(unquote(partes.path), safe="/:@!$&'()*+,;=-._~")
    return urlunsplit(("https", partes.netloc, caminho, "", ""))


def nasa_escolher_mp4(assets: list[dict]) -> str | None:
    candidatos: list[tuple[int, str]] = []
    for a in assets or []:
        if not isinstance(a, dict):
            continue
        href = str(a.get("href") or "")
        if not href.lower().endswith(".mp4"):
            continue
        baixo = href.lower()
        if any(x in baixo for x in ("~mobile.mp4", "~preview.mp4", "~thumb.mp4")):
            continue
        if "~large.mp4" in baixo:
            rank = 0
        elif "~medium.mp4" in baixo:
            rank = 1
        elif "~orig.mp4" in baixo:
            rank = 2
        elif "~small.mp4" in baixo:
            rank = 3
        else:
            rank = 4
        url = nasa_url_limpa(href)
        if not url.startswith("https://images-assets.nasa.gov/video/"):
            continue
        candidatos.append((rank, url))
    if not candidatos:
        return None
    candidatos.sort()
    return candidatos[0][1]


def nasa_buscar_consulta(termo: str, limite: int) -> list[dict]:
    url = NASA_SEARCH_BASE + "?" + urlencode({
        "media_type": "video",
        "q": termo,
        "page_size": str(max(1, limite)),
    })
    bruto = http_get(url, timeout=35, tries=3, headers=HTML_HEADERS)
    dados = json.loads(bruto.decode("utf-8", "replace"))
    col = (dados.get("collection") if isinstance(dados, dict) else None) or {}
    itens = col.get("items") if isinstance(col, dict) else None
    saida = []
    for it in itens or []:
        if not isinstance(it, dict):
            continue
        data = it.get("data")
        if isinstance(data, list) and data and isinstance(data[0], dict):
            d = dict(data[0])
        else:
            continue
        nasa_id = str(d.get("nasa_id") or "").strip()
        if not nasa_id:
            continue
        logo = ""
        links = it.get("links") if isinstance(it.get("links"), list) else []
        for l in links:
            if isinstance(l, dict) and l.get("render") == "image" and l.get("href"):
                href = str(l["href"])
                if href.endswith(("~medium.jpg", "~thumb.jpg", "~small.jpg")):
                    logo = nasa_url_limpa(href)
                    if href.endswith("~medium.jpg"):
                        break
        d["_logo"] = logo
        d["_consulta"] = termo
        saida.append(d)
    return saida


def nasa_coletar_catalogo(usar_cache: bool, workers: int) -> list[dict]:
    cache_nome = "nasa_catalogo.json"
    em_cache = ler_cache(cache_nome)
    if usar_cache and isinstance(em_cache, dict) and isinstance(em_cache.get("itens"), list):
        itens_cache = [x for x in em_cache["itens"] if isinstance(x, dict) and x.get("url")]
        if itens_cache:
            return itens_cache
    base: dict[str, dict] = {}
    for termo, limite in NASA_CONSULTAS:
        try:
            itens = nasa_buscar_consulta(termo, limite)
        except Exception as exc:  # noqa: BLE001
            print(f"AVISO NASA: busca {termo!r} falhou: {exc}", file=sys.stderr)
            continue
        for d in itens:
            nid = str(d.get("nasa_id") or "").strip()
            if nid and nid not in base:
                base[nid] = d
    if not base:
        raise RuntimeError("NASA Image and Video Library não retornou resultados")

    def resolver(nid: str):
        try:
            url = NASA_ASSET_BASE + quote(nid, safe="")
            bruto = http_get(url, timeout=35, tries=3, headers=HTML_HEADERS)
            dados = json.loads(bruto.decode("utf-8", "replace"))
            col = (dados.get("collection") if isinstance(dados, dict) else None) or {}
            assets = col.get("items") if isinstance(col, dict) else []
            mp4 = nasa_escolher_mp4(assets if isinstance(assets, list) else [])
            return nid, mp4, None
        except Exception as exc:  # noqa: BLE001
            return nid, None, str(exc)

    itens: list[dict] = []
    ids = sorted(base)
    print(f"NASA: resolvendo arquivos MP4 de {len(ids)} vídeos...")
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, min(workers, 16))) as ex:
        for nid, mp4, erro in ex.map(resolver, ids):
            if erro is not None or not mp4:
                continue
            d = base[nid]
            itens.append({
                "nasa_id": nid,
                "titulo": ia_titulo(d.get("title")) or nid,
                "descricao": normalizar_espacos(d.get("description"))[:600],
                "data": str(d.get("date_created") or "")[:10],
                "keywords": d.get("keywords") if isinstance(d.get("keywords"), list) else [],
                "logo": d.get("_logo") or "",
                "url": mp4,
            })
    gravar_cache(cache_nome, {"itens": itens})
    return itens


def nasa_montar_entradas(catalogo: list[dict]) -> list[dict]:
    meta = FONTES["nasa"]
    entradas: list[dict] = []
    for item in catalogo or []:
        nid = str(item.get("nasa_id") or "").strip()
        url = str(item.get("url") or "")
        if not nid or not url:
            continue
        titulo = normalizar_espacos(item.get("titulo") or nid)
        if not titulo:
            continue
        h = hashlib.sha1(nid.encode("utf-8")).hexdigest()[:12]
        tvg_id = f"nasa-vod-{h}"
        ano = ia_ano(item.get("data"))
        display = titulo if (not ano or RE_ANO_FINAL.search(titulo)) else f"{titulo} ({ano})"
        texto = " ".join([titulo, item.get("descricao") or "", " ".join(str(k) for k in item.get("keywords") or [])])
        generos = normalizar_generos([texto]) + ["educativo"]
        slug = "documentarios"
        entradas.append({
            "source_id": "nasa",
            "content_id": nid,
            "content_key": tvg_id,
            "id_episodio": 0,
            "slug": slug,
            "media": "movie",
            "group": GRUPOS[(slug, "movie")],
            "generos": normalizar_generos(generos),
            "season": 0,
            "episode": 0,
            "display": sanitize_name(display)[:300].strip(),
            "tvg_id": tvg_id,
            "logo": item.get("logo") or "",
            "url": url,
            "duracao": 0,
            "titulo": titulo,
            "ep_titulo": "",
            "fonte": meta["fonte"],
            "language": "English",
            "country": "US",
            "licenca": "Domínio público (NASA)",
            "licenca_url": "",
            "directives": [],
        })
    return entradas


def coletar_fonte_nasa(args, pais_global: str) -> tuple[list[dict], dict]:
    t0 = time.time()
    catalogo = nasa_coletar_catalogo(args.usar_cache, workers=args.workers)
    entradas = nasa_montar_entradas(catalogo)
    if not entradas:
        raise RuntimeError("nenhuma entrada da NASA passou na curadoria")
    print(f"NASA: {len(entradas)} vídeos em MP4 direto (domínio público)")
    resumo: dict = {"verificacao_habilitada": not args.sem_verificar_streams}
    urls = sorted({e["url"] for e in entradas})
    if not args.sem_verificar_streams:
        status_url, resumo_v = verificar_lote_amostra(
            entradas, "nasa", max(16, args.workers), max_testes=50, timeout=12
        )
        resumo.update(resumo_v)
        print(
            f"NASA: MP4 {resumo_v.get('urls_ok', 0)} ok, "
            f"{resumo_v.get('urls_indisponiveis_404', 0)} 404/410 "
            f"(amostra de {resumo_v.get('urls_testadas', 0)}/{len(urls)})"
        )
    else:
        status_url = {}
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
    generos = e.get("generos") or []
    if generos:
        nomes = [GENERO_NOME[g] for g in generos if g in GENERO_NOME]
        if nomes:
            attrs["genero"] = ", ".join(nomes)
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


def caminho_subcategoria(categoria_slug: str, genero_slug: str) -> Path:
    return CAT_DIR / categoria_slug / f"{genero_slug}.m3u"


def _gerar_subcategorias(cat_slug: str, do_cat: list[dict]) -> list[dict]:
    """Gera as listas por gênero dentro de uma categoria (ex.: Filmes > Ação)."""
    por_genero: dict[str, list[dict]] = defaultdict(list)
    for e in do_cat:
        for gen in e.get("generos") or []:
            if gen in GENERO_ORDEM:
                por_genero[gen].append(e)
    subcats: list[dict] = []
    for gen_slug, gen_nome in GENEROS:
        entradas_gen = por_genero.get(gen_slug) or []
        if not entradas_gen:
            continue
        caminho = caminho_subcategoria(cat_slug, gen_slug)
        escrever_m3u(caminho, entradas_gen)
        info = _stats_arquivo(caminho, entradas_gen)
        por_fonte = [
            {"id": sid, "entradas": sum(1 for e in entradas_gen if e["source_id"] == sid)}
            for sid in FONTES_ORDEM
            if any(e["source_id"] == sid for e in entradas_gen)
        ]
        subcats.append({
            "slug": gen_slug,
            "nome": gen_nome,
            "categoria": cat_slug,
            "arquivo": info["arquivo"],
            "caminho": info["caminho"],
            "entradas": info["entradas"],
            "filmes": info["filmes"],
            "episodios": info["episodios"],
            "conteudos": info["conteudos"],
            "bytes": info["bytes"],
            "por_fonte": por_fonte,
        })
    return subcats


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
        registro_cat = {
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
        }
        if cat["slug"] in CATEGORIAS_COM_SUBCATEGORIAS:
            registro_cat["subcategorias"] = _gerar_subcategorias(cat["slug"], do_cat)
        categorias_info.append(registro_cat)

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
            "Brasil, Retina Latina, Internet Archive (Blender e acervos de domínio público/"
            "Creative Commons), Wikimedia Commons e NASA Image and Video Library. Sem EPG. "
            "Entradas com tvg-type=\"movie\"/\"series\" e group-title reconhecidos por apps "
            "como o Saimo TV."
        ),
        "observacao": (
            "O VOD fica separado das listas de canais lineares. Há uma lista completa "
            "unificada (VOD-Todas-Fontes.m3u), listas completas por fonte e categorias "
            "unificadas; as categorias Filmes e Séries também têm subcategorias por gênero "
            "(por-categoria/filmes e por-categoria/series), e a TV Brasil Play mantém suas "
            "categorias próprias. Alguns "
            "streams são restritos ao Brasil (EBC /geo) ou podem variar por região; a Retina "
            "Latina e o Wikimedia Commons usam MP4/WebM direto com User-Agent de navegador "
            "(diretiva EXTVLCOPT); o Internet Archive, o Wikimedia Commons e a NASA trazem a "
            "licença no atributo licenca (domínio público, CC0 ou CC BY/BY-SA/BY-ND)."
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
        esperados_sub = {f"{g}.m3u" for g, _nome in GENEROS}
        for cat_slug in CATEGORIAS_COM_SUBCATEGORIAS:
            sub_dir = CAT_DIR / cat_slug
            if not sub_dir.is_dir():
                continue
            for caminho in sub_dir.glob("*.m3u"):
                if caminho.name not in esperados_sub:
                    caminho.unlink()


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Gera as listas VOD públicas (EBC, Pluto TV Brasil, Retina Latina, Internet Archive, "
            "Wikimedia Commons e NASA)."
        )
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
    por_fonte["wikimedia"], resumos["wikimedia"] = coletar_fonte_wikimedia(args, pais)
    por_fonte["nasa"], resumos["nasa"] = coletar_fonte_nasa(args, pais)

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
        subcats = c.get("subcategorias") or []
        if subcats:
            resumo_sub = ", ".join(f"{sc['nome']}={sc['entradas']}" for sc in subcats)
            print(f"      Subcategorias ({len(subcats)}): {resumo_sub}")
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
