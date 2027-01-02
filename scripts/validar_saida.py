#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Valida as listas geradas antes de commitar/publicar.

Estrutura validada:
- Lista Completa (listas-prontas/Brasil-PT-BR-Completa.m3u): #EXTM3U com EPG embutido
  no cabeçalho (url-tvg/x-tvg-url), pois é o link principal do README/site.
- Demais listas padrão (raiz e por-categoria/): #EXTM3U sem EPG no cabeçalho.
- com-epg/ (espelhando a raiz e por-categoria/): mesmas entradas, cabeçalho com URL do EPG.
- Radios-PT-BR.m3u: apenas versão padrão (rádios não têm EPG).
- internacional/: área separada de outras línguas, por idioma/país, sem EPG,
  classificada por tipo de fonte (publico ou comunitario).

Uso:
    python3 scripts/validar_saida.py
"""
from __future__ import annotations

import json
import re
import sys
import zipfile
from collections import Counter
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
import m3u_core as m  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
LISTAS = ROOT / "listas-prontas"
POR_CATEGORIA = LISTAS / "por-categoria"
COM_EPG = LISTAS / "com-epg"
COM_EPG_CATEGORIA = COM_EPG / "por-categoria"
INTERNACIONAL = LISTAS / "internacional"
INDICE_INTL = ROOT / "dados" / "internacional.json"
VOD_DIR = LISTAS / "vod"
VOD_CATEGORIA = VOD_DIR / "por-categoria"
INDICE_VOD = ROOT / "dados" / "vod.json"

# Classificação usada por apps como o Saimo TV para reconhecer VOD.
RE_VOD_GROUP_TOKEN = re.compile(
    r"(?<![a-z0-9])(filmes?|movies?|vod|series?|novelas?|animes?|doramas?|temporadas?)(?![a-z0-9])"
)
VOD_GROUP_PROIBIDOS = ("24h", "24 horas", "24/7", "ao vivo", "canal", "canais", "live")
GENERO_MIDIA = re.compile(r"^([a-z]+)-vod-")
RE_VOD_SUFIXO = re.compile(r"-s(\d{2,3})e(\d{2,3})$")
RE_VOD_NOME_EP = re.compile(r"(?<![0-9A-Za-z])S(\d{2,3})E(\d{1,3})(?![0-9A-Za-z])")
RE_VOD_URL_EBC = re.compile(
    r"^https://videos\.ebc\.com\.br/(geo|play)/[A-Za-z0-9_-]+/hls/master\.m3u8$"
)
RE_VOD_URL_RETINA = re.compile(
    r"^https://storage\.cdnmedia\.tv/video/retina/[^?#]+\.(mp4|m4v)$", re.I
)
RE_VOD_URL_IA = re.compile(r"^https://archive\.org/download/[^/]+/[^?#]+$")
RE_VOD_URL_WIKIMEDIA = re.compile(
    r"^https://upload\.wikimedia\.org/wikipedia/commons/[0-9a-f]/[0-9a-f]{2}/[^?#]+\.(?:webm|ogv|ogg|mp4)$",
    re.I,
)
RE_VOD_URL_NASA = re.compile(
    r"^https://images-assets\.nasa\.gov/video/[^?#]+\.mp4$", re.I
)
RE_VOD_LICENCA_CC = re.compile(r"^CC BY(?:-ND|-SA)? \d\.\d(?: [A-Z]{2})?$")
RE_VOD_LICENCA_IA = re.compile(
    r"^(?:Domínio público(?: \(EUA\))?|CC0 1\.0|CC BY(?:-ND|-SA)? \d\.\d(?: [A-Z]{2})?)$"
)
RE_VOD_LICENCA_WIKIMEDIA = re.compile(
    r"^(?:Domínio público|CC0 1\.0|CC BY(?:-ND|-SA)? \d\.\d)$"
)
RE_VOD_LICENCA_NASA = re.compile(r"^Domínio público \(NASA\)$")
VOD_FONTES = {
    "ebc": {"rotulo": "TV Brasil Play (EBC)", "arquivo": "TV-Brasil-Play-VOD.m3u"},
    "retina": {"rotulo": "Retina Latina", "arquivo": "Retina-Latina-VOD.m3u"},
    "ia": {"rotulo": "Internet Archive", "arquivo": "Internet-Archive-VOD.m3u"},
    "wikimedia": {"rotulo": "Wikimedia Commons", "arquivo": "Wikimedia-Commons-VOD.m3u"},
    "nasa": {"rotulo": "NASA", "arquivo": "NASA-VOD.m3u"},
}
VOD_ARQ_COMPLETA = "VOD-Todas-Fontes.m3u"
VOD_CATEGORIAS = {
    "filmes": {"nome": "Filmes", "arquivo": "VOD-Filmes.m3u", "ebc": "TV-Brasil-Play-Filmes.m3u"},
    "series": {"nome": "Séries", "arquivo": "VOD-Series.m3u", "ebc": "TV-Brasil-Play-Series.m3u"},
    "documentarios": {"nome": "Documentários", "arquivo": "VOD-Documentarios.m3u", "ebc": "TV-Brasil-Play-Documentarios.m3u"},
    "infantil": {"nome": "Infantil", "arquivo": "VOD-Infantil.m3u", "ebc": "TV-Brasil-Play-Infantil.m3u"},
    "novelas": {"nome": "Novelas", "arquivo": "VOD-Novelas.m3u", "ebc": "TV-Brasil-Play-Novelas.m3u"},
}
VOD_GENEROS = {
    "acao": "Ação",
    "aventura": "Aventura",
    "comedia": "Comédia",
    "drama": "Drama",
    "romance": "Romance",
    "suspense": "Suspense",
    "terror": "Terror",
    "ficcao-cientifica": "Ficção Científica",
    "fantasia": "Fantasia",
    "ficcao": "Ficção",
    "animacao": "Animação",
    "anime": "Anime",
    "crime": "Crime",
    "faroeste": "Faroeste",
    "guerra": "Guerra",
    "musical": "Musical",
    "infantil": "Infantil",
    "familia": "Família",
    "religioso": "Religioso",
    "esportes": "Esportes",
    "noticias": "Notícias",
    "jornalismo": "Jornalismo",
    "reality": "Reality",
    "variedades": "Variedades",
    "entretenimento": "Entretenimento",
    "talk-show": "Talk Show",
    "game-show": "Game Show",
    "culinaria": "Culinária",
    "educativo": "Educativo",
    "estilo-de-vida": "Estilo de Vida",
    "jovem-adulto": "Jovem Adulto",
    "experimental": "Experimental",
}
VOD_CATEGORIAS_COM_SUBCATEGORIAS = ("filmes", "series")
VOD_PREFIXO_GRUPO = {"filmes": "Filmes", "series": "Séries"}
VOD_GRUPOS_GENERO = {
    slug: {f"{prefixo} - {nome}" for nome in VOD_GENEROS.values()} | {f"{prefixo} - Outros"}
    for slug, prefixo in VOD_PREFIXO_GRUPO.items()
}
VOD_GRUPOS_POR_SLUG = {
    "filmes": VOD_GRUPOS_GENERO["filmes"],
    "series": VOD_GRUPOS_GENERO["series"],
    "documentarios": {"Filmes - Documentários", "Séries - Documentários"},
    "infantil": {"Filmes Infantis", "Séries Infantis"},
    "novelas": {"Novelas"},
}
VOD_GRUPOS_VALIDOS = set().union(*VOD_GRUPOS_POR_SLUG.values())
VOD_PAISES_RETINA = {
    "AR", "BO", "BR", "CL", "CO", "CR", "CU", "DO", "EC", "SV", "GT", "HN", "MX",
    "NI", "PA", "PY", "PE", "PR", "ES", "UY", "VE",
}
VOD_LINGUAS_RETINA = {"Spanish", "Portuguese", "English"}
VOD_ID_PADROES = {
    "ebc": (
        re.compile(r"^ebc-vod-\d+$"),
        re.compile(r"^ebc-vod-\d+-s\d{2,3}e\d{2,3}$"),
    ),
    "retina": (
        re.compile(r"^retina-vod-[a-z0-9-]+$"),
        re.compile(r"^retina-vod-serie-[a-z0-9-]+-s\d{2,3}e\d{2,3}$"),
    ),
    "ia": (
        re.compile(r"^ia-vod-[A-Za-z0-9_.-]+$"),
        re.compile(r"^ia-vod-serie-[a-f0-9]{10}-s\d{2,3}e\d{2,3}$"),
    ),
    "wikimedia": (
        re.compile(r"^wikimedia-vod-[a-f0-9]{12}$"),
        None,
    ),
    "nasa": (
        re.compile(r"^nasa-vod-[a-f0-9]{12}$"),
        None,
    ),
}
VOD_PARES_IA = {
    ("English", "NL"), ("English", "US"), ("Portuguese", "BR"), ("Spanish", "ES"),
    ("French", "FR"), ("German", "DE"), ("Italian", "IT"), ("Russian", "RU"),
    ("Japanese", "JP"),
}
VOD_PARES_WIKIMEDIA = {
    ("Portuguese", "BR"), ("Spanish", "ES"), ("French", "FR"), ("German", "DE"),
    ("Italian", "IT"), ("English", "US"),
}

MINIMOS = {
    "Brasil-PT-BR-Oficial-Publico.m3u": 20,
    "Brasil-PT-BR-Portais-Oficiais.m3u": 50,
    "Brasil-PT-BR-Completa.m3u": 200,
    "Radios-PT-BR.m3u": 1,
}
PRINCIPAIS_TV = [k for k in MINIMOS if k != "Radios-PT-BR.m3u"]
PREFIXOS_DIRETIVA = ("#EXTVLCOPT", "#KODIPROP", "#EXTHTTP")
GRUPOS_TV_BR = [
    "TV Pública, Educativa e Cultura",
    "TV Aberta, Regional e Comunitária",
    "TV Legislativa e Justiça",
    "Notícias",
    "Esportes",
    "Filmes e Séries",
    "Infantil e Animação",
    "Documentários e Natureza",
    "Música",
    "Religioso",
    "Entretenimento e Variedades",
    "Outros",
]
GRUPOS_RADIO_BR = [
    "Rádios - Música",
    "Rádios - Notícias",
    "Rádios - Religiosas",
    "Rádios - Esportes",
    "Rádios - Cultura e Educação",
    "Rádios - Variedades",
    "Rádios - Outros",
]
GRUPOS_RADIO_BR_SET = set(GRUPOS_RADIO_BR)
ORDEM_GRUPOS_BR = GRUPOS_TV_BR + GRUPOS_RADIO_BR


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


def validar_par(padrao: Path, com_epg: Path, minimo: int = 1,
                epg_no_padrao: bool = False) -> list[str]:
    """Valida o arquivo principal e a versão em com-epg/, conferindo que só o cabeçalho muda."""
    if epg_no_padrao:
        erros = validar_lista(padrao, minimo, exigir_epg=True)
    else:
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


def validar_internacional() -> tuple[list[str], int, int]:
    """Valida a área separada de outras línguas usando o índice dados/internacional.json."""
    erros: list[str] = []
    total_listas = total_canais = 0
    if not INDICE_INTL.is_file():
        return (["dados/internacional.json não existe"], 0, 0)
    try:
        indice = json.loads(INDICE_INTL.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return ([f"dados/internacional.json inválido: {exc}"], 0, 0)

    idiomas = indice.get("idiomas") or []
    if not idiomas:
        erros.append("dados/internacional.json: nenhum idioma")
    vistos: set[Path] = set()
    extras: set[Path] = set()
    for lang in idiomas:
        lang_nome = lang.get("nome", "")
        lang_slug = lang.get("slug", "")
        if not lang_nome or not lang_slug:
            erros.append("dados/internacional.json: idioma sem nome/slug")
            continue
        if lang.get("total_listas") != len(lang.get("paises") or []):
            erros.append(f"dados/internacional.json: total_listas inconsistente em {lang_nome}")
        soma_lang = 0
        for pais in lang.get("paises") or []:
            rel = pais.get("caminho", "")
            caminho = ROOT / rel
            if caminho in vistos:
                erros.append(f"dados/internacional.json: lista repetida {rel}")
                continue
            vistos.add(caminho)
            if caminho.parent != INTERNACIONAL / lang_slug:
                erros.append(f"{rel}: fora da pasta do idioma {lang_slug}")
            if caminho.name != f"{lang_slug}-{pais.get('slug')}.m3u":
                erros.append(f"{rel}: nome de arquivo fora do padrão")
            erros += validar_lista(caminho, 0, proibir_epg=True)
            if not caminho.is_file():
                continue
            entradas = m.parse_m3u_file(caminho)
            if len(entradas) != pais.get("canais"):
                erros.append(f"{rel}: índice diz {pais.get('canais')} canais, arquivo tem {len(entradas)}")
            esperado_grupo = f"{lang_nome} · {pais.get('nome')}"
            pub = com = 0
            for e in entradas:
                if e.get("idioma") != lang_nome:
                    erros.append(f"{rel}: entrada sem idioma={lang_nome} ({e.name})")
                if e.get("pais") != pais.get("nome"):
                    erros.append(f"{rel}: entrada sem pais={pais.get('nome')} ({e.name})")
                if e.get("group-title") != esperado_grupo:
                    erros.append(f"{rel}: group-title inesperado em {e.name} ({e.get('group-title')})")
                tipo = e.get("tipo")
                if tipo == "publico":
                    pub += 1
                elif tipo == "comunitario":
                    com += 1
                else:
                    erros.append(f"{rel}: tipo de fonte inválido/ausente em {e.name} ({tipo})")
                if not e.get("fonte"):
                    erros.append(f"{rel}: entrada sem fonte ({e.name})")
                if not e.url.lower().startswith(("http://", "https://")):
                    erros.append(f"{rel}: URL inválida em {e.name}")
            if pub != pais.get("publicos") or com != pais.get("comunitarios"):
                erros.append(f"{rel}: contagem de tipos diverge do índice")
            soma_lang += len(entradas)
            total_listas += 1
            total_canais += len(entradas)
        if lang.get("total_canais") != soma_lang:
            erros.append(f"dados/internacional.json: total_canais inconsistente em {lang_nome}")
        rel_completo = lang.get("caminho_completo", "")
        if not rel_completo:
            erros.append(f"dados/internacional.json: {lang_nome} sem caminho_completo")
        else:
            caminho_completo = ROOT / rel_completo
            extras.add(caminho_completo)
            if caminho_completo.parent != INTERNACIONAL / lang_slug:
                erros.append(f"{rel_completo}: fora da pasta do idioma {lang_slug}")
            erros += validar_lista(caminho_completo, 0, proibir_epg=True)
            if caminho_completo.is_file():
                entradas_lang = m.parse_m3u_file(caminho_completo)
                esperado_lang = lang.get("total_canais_completo", soma_lang)
                if len(entradas_lang) != esperado_lang:
                    erros.append(f"{rel_completo}: {len(entradas_lang)} entradas (esperado {esperado_lang})")
                esperado_grupo = f"{lang_nome} · "
                for e in entradas_lang:
                    if not e.get("group-title", "").startswith(esperado_grupo):
                        erros.append(f"{rel_completo}: group-title fora do idioma em {e.name}")
                        break

    if indice.get("total_listas") != total_listas:
        erros.append("dados/internacional.json: total_listas geral inconsistente")
    if indice.get("total_canais") != total_canais:
        erros.append("dados/internacional.json: total_canais geral inconsistente")

    rel_todas = indice.get("caminho_todas", "")
    todas = ROOT / rel_todas
    if not rel_todas:
        erros.append("dados/internacional.json: caminho_todas ausente")
    else:
        extras.add(todas)
        erros += validar_lista(todas, 0, proibir_epg=True)
        if todas.is_file():
            entradas_todas = m.parse_m3u_file(todas)
            if indice.get("total_canais_todas") != len(entradas_todas):
                erros.append(f"{rel_todas}: total_canais_todas inconsistente com o arquivo ({len(entradas_todas)})")

    if INTERNACIONAL.is_dir():
        no_disco = {p.resolve() for p in INTERNACIONAL.rglob("*.m3u")}
        esperados = ({p.resolve() for p in vistos if p.is_file()}
                     | {p.resolve() for p in extras if p.is_file()})
        for p in sorted(no_disco - esperados):
            erros.append(f"{p.relative_to(ROOT)}: lista internacional sem registro no índice")
        for p in sorted(esperados - no_disco):
            erros.append(f"{p.relative_to(ROOT)}: lista do índice ausente no disco")
        arquivo_todas = indice.get("arquivo_todas", "todas-as-linguas.m3u")
        for p in sorted(INTERNACIONAL.iterdir()):
            if p.is_dir():
                continue
            if p.name != arquivo_todas:
                erros.append(f"listas-prontas/internacional/{p.name}: arquivo inesperado na raiz")

    rel_zip = indice.get("caminho_zip", "")
    if not rel_zip:
        erros.append("dados/internacional.json: caminho_zip ausente")
    else:
        caminho_zip = ROOT / rel_zip
        if not caminho_zip.is_file():
            erros.append(f"{rel_zip} não existe")
        else:
            if indice.get("tamanho_zip_bytes") != caminho_zip.stat().st_size:
                erros.append(f"{rel_zip}: tamanho diverge do índice")
            try:
                with zipfile.ZipFile(caminho_zip) as zf:
                    nomes = set(zf.namelist())
                    if "LEIA-ME.txt" not in nomes:
                        erros.append(f"{rel_zip}: sem LEIA-ME.txt")
                    if "internacional.json" not in nomes:
                        erros.append(f"{rel_zip}: sem internacional.json")
                    no_zip = {n for n in nomes if n.endswith(".m3u")}
                    esperado_zip = {
                        "internacional/" + p.relative_to(INTERNACIONAL).as_posix()
                        for p in INTERNACIONAL.rglob("*.m3u")
                    }
                    if no_zip != esperado_zip:
                        erros.append(f"{rel_zip}: conteúdo de M3Us diverge das listas geradas")
                    ruims = [n for n in nomes if n.endswith(".m3u") and zf.read(n).splitlines()[:1] != [b"#EXTM3U"]]
                    if ruims:
                        erros.append(f"{rel_zip}: {len(ruims)} M3U(s) sem cabeçalho #EXTM3U puro")
            except zipfile.BadZipFile as exc:
                erros.append(f"{rel_zip}: ZIP inválido ({exc})")
    return erros, total_listas, total_canais


def _chave_conteudo_vod(tvg_id: str) -> str:
    return RE_VOD_SUFIXO.sub("", tvg_id or "")


def _conferir_stats_vod(rotulo: str, info: dict, entradas: list, caminho: Path,
                        erros: list[str]) -> tuple[int, int, int]:
    filmes = sum(1 for e in entradas if e.get("tvg-type") == "movie")
    episodios = sum(1 for e in entradas if e.get("tvg-type") == "series")
    conteudos = len({_chave_conteudo_vod(e.get("tvg-id") or "") for e in entradas})
    esperado = {
        "entradas": len(entradas),
        "filmes": filmes,
        "episodios": episodios,
        "conteudos": conteudos,
        "bytes": caminho.stat().st_size if caminho.is_file() else -1,
    }
    for campo, valor in esperado.items():
        if info.get(campo) != valor:
            erros.append(f"{rotulo}: {campo}={info.get(campo)!r} difere do arquivo ({valor})")
    return filmes, episodios, conteudos


def _validar_vod_arquivo(caminho: Path, minimo: int = 0,
                         fonte_esperada: str | None = None) -> tuple[list[str], list]:
    """Valida uma lista VOD (M3U puro, movie/series, group-title e URL por fonte)."""
    erros = validar_lista(caminho, minimo, proibir_epg=True)
    if not caminho.is_file():
        return erros, []
    entradas = m.parse_m3u_file(caminho)
    ids: Counter[str] = Counter()
    for e in entradas:
        nome = e.name.strip()
        tvg_id = (e.get("tvg-id") or "").strip()
        tvg_type = e.get("tvg-type")
        ids[tvg_id] += 1
        mm = GENERO_MIDIA.match(tvg_id)
        fonte = mm.group(1) if mm else ""
        if fonte not in VOD_FONTES:
            erros.append(f"{caminho.name}: tvg-id com prefixo de fonte desconhecido em {nome!r} ({tvg_id!r})")
            continue
        if fonte_esperada and fonte != fonte_esperada:
            erros.append(f"{caminho.name}: entrada de outra fonte ({fonte}) em lista de {fonte_esperada}: {nome!r}")
        if e.get("fonte") != VOD_FONTES[fonte]["rotulo"]:
            erros.append(
                f"{caminho.name}: atributo fonte={e.get('fonte')!r} deveria ser "
                f"{VOD_FONTES[fonte]['rotulo']!r} em {nome!r}"
            )
        padrao_filme, padrao_serie = VOD_ID_PADROES[fonte]
        if tvg_type not in ("movie", "series"):
            erros.append(f"{caminho.name}: tvg-type inválido/ausente em {nome!r} ({tvg_type!r})")
        elif tvg_type == "movie":
            if not padrao_filme.match(tvg_id) or RE_VOD_SUFIXO.search(tvg_id):
                erros.append(f"{caminho.name}: tvg-id de filme fora do padrão em {nome!r} ({tvg_id!r})")
        else:
            if padrao_serie is None or not padrao_serie.match(tvg_id):
                erros.append(f"{caminho.name}: tvg-id de série fora do padrão em {nome!r} ({tvg_id!r})")
            else:
                suf = RE_VOD_SUFIXO.search(tvg_id)
                m_nome = RE_VOD_NOME_EP.search(nome)
                if not m_nome:
                    erros.append(f"{caminho.name}: série sem padrão SxxEyy no nome: {nome!r}")
                elif suf and (
                    int(m_nome.group(1)) != int(suf.group(1))
                    or int(m_nome.group(2)) != int(suf.group(2))
                ):
                    erros.append(f"{caminho.name}: SxxEyy do nome difere do tvg-id em {nome!r}")
        grupo = e.get("group-title") or ""
        grupo_norm = m.strip_accents(grupo).lower()
        if grupo not in VOD_GRUPOS_VALIDOS:
            erros.append(f"{caminho.name}: group-title inesperado ({grupo!r}) em {nome!r}")
        elif not RE_VOD_GROUP_TOKEN.search(grupo_norm):
            erros.append(f"{caminho.name}: group-title sem token de VOD reconhecido ({grupo!r})")
        for proibido in VOD_GROUP_PROIBIDOS:
            if proibido in grupo_norm:
                erros.append(f"{caminho.name}: group-title contém termo proibido {proibido!r} ({grupo!r})")
                break
        url = e.url.strip()
        lingua = e.get("tvg-language") or ""
        pais = e.get("tvg-country") or ""
        if fonte == "ebc":
            if not RE_VOD_URL_EBC.match(url):
                erros.append(f"{caminho.name}: URL EBC fora do padrão em {nome!r} ({url[:80]})")
            if lingua != "Portuguese" or pais != "BR":
                erros.append(f"{caminho.name}: EBC deveria ter idioma Portuguese/país BR em {nome!r}")
        elif fonte == "retina":
            if not RE_VOD_URL_RETINA.match(url):
                erros.append(f"{caminho.name}: URL Retina Latina fora do padrão MP4 em {nome!r} ({url[:80]})")
            if lingua not in VOD_LINGUAS_RETINA:
                erros.append(f"{caminho.name}: idioma inválido na Retina Latina em {nome!r} ({lingua!r})")
            if pais not in VOD_PAISES_RETINA:
                erros.append(f"{caminho.name}: país inválido na Retina Latina em {nome!r} ({pais!r})")
            if not any(
                d.startswith("#EXTVLCOPT:http-user-agent=") for d in (e.directives or [])
            ):
                erros.append(
                    f"{caminho.name}: entrada Retina Latina sem diretiva EXTVLCOPT de User-Agent em {nome!r}"
                )
        elif fonte == "ia":
            if not RE_VOD_URL_IA.match(url):
                erros.append(f"{caminho.name}: URL Internet Archive fora do padrão em {nome!r} ({url[:80]})")
            if (lingua, pais) not in VOD_PARES_IA:
                erros.append(
                    f"{caminho.name}: idioma/país inesperado na Internet Archive em {nome!r} "
                    f"({lingua!r}/{pais!r})"
                )
            licenca = e.get("licenca") or ""
            if not RE_VOD_LICENCA_IA.match(licenca):
                erros.append(
                    f"{caminho.name}: licença aberta ausente/inválida na Internet Archive "
                    f"em {nome!r} ({licenca!r})"
                )
        elif fonte == "wikimedia":
            if not RE_VOD_URL_WIKIMEDIA.match(url):
                erros.append(
                    f"{caminho.name}: URL Wikimedia Commons fora do padrão em {nome!r} ({url[:80]})"
                )
            if (lingua, pais) not in VOD_PARES_WIKIMEDIA:
                erros.append(
                    f"{caminho.name}: idioma/país inesperado no Wikimedia Commons em {nome!r} "
                    f"({lingua!r}/{pais!r})"
                )
            licenca = e.get("licenca") or ""
            if not RE_VOD_LICENCA_WIKIMEDIA.match(licenca):
                erros.append(
                    f"{caminho.name}: licença aberta ausente/inválida no Wikimedia Commons "
                    f"em {nome!r} ({licenca!r})"
                )
            if not any(
                d.startswith("#EXTVLCOPT:http-user-agent=") for d in (e.directives or [])
            ):
                erros.append(
                    f"{caminho.name}: entrada Wikimedia Commons sem diretiva EXTVLCOPT de "
                    f"User-Agent em {nome!r}"
                )
        elif fonte == "nasa":
            if not RE_VOD_URL_NASA.match(url):
                erros.append(f"{caminho.name}: URL NASA fora do padrão em {nome!r} ({url[:80]})")
            if lingua != "English" or pais != "US":
                erros.append(
                    f"{caminho.name}: NASA deveria ter idioma English/país US em {nome!r}"
                )
            licenca = e.get("licenca") or ""
            if not RE_VOD_LICENCA_NASA.match(licenca):
                erros.append(
                    f"{caminho.name}: licença da NASA ausente/inválida em {nome!r} ({licenca!r})"
                )
        if not e.get("fonte"):
            erros.append(f"{caminho.name}: entrada sem fonte em {nome!r}")
        logo = e.get("tvg-logo") or ""
        if logo and not logo.startswith(("http://", "https://")):
            erros.append(f"{caminho.name}: tvg-logo inválido em {nome!r} ({logo[:80]})")
    duplicados = sorted(k for k, v in ids.items() if v > 1)
    if duplicados:
        erros.append(f"{caminho.name}: tvg-id repetido ({', '.join(duplicados[:5])})")
    return erros, entradas


def validar_vod() -> tuple[list[str], dict]:
    """Valida as listas VOD multi-fonte, o índice dados/vod.json, o site e o README."""
    erros: list[str] = []
    resumo = {"entradas": 0, "filmes": 0, "episodios": 0, "categorias": 0,
              "conteudos": 0, "fontes": 0}
    if not INDICE_VOD.is_file():
        return ["dados/vod.json não existe"], resumo
    try:
        indice = json.loads(INDICE_VOD.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return [f"dados/vod.json inválido: {exc}"], resumo
    if not isinstance(indice, dict):
        return ["dados/vod.json: raiz deveria ser um objeto"], resumo

    for campo in ("fonte", "fontes", "total_entradas", "total_filmes", "total_episodios",
                  "total_conteudos", "completa", "categorias", "verificacao_streams"):
        if campo not in indice:
            erros.append(f"dados/vod.json: campo {campo!r} ausente")

    completa = indice.get("completa") or {}
    categorias = indice.get("categorias") or []
    fontes = indice.get("fontes") or []
    if not isinstance(completa, dict):
        erros.append("dados/vod.json: completa inválida")
        completa = {}
    if not isinstance(categorias, list) or not categorias:
        erros.append("dados/vod.json: nenhuma categoria")
        categorias = []
    if not isinstance(fontes, list) or not fontes:
        erros.append("dados/vod.json: nenhuma fonte")
        fontes = []

    arquivos_esperados: set[Path] = set()
    urls_por_fonte: dict[str, set[str]] = {}
    entradas_por_fonte: dict[str, list] = {}
    conteudos_por_fonte: dict[str, int] = {}
    soma_fontes = {"entradas": 0, "filmes": 0, "episodios": 0, "conteudos": 0}
    ids_vistos: set[str] = set()

    # 1) Listas completas por fonte.
    for fonte in fontes:
        if not isinstance(fonte, dict):
            erros.append("dados/vod.json: fonte inválida")
            continue
        sid = str(fonte.get("id") or "")
        if sid not in VOD_FONTES:
            erros.append(f"dados/vod.json: fonte com id desconhecido ({sid!r})")
            continue
        if sid in ids_vistos:
            erros.append(f"dados/vod.json: fonte repetida ({sid})")
            continue
        ids_vistos.add(sid)
        for campo in ("nome", "fonte", "url", "idiomas", "pais", "licenca", "descricao",
                      "arquivo", "caminho", "entradas", "filmes", "episodios", "conteudos",
                      "bytes", "verificacao_streams"):
            if campo not in fonte:
                erros.append(f"dados/vod.json: fonte {sid} sem campo {campo!r}")
        arq_f = str(fonte.get("arquivo") or "")
        arq_esperado = VOD_FONTES[sid]["arquivo"]
        if arq_f != arq_esperado:
            erros.append(f"dados/vod.json: fonte {sid} arquivo={arq_f!r}, esperado {arq_esperado!r}")
        if fonte.get("caminho") != f"listas-prontas/vod/{arq_f}":
            erros.append(f"dados/vod.json: fonte {sid} com caminho fora do padrão")
        if fonte.get("fonte") != VOD_FONTES[sid]["rotulo"]:
            erros.append(
                f"dados/vod.json: fonte {sid} com rótulo {fonte.get('fonte')!r} inesperado"
            )
        if not str(fonte.get("url") or "").startswith(("http://", "https://")):
            erros.append(f"dados/vod.json: fonte {sid} sem URL oficial")
        if not isinstance(fonte.get("verificacao_streams"), dict):
            erros.append(f"dados/vod.json: fonte {sid} sem verificacao_streams")
        caminho_f = VOD_DIR / arq_f
        arquivos_esperados.add(caminho_f.resolve())
        erros_f, entradas_f = _validar_vod_arquivo(caminho_f, 1, fonte_esperada=sid)
        erros += erros_f
        if caminho_f.is_file():
            filmes_f, episodios_f, conteudos_f = _conferir_stats_vod(
                f"dados/vod.json: fonte {sid}", fonte, entradas_f, caminho_f, erros
            )
            soma_fontes["entradas"] += len(entradas_f)
            soma_fontes["filmes"] += filmes_f
            soma_fontes["episodios"] += episodios_f
            soma_fontes["conteudos"] += conteudos_f
        urls_por_fonte[sid] = {e.url.strip() for e in entradas_f}
        entradas_por_fonte[sid] = entradas_f
        conteudos_por_fonte[sid] = len({
            _chave_conteudo_vod(e.get("tvg-id") or "") for e in entradas_f
        })

    faltando_fontes = sorted(set(VOD_FONTES) - ids_vistos)
    if faltando_fontes:
        erros.append(f"dados/vod.json: fontes ausentes ({', '.join(faltando_fontes)})")

    # 2) Lista completa unificada.
    arq_completa = str(completa.get("arquivo") or "")
    caminho_completa = VOD_DIR / arq_completa if arq_completa else VOD_DIR / "__ausente__.m3u"
    if arq_completa != VOD_ARQ_COMPLETA:
        erros.append(
            f"dados/vod.json: arquivo da lista completa deveria ser {VOD_ARQ_COMPLETA!r} "
            f"({arq_completa!r})"
        )
    if completa.get("caminho") != f"listas-prontas/vod/{arq_completa}":
        erros.append("dados/vod.json: caminho da lista completa fora do padrão")
    arquivos_esperados.add(caminho_completa.resolve())
    erros_c, entradas_c = _validar_vod_arquivo(caminho_completa, 1)
    erros += erros_c
    urls_completa: set[str] = set()
    if caminho_completa.is_file():
        filmes_c, episodios_c, conteudos_c = _conferir_stats_vod(
            "dados/vod.json: completa", completa, entradas_c, caminho_completa, erros
        )
        resumo.update({
            "entradas": len(entradas_c),
            "filmes": filmes_c,
            "episodios": episodios_c,
            "conteudos": conteudos_c,
            "fontes": len(ids_vistos),
        })
        for chave, valor in (
            ("total_entradas", len(entradas_c)),
            ("total_filmes", filmes_c),
            ("total_episodios", episodios_c),
            ("total_conteudos", conteudos_c),
        ):
            if indice.get(chave) != valor:
                erros.append(
                    f"dados/vod.json: {chave} difere da lista completa "
                    f"({indice.get(chave)!r} != {valor})"
                )
        urls_completa = {e.url.strip() for e in entradas_c}
        if not faltando_fontes:
            for campo in ("entradas", "filmes", "episodios", "conteudos"):
                if soma_fontes[campo] != resumo[campo]:
                    erros.append(
                        f"listas VOD por fonte: soma de {campo} ({soma_fontes[campo]}) "
                        f"difere da lista completa ({resumo[campo]})"
                    )
            uniao_urls: set[str] = set()
            for u in urls_por_fonte.values():
                uniao_urls |= u
            if uniao_urls != urls_completa:
                erros.append(
                    f"lista VOD completa difere da união das fontes "
                    f"({len(urls_completa)} vs {len(uniao_urls)} URLs)"
                )
            if sum(len(u) for u in urls_por_fonte.values()) != len(uniao_urls):
                erros.append("listas VOD por fonte têm URL repetida entre fontes")
            if sum(conteudos_por_fonte.values()) != conteudos_c:
                erros.append("conteúdos das fontes não somam os conteúdos da lista completa")

    # 3) Categorias unificadas (partição da lista completa).
    slugs: set[str] = set()
    urls_cat_todas: set[str] = set()
    soma_cat = {"entradas": 0, "filmes": 0, "episodios": 0, "conteudos": 0}
    total_subcategorias = 0
    nome_para_slug_genero = {nome: gen for gen, nome in VOD_GENEROS.items()}
    for cat in categorias:
        if not isinstance(cat, dict):
            erros.append("dados/vod.json: categoria inválida")
            continue
        slug = str(cat.get("slug") or "")
        nome = str(cat.get("nome") or "")
        arq = str(cat.get("arquivo") or "")
        if slug not in VOD_CATEGORIAS:
            erros.append(f"dados/vod.json: categoria desconhecida ({slug!r})")
            continue
        if slug in slugs:
            erros.append(f"dados/vod.json: slug de categoria repetido ({slug})")
        slugs.add(slug)
        cfg_cat = VOD_CATEGORIAS[slug]
        if arq != cfg_cat["arquivo"]:
            erros.append(
                f"dados/vod.json: categoria {slug} arquivo={arq!r}, esperado {cfg_cat['arquivo']!r}"
            )
        if nome != cfg_cat["nome"]:
            erros.append(f"dados/vod.json: categoria {slug} com nome inesperado ({nome!r})")
        caminho_cat = VOD_CATEGORIA / arq
        arquivos_esperados.add(caminho_cat.resolve())
        if cat.get("caminho") != f"listas-prontas/vod/por-categoria/{arq}":
            erros.append(f"dados/vod.json: caminho da categoria {slug} fora do padrão")
        erros_cat, entradas_cat = _validar_vod_arquivo(caminho_cat, 0)
        erros += erros_cat
        if not caminho_cat.is_file():
            continue
        grupos_cat = VOD_GRUPOS_POR_SLUG[slug]
        contagem: Counter[str] = Counter()
        for e in entradas_cat:
            if (e.get("group-title") or "") not in grupos_cat:
                erros.append(
                    f"{arq}: group-title {e.get('group-title')!r} não pertence à categoria "
                    f"{slug} em {e.name!r}"
                )
            url = e.url.strip()
            if url in urls_cat_todas:
                erros.append(f"{arq}: URL repetida entre categorias ({url[:80]})")
            urls_cat_todas.add(url)
            mm = GENERO_MIDIA.match(e.get("tvg-id") or "")
            if mm:
                contagem[mm.group(1)] += 1
        filmes_cat, episodios_cat, conteudos_cat = _conferir_stats_vod(
            f"dados/vod.json: categoria {slug}", cat, entradas_cat, caminho_cat, erros
        )
        soma_cat["entradas"] += len(entradas_cat)
        soma_cat["filmes"] += filmes_cat
        soma_cat["episodios"] += episodios_cat
        soma_cat["conteudos"] += conteudos_cat
        por_fonte = cat.get("por_fonte")
        if not isinstance(por_fonte, list):
            erros.append(f"{arq}: categoria sem por_fonte")
        else:
            declarado: dict[str, int] = {}
            for p in por_fonte:
                if not isinstance(p, dict) or p.get("id") not in VOD_FONTES:
                    erros.append(f"{arq}: por_fonte inválido")
                    continue
                pid = str(p["id"])
                if pid in declarado:
                    erros.append(f"{arq}: por_fonte repetido ({pid})")
                declarado[pid] = p.get("entradas")
            if declarado != dict(contagem):
                erros.append(
                    f"{arq}: por_fonte difere do arquivo "
                    f"({declarado} != {dict(contagem)})"
                )

        # 3.1) Subcategorias por gênero (dentro de Filmes e Séries).
        urls_esta_cat = {e.url.strip() for e in entradas_cat}
        esperado_por_genero: dict[str, set[str]] = {}
        for e in entradas_cat:
            nomes_gen = [x.strip() for x in (e.get("genero") or "").split(",") if x.strip()]
            for nome_gen in nomes_gen:
                gen_slug = nome_para_slug_genero.get(nome_gen)
                if gen_slug is None:
                    erros.append(
                        f"{arq}: atributo genero com valor desconhecido ({nome_gen!r}) em {e.name!r}"
                    )
                    continue
                esperado_por_genero.setdefault(gen_slug, set()).add(e.url.strip())
        subcats = cat.get("subcategorias")
        if slug in VOD_CATEGORIAS_COM_SUBCATEGORIAS:
            if not isinstance(subcats, list):
                erros.append(f"dados/vod.json: categoria {slug} sem lista 'subcategorias'")
                subcats = []
            gens_vistos: set[str] = set()
            for sub in subcats:
                if not isinstance(sub, dict):
                    erros.append(f"dados/vod.json: subcategoria inválida em {slug}")
                    continue
                gen_slug = str(sub.get("slug") or "")
                gen_nome = str(sub.get("nome") or "")
                gen_arq = str(sub.get("arquivo") or "")
                if gen_slug not in VOD_GENEROS:
                    erros.append(f"dados/vod.json: subcategoria desconhecida em {slug} ({gen_slug!r})")
                    continue
                if gen_slug in gens_vistos:
                    erros.append(f"dados/vod.json: subcategoria repetida em {slug} ({gen_slug})")
                gens_vistos.add(gen_slug)
                if gen_nome != VOD_GENEROS[gen_slug]:
                    erros.append(
                        f"dados/vod.json: subcategoria {slug}/{gen_slug} com nome inesperado "
                        f"({gen_nome!r})"
                    )
                if sub.get("categoria") != slug:
                    erros.append(
                        f"dados/vod.json: subcategoria {slug}/{gen_slug} com categoria "
                        f"inesperada ({sub.get('categoria')!r})"
                    )
                arq_esperado_sub = f"{gen_slug}.m3u"
                if gen_arq != arq_esperado_sub:
                    erros.append(
                        f"dados/vod.json: subcategoria {slug}/{gen_slug} arquivo={gen_arq!r}, "
                        f"esperado {arq_esperado_sub!r}"
                    )
                caminho_sub = VOD_CATEGORIA / slug / gen_arq
                arquivos_esperados.add(caminho_sub.resolve())
                caminho_esperado_sub = f"listas-prontas/vod/por-categoria/{slug}/{gen_arq}"
                if sub.get("caminho") != caminho_esperado_sub:
                    erros.append(
                        f"dados/vod.json: caminho da subcategoria {slug}/{gen_slug} fora do padrão"
                    )
                erros_sub, entradas_sub = _validar_vod_arquivo(caminho_sub, 0)
                erros += erros_sub
                if not caminho_sub.is_file():
                    continue
                contagem_sub: Counter[str] = Counter()
                grupo_esperado_sub = f"{VOD_PREFIXO_GRUPO[slug]} - {gen_nome}"
                for e_sub in entradas_sub:
                    if (e_sub.get("group-title") or "") != grupo_esperado_sub:
                        erros.append(
                            f"{gen_arq}: group-title deveria ser {grupo_esperado_sub!r} "
                            f"em {e_sub.name!r} (encontrado {e_sub.get('group-title')!r})"
                        )
                    if e_sub.url.strip() not in urls_esta_cat:
                        erros.append(
                            f"{gen_arq}: URL fora da categoria {slug} em {e_sub.name!r}"
                        )
                    mm_sub = GENERO_MIDIA.match(e_sub.get("tvg-id") or "")
                    if mm_sub:
                        contagem_sub[mm_sub.group(1)] += 1
                _conferir_stats_vod(
                    f"dados/vod.json: subcategoria {slug}/{gen_slug}",
                    sub, entradas_sub, caminho_sub, erros,
                )
                urls_sub = {e_sub.url.strip() for e_sub in entradas_sub}
                if urls_sub != esperado_por_genero.get(gen_slug, set()):
                    erros.append(
                        f"{gen_arq}: conteúdo não corresponde ao gênero {gen_nome!r} "
                        f"({len(urls_sub)} vs {len(esperado_por_genero.get(gen_slug, set()))} URLs)"
                    )
                por_fonte_sub = sub.get("por_fonte")
                if not isinstance(por_fonte_sub, list):
                    erros.append(f"{gen_arq}: subcategoria sem por_fonte")
                else:
                    declarado_sub: dict[str, int] = {}
                    for p in por_fonte_sub:
                        if not isinstance(p, dict) or p.get("id") not in VOD_FONTES:
                            erros.append(f"{gen_arq}: por_fonte inválido")
                            continue
                        pid = str(p["id"])
                        if pid in declarado_sub:
                            erros.append(f"{gen_arq}: por_fonte repetido ({pid})")
                        declarado_sub[pid] = p.get("entradas")
                    if declarado_sub != dict(contagem_sub):
                        erros.append(
                            f"{gen_arq}: por_fonte difere do arquivo "
                            f"({declarado_sub} != {dict(contagem_sub)})"
                        )
                total_subcategorias += 1
            esperados_gens = {g for g, urls_g in esperado_por_genero.items() if urls_g}
            if gens_vistos != esperados_gens:
                erros.append(
                    f"dados/vod.json: subcategorias de {slug} deveriam ser "
                    f"{sorted(esperados_gens)}; encontradas {sorted(gens_vistos)}"
                )
        elif subcats:
            erros.append(f"dados/vod.json: categoria {slug} não deveria ter subcategorias")
    if slugs != set(VOD_CATEGORIAS):
        erros.append(
            f"dados/vod.json: categorias VOD deveriam ser {sorted(VOD_CATEGORIAS)}; "
            f"encontradas {sorted(slugs)}"
        )
    if categorias and caminho_completa.is_file():
        for campo in ("entradas", "filmes", "episodios", "conteudos"):
            if indice.get("total_" + campo) != soma_cat[campo]:
                erros.append(
                    f"dados/vod.json: soma das categorias difere de total_{campo} "
                    f"({soma_cat[campo]} != {indice.get('total_' + campo)!r})"
                )
        if urls_cat_todas != urls_completa:
            faltando = urls_completa - urls_cat_todas
            sobrando = urls_cat_todas - urls_completa
            if faltando:
                erros.append(
                    f"listas VOD por categoria: {len(faltando)} URL(s) da completa fora das categorias"
                )
            if sobrando:
                erros.append(
                    f"listas VOD por categoria: {len(sobrando)} URL(s) fora da completa"
                )
        resumo["categorias"] = len(categorias)
        resumo["subcategorias"] = total_subcategorias

    # 4) Categorias próprias da TV Brasil Play (compatibilidade).
    ebc = next(
        (f for f in fontes if isinstance(f, dict) and f.get("id") == "ebc"), None
    )
    if ebc is not None:
        ebc_cats = ebc.get("categorias") or []
        if not isinstance(ebc_cats, list):
            erros.append("dados/vod.json: fontes.ebc.categorias inválida")
            ebc_cats = []
        ebc_slugs: set[str] = set()
        ebc_urls_cat: set[str] = set()
        soma_ebc = {"entradas": 0, "filmes": 0, "episodios": 0, "conteudos": 0}
        for cat in ebc_cats:
            if not isinstance(cat, dict):
                erros.append("dados/vod.json: categoria EBC inválida")
                continue
            slug = str(cat.get("slug") or "")
            arq = str(cat.get("arquivo") or "")
            if slug not in VOD_CATEGORIAS:
                erros.append(f"dados/vod.json: categoria EBC desconhecida ({slug!r})")
                continue
            if slug in ebc_slugs:
                erros.append(f"dados/vod.json: categoria EBC repetida ({slug})")
            ebc_slugs.add(slug)
            cfg_cat = VOD_CATEGORIAS[slug]
            if arq != cfg_cat["ebc"]:
                erros.append(
                    f"dados/vod.json: categoria EBC {slug} arquivo={arq!r}, "
                    f"esperado {cfg_cat['ebc']!r}"
                )
            if cat.get("nome") != cfg_cat["nome"]:
                erros.append(f"dados/vod.json: categoria EBC {slug} com nome inesperado")
            caminho_cat = VOD_CATEGORIA / arq
            arquivos_esperados.add(caminho_cat.resolve())
            if cat.get("caminho") != f"listas-prontas/vod/por-categoria/{arq}":
                erros.append(f"dados/vod.json: caminho da categoria EBC {slug} fora do padrão")
            erros_cat, entradas_cat = _validar_vod_arquivo(caminho_cat, 0, fonte_esperada="ebc")
            erros += erros_cat
            if not caminho_cat.is_file():
                continue
            grupos_cat = VOD_GRUPOS_POR_SLUG[slug]
            for e in entradas_cat:
                if (e.get("group-title") or "") not in grupos_cat:
                    erros.append(
                        f"{arq}: group-title não pertence à categoria {slug} em {e.name!r}"
                    )
                url = e.url.strip()
                if url in ebc_urls_cat:
                    erros.append(f"{arq}: URL repetida entre categorias EBC ({url[:80]})")
                ebc_urls_cat.add(url)
            filmes_cat, episodios_cat, conteudos_cat = _conferir_stats_vod(
                f"dados/vod.json: categoria EBC {slug}", cat, entradas_cat, caminho_cat, erros
            )
            soma_ebc["entradas"] += len(entradas_cat)
            soma_ebc["filmes"] += filmes_cat
            soma_ebc["episodios"] += episodios_cat
            soma_ebc["conteudos"] += conteudos_cat
        if ebc_slugs != set(VOD_CATEGORIAS):
            erros.append(f"dados/vod.json: categorias EBC incompletas ({sorted(ebc_slugs)})")
        if "ebc" in urls_por_fonte:
            if ebc_urls_cat != urls_por_fonte["ebc"]:
                erros.append(
                    "listas VOD por categoria da EBC não cobrem exatamente a lista completa da EBC"
                )
            for campo in ("entradas", "filmes", "episodios", "conteudos"):
                if soma_ebc[campo] != ebc.get(campo):
                    erros.append(
                        f"categorias EBC: soma de {campo} difere da fonte ebc "
                        f"({soma_ebc[campo]} != {ebc.get(campo)!r})"
                    )

    # 5) Arquivos no disco sem registro no índice.
    if VOD_DIR.is_dir():
        no_disco = {p.resolve() for p in VOD_DIR.rglob("*.m3u")}
        for p in sorted(no_disco - arquivos_esperados):
            erros.append(f"{p.relative_to(ROOT)}: lista VOD sem registro no índice")
        for p in sorted(arquivos_esperados - no_disco):
            erros.append(f"{p.relative_to(ROOT)}: lista VOD do índice ausente no disco")
    else:
        erros.append("listas-prontas/vod/ não existe")

    # 6) listas.json: campo vod com URLs raw/página e fontes.
    urls_site: list[str] = []
    try:
        dados_site = json.loads((ROOT / "listas.json").read_text(encoding="utf-8"))
        vod_site = dados_site.get("vod")
        if not isinstance(vod_site, dict) or not vod_site.get("completa") or not vod_site.get("categorias"):
            erros.append("listas.json: campo vod ausente/vazio")
        else:
            comp_site = vod_site.get("completa") or {}
            cats_site = vod_site.get("categorias") or []
            if vod_site.get("total_entradas") != indice.get("total_entradas"):
                erros.append("listas.json: vod.total_entradas difere de dados/vod.json")
            if len(cats_site) != len(categorias):
                erros.append("listas.json: quantidade de categorias VOD difere de dados/vod.json")
            url_comp = str(comp_site.get("url_raw") or "")
            if not url_comp or not url_comp.endswith("/" + str(completa.get("caminho") or "")):
                erros.append("listas.json: vod.completa.url_raw ausente/fora do padrão")
            else:
                urls_site.append(url_comp)
            for cat_site, cat_idx in zip(cats_site, categorias):
                if not isinstance(cat_site, dict) or not isinstance(cat_idx, dict):
                    continue
                if cat_site.get("slug") != cat_idx.get("slug") or cat_site.get("arquivo") != cat_idx.get("arquivo"):
                    erros.append("listas.json: categoria VOD diverge de dados/vod.json")
                url_cat = str(cat_site.get("url_raw") or "")
                if not url_cat or not url_cat.endswith("/" + str(cat_idx.get("caminho") or "")):
                    erros.append(f"listas.json: URL raw ausente/fora do padrão em {cat_idx.get('slug')}")
                else:
                    urls_site.append(url_cat)
                subs_idx = [sub for sub in (cat_idx.get("subcategorias") or []) if isinstance(sub, dict)]
                subs_site = [sub for sub in (cat_site.get("subcategorias") or []) if isinstance(sub, dict)]
                if len(subs_site) != len(subs_idx):
                    erros.append(
                        f"listas.json: quantidade de subcategorias de {cat_idx.get('slug')} "
                        "difere de dados/vod.json"
                    )
                for sub_idx in subs_idx:
                    sub_site = next(
                        (x for x in subs_site if x.get("slug") == sub_idx.get("slug")),
                        None,
                    )
                    if not sub_site:
                        erros.append(
                            f"listas.json: subcategoria {sub_idx.get('slug')} de "
                            f"{cat_idx.get('slug')} ausente"
                        )
                        continue
                    if sub_site.get("arquivo") != sub_idx.get("arquivo"):
                        erros.append(
                            f"listas.json: subcategoria {sub_idx.get('slug')} diverge de dados/vod.json"
                        )
                    url_sub = str(sub_site.get("url_raw") or "")
                    if not url_sub or not url_sub.endswith("/" + str(sub_idx.get("caminho") or "")):
                        erros.append(
                            f"listas.json: URL raw de subcategoria {sub_idx.get('slug')} "
                            "ausente/fora do padrão"
                        )
                    else:
                        urls_site.append(url_sub)
            fontes_site = vod_site.get("fontes") or []
            ids_site = {
                f.get("id") for f in fontes_site if isinstance(f, dict)
            }
            if ids_site != set(VOD_FONTES):
                erros.append(
                    f"listas.json: vod.fontes incompleto ({sorted(str(x) for x in ids_site)})"
                )
            for f_idx in fontes:
                if not isinstance(f_idx, dict):
                    continue
                sid = f_idx.get("id")
                f_site = next(
                    (x for x in fontes_site if isinstance(x, dict) and x.get("id") == sid),
                    None,
                )
                if not f_site:
                    erros.append(f"listas.json: fonte VOD {sid} ausente em vod.fontes")
                    continue
                url_f = str(f_site.get("url_raw") or "")
                if not url_f or not url_f.endswith("/" + str(f_idx.get("caminho") or "")):
                    erros.append(f"listas.json: url_raw da fonte VOD {sid} ausente/fora do padrão")
                else:
                    urls_site.append(url_f)
                for cat_idx in f_idx.get("categorias") or []:
                    c_site = next(
                        (
                            x for x in (f_site.get("categorias") or [])
                            if isinstance(x, dict) and x.get("slug") == cat_idx.get("slug")
                        ),
                        None,
                    )
                    if not c_site:
                        erros.append(
                            f"listas.json: categoria EBC {cat_idx.get('slug')} ausente na fonte ebc"
                        )
                        continue
                    url_c = str(c_site.get("url_raw") or "")
                    if not url_c or not url_c.endswith("/" + str(cat_idx.get("caminho") or "")):
                        erros.append(
                            f"listas.json: url_raw da categoria EBC {cat_idx.get('slug')} "
                            "ausente/fora do padrão"
                        )
                    else:
                        urls_site.append(url_c)
    except (OSError, ValueError) as exc:
        erros.append(f"listas.json inválido ao validar VOD: {exc}")

    nomes_fontes = (
        "TV Brasil Play", "Retina Latina", "Internet Archive",
        "Wikimedia Commons", "NASA",
    )
    index = ROOT / "index.html"
    if index.is_file():
        html = index.read_text(encoding="utf-8")
        if 'id="vod"' not in html:
            erros.append("index.html: seção VOD (id=\"vod\") ausente")
        for nome in nomes_fontes:
            if nome not in html:
                erros.append(f"index.html: sem menção à fonte VOD {nome}")
        for url in urls_site:
            if url not in html:
                erros.append(f"index.html: link VOD ausente ({url.rsplit('/', 1)[-1]})")
    else:
        erros.append("index.html não existe")
    readme = ROOT / "README.md"
    if readme.is_file():
        texto = readme.read_text(encoding="utf-8")
        for trecho in (
            "<!-- VOD:INICIO -->", "<!-- VOD:FIM -->", "TV Brasil Play",
            "atualizar_vod.py", *nomes_fontes[1:],
        ):
            if trecho not in texto:
                erros.append(f"README.md: bloco VOD sem {trecho!r}")
        for url in urls_site:
            if url not in texto:
                erros.append(f"README.md: link VOD ausente ({url.rsplit('/', 1)[-1]})")
    else:
        erros.append("README.md não existe")
    return erros, resumo


def _validar_blocos_br(rotulo: str, entradas: list, erros: list[str],
                       apenas_radios: bool = False) -> None:
    """Confere grupos contíguos/ordenados e tipo (TV/rádio) coerente com o group-title."""
    ordem = GRUPOS_RADIO_BR if apenas_radios else ORDEM_GRUPOS_BR
    indice = {g: i for i, g in enumerate(ordem)}
    vistos: set[str] = set()
    anterior = -1
    ultimo = None
    for e in entradas:
        grupo = e.get("group-title") or ""
        if grupo not in indice:
            erros.append(f"{rotulo}: group-title inesperado em {e.name!r} ({grupo!r})")
            continue
        eh_radio = e.get("tipo") == "radio"
        if eh_radio != (grupo in GRUPOS_RADIO_BR_SET):
            erros.append(
                f"{rotulo}: tipo incompatível com group-title {grupo!r} em {e.name!r}"
            )
        idx = indice[grupo]
        if grupo != ultimo:
            if grupo in vistos:
                erros.append(f"{rotulo}: group-title {grupo!r} aparece em mais de um bloco")
            vistos.add(grupo)
            if idx < anterior:
                erros.append(f"{rotulo}: group-title {grupo!r} fora da ordem esperada")
            anterior = idx
            ultimo = grupo


def validar_organizacao_br() -> list[str]:
    """Valida a organização por categoria da Lista Completa e das rádios."""
    erros: list[str] = []
    completa = LISTAS / "Brasil-PT-BR-Completa.m3u"
    radios_completa: list = []
    if completa.is_file():
        entradas = m.parse_m3u_file(completa)
        _validar_blocos_br(completa.name, entradas, erros)
        radios_completa = [e for e in entradas if e.get("tipo") == "radio"]

    def chave(e) -> tuple[str, str, str]:
        return (e.name, e.get("group-title") or "", m.url_dedup_key(e.url))

    radios = LISTAS / "Radios-PT-BR.m3u"
    if radios.is_file():
        entradas_r = m.parse_m3u_file(radios)
        _validar_blocos_br(radios.name, entradas_r, erros, apenas_radios=True)
        if radios_completa and [chave(e) for e in entradas_r] != [chave(e) for e in radios_completa]:
            erros.append("Radios-PT-BR.m3u diverge do bloco de rádios da Lista Completa")
    cat_radios = POR_CATEGORIA / "Brasil-PT-BR-Completa-radios.m3u"
    if cat_radios.is_file() and radios_completa:
        entradas_c = m.parse_m3u_file(cat_radios)
        _validar_blocos_br(cat_radios.name, entradas_c, erros, apenas_radios=True)
        if [chave(e) for e in entradas_c] != [chave(e) for e in radios_completa]:
            erros.append(
                "por-categoria/Brasil-PT-BR-Completa-radios.m3u diverge do bloco de rádios "
                "da Lista Completa"
            )
    return erros


def main() -> int:
    erros: list[str] = []

    for nome, minimo in MINIMOS.items():
        caminho = LISTAS / nome
        if nome in PRINCIPAIS_TV:
            # A Lista Completa é o link principal e precisa ter o EPG embutido no cabeçalho.
            erros += validar_par(caminho, COM_EPG / nome, minimo,
                                 epg_no_padrao=(nome == "Brasil-PT-BR-Completa.m3u"))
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
        erros.append("listas-prontas/sem-epg/ é estrutura antiga e não deve existir (use listas-prontas/com-epg/)")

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
            if item.get("arquivo") == "Brasil-PT-BR-Completa.m3u":
                if not item.get("tem_epg_embutido"):
                    erros.append("listas.json: Brasil-PT-BR-Completa.m3u sem tem_epg_embutido=true")
                if not item.get("url_raw", "").endswith("/listas-prontas/Brasil-PT-BR-Completa.m3u"):
                    erros.append("listas.json: link principal da Lista Completa deveria apontar para listas-prontas/Brasil-PT-BR-Completa.m3u")
        intl = dados.get("listas_internacionais")
        if not intl or not intl.get("idiomas"):
            erros.append("listas.json: campo listas_internacionais ausente/vazio")
        else:
            faltando_url = 0
            for lang in intl.get("idiomas", []):
                for pais in lang.get("paises", []):
                    if not pais.get("url_raw"):
                        faltando_url += 1
            if faltando_url:
                erros.append(f"listas.json: {faltando_url} listas internacionais sem url_raw")
            for campo in ("url_zip_pagina", "url_zip_raw", "url_todas_raw"):
                if not intl.get(campo):
                    erros.append(f"listas.json: listas_internacionais sem {campo}")
            for lang in intl.get("idiomas", []):
                if not lang.get("url_completo_raw"):
                    erros.append(f"listas.json: idioma {lang.get('nome')} sem url_completo_raw")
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
        if "Outras línguas" not in html or 'id="internacional"' not in html:
            erros.append("index.html não tem a seção de outras línguas")
        for trecho in ("Baixar tudo (.zip)", "downloads/internacional-completo.zip",
                       "todas-as-linguas.m3u", "Baixar M3U do idioma"):
            if trecho not in html:
                erros.append(f"index.html não contém o atalho de download: {trecho}")

    erros += validar_organizacao_br()

    erros_intl, n_intl_listas, n_intl_canais = validar_internacional()
    erros += erros_intl

    erros_vod, resumo_vod = validar_vod()
    erros += erros_vod

    if erros:
        print("VALIDAÇÃO FALHOU:")
        for e in erros[:50]:
            print(f"  - {e}")
        if len(erros) > 50:
            print(f"  ... e mais {len(erros) - 50} erro(s)")
        return 1
    total = sum(len(m.parse_m3u_file(LISTAS / n)) for n in MINIMOS)
    print(f"OK: validação passou ({len(MINIMOS)} listas principais, {len(categorias)} categorias, {total} entradas principais; Lista Completa com EPG embutido, demais padrão sem EPG + com-epg conferem)")
    print(f"OK: área internacional validada ({n_intl_listas} listas, {n_intl_canais} canais; sem EPG, classificadas por idioma/país/tipo)")
    print(
        f"OK: VOD validado ({resumo_vod['entradas']} entradas, {resumo_vod['filmes']} filmes + "
        f"{resumo_vod['episodios']} episódios, {resumo_vod['fontes']} fontes, "
        f"{resumo_vod['categorias']} categorias, {resumo_vod['conteudos']} conteúdos; "
        "sem EPG e links no site/README/listas.json)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
