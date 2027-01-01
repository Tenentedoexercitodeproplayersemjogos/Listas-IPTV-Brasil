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
RE_VOD_URL = re.compile(
    r"^https://videos\.ebc\.com\.br/(geo|play)/[A-Za-z0-9_-]+/hls/master\.m3u8$"
)
RE_VOD_ID_FILME = re.compile(r"^ebc-vod-\d+$")
RE_VOD_ID_SERIE = re.compile(r"^ebc-vod-\d+-s\d{2,3}e\d{2,3}$")
RE_VOD_EPISODIO = re.compile(r"S\d{2,3}E\d{1,3}")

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
            erros += validar_lista(caminho, 1, proibir_epg=True)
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
            erros += validar_lista(caminho_completo, 1, proibir_epg=True)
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
        erros += validar_lista(todas, 1, proibir_epg=True)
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


def _validar_vod_arquivo(caminho: Path, minimo: int = 0) -> tuple[list[str], list]:
    """Valida uma lista VOD da TV Brasil Play (M3U puro, movie/series, group-title)."""
    erros = validar_lista(caminho, minimo, proibir_epg=True)
    if not caminho.is_file():
        return erros, []
    entradas = m.parse_m3u_file(caminho)
    ids: Counter[str] = Counter()
    for e in entradas:
        nome = e.name.strip()
        tvg_id = e.get("tvg-id")
        tvg_type = e.get("tvg-type")
        ids[tvg_id] += 1
        if tvg_type not in ("movie", "series"):
            erros.append(f"{caminho.name}: tvg-type inválido/ausente em {nome!r} ({tvg_type!r})")
        elif tvg_type == "movie":
            if not RE_VOD_ID_FILME.match(tvg_id):
                erros.append(f"{caminho.name}: tvg-id de filme fora do padrão em {nome!r} ({tvg_id!r})")
        else:
            if not RE_VOD_ID_SERIE.match(tvg_id):
                erros.append(f"{caminho.name}: tvg-id de série fora do padrão em {nome!r} ({tvg_id!r})")
            if not RE_VOD_EPISODIO.search(nome):
                erros.append(f"{caminho.name}: série sem padrão SxxEyy no nome: {nome!r}")
        grupo = e.get("group-title") or ""
        grupo_norm = m.strip_accents(grupo).lower()
        if not RE_VOD_GROUP_TOKEN.search(grupo_norm):
            erros.append(f"{caminho.name}: group-title sem token de VOD reconhecido ({grupo!r})")
        for proibido in VOD_GROUP_PROIBIDOS:
            if proibido in grupo_norm:
                erros.append(f"{caminho.name}: group-title contém termo proibido {proibido!r} ({grupo!r})")
                break
        if not RE_VOD_URL.match(e.url.strip()):
            erros.append(f"{caminho.name}: URL de stream fora do padrão EBC em {nome!r} ({e.url[:80]})")
        for campo, esperado in (
            ("tvg-language", "Portuguese"),
            ("tvg-country", "BR"),
        ):
            if e.get(campo) != esperado:
                erros.append(f"{caminho.name}: {campo} diferente de {esperado!r} em {nome!r}")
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
    """Valida as listas VOD, o índice dados/vod.json, o site e o README."""
    erros: list[str] = []
    resumo = {"entradas": 0, "filmes": 0, "episodios": 0, "categorias": 0, "conteudos": 0}
    if not INDICE_VOD.is_file():
        return ["dados/vod.json não existe"], resumo
    try:
        indice = json.loads(INDICE_VOD.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return [f"dados/vod.json inválido: {exc}"], resumo
    if not isinstance(indice, dict):
        return ["dados/vod.json: raiz deveria ser um objeto"], resumo

    for campo in ("fonte", "fonte_url", "total_entradas", "total_filmes",
                  "total_episodios", "total_conteudos", "completa", "categorias"):
        if campo not in indice:
            erros.append(f"dados/vod.json: campo {campo!r} ausente")
    completa = indice.get("completa") or {}
    categorias = indice.get("categorias") or []
    if not isinstance(completa, dict):
        erros.append("dados/vod.json: completa inválida")
        completa = {}
    if not isinstance(categorias, list) or not categorias:
        erros.append("dados/vod.json: nenhuma categoria")
        categorias = []

    arq_completa = str(completa.get("arquivo") or "")
    caminho_completa = VOD_DIR / arq_completa if arq_completa else VOD_DIR / "__ausente__.m3u"
    if not arq_completa.endswith(".m3u") or Path(arq_completa).name != arq_completa:
        erros.append(f"dados/vod.json: arquivo da lista completa inválido ({arq_completa!r})")
    if completa.get("caminho") != f"listas-prontas/vod/{arq_completa}":
        erros.append("dados/vod.json: caminho da lista completa fora do padrão")
    erros_c, entradas_c = _validar_vod_arquivo(caminho_completa, 1)
    erros += erros_c
    if caminho_completa.is_file():
        filmes_c = sum(1 for e in entradas_c if e.get("tvg-type") == "movie")
        series_c = sum(1 for e in entradas_c if e.get("tvg-type") == "series")
        ids_c = set()
        for e in entradas_c:
            mm = re.match(r"^ebc-vod-(\d+)", e.get("tvg-id"))
            if mm:
                ids_c.add(mm.group(1))
        if completa.get("entradas") != len(entradas_c):
            erros.append(f"dados/vod.json: completa.entradas={completa.get('entradas')} difere do arquivo ({len(entradas_c)})")
        if completa.get("filmes") != filmes_c:
            erros.append("dados/vod.json: completa.filmes difere do arquivo")
        if completa.get("episodios") != series_c:
            erros.append("dados/vod.json: completa.episodios difere do arquivo")
        if completa.get("conteudos") != len(ids_c):
            erros.append("dados/vod.json: completa.conteudos difere do arquivo")
        if completa.get("bytes") != caminho_completa.stat().st_size:
            erros.append("dados/vod.json: completa.bytes difere do arquivo")
        resumo.update({
            "entradas": len(entradas_c),
            "filmes": filmes_c,
            "episodios": series_c,
            "conteudos": len(ids_c),
        })
        if indice.get("total_entradas") != len(entradas_c):
            erros.append("dados/vod.json: total_entradas difere da lista completa")
        if indice.get("total_filmes") != filmes_c:
            erros.append("dados/vod.json: total_filmes difere da lista completa")
        if indice.get("total_episodios") != series_c:
            erros.append("dados/vod.json: total_episodios difere da lista completa")
        if indice.get("total_conteudos") != len(ids_c):
            erros.append("dados/vod.json: total_conteudos difere da lista completa")
    urls_completa = {e.url.strip() for e in entradas_c}

    slugs: set[str] = set()
    arquivos_cat: set[str] = set()
    urls_cat: set[str] = set()
    soma_entradas = soma_filmes = soma_episodios = soma_conteudos = 0
    arquivos_esperados: set[Path] = set()
    if arq_completa.endswith(".m3u"):
        arquivos_esperados.add((VOD_DIR / arq_completa).resolve())
    for cat in categorias:
        if not isinstance(cat, dict):
            erros.append("dados/vod.json: categoria inválida")
            continue
        slug = str(cat.get("slug") or "")
        nome = str(cat.get("nome") or "")
        arq = str(cat.get("arquivo") or "")
        if not slug or not nome or not arq.endswith(".m3u") or Path(arq).name != arq:
            erros.append(f"dados/vod.json: categoria com slug/nome/arquivo inválido ({slug!r}, {nome!r}, {arq!r})")
            continue
        if slug in slugs:
            erros.append(f"dados/vod.json: slug de categoria repetido ({slug})")
        slugs.add(slug)
        if arq in arquivos_cat:
            erros.append(f"dados/vod.json: arquivo de categoria repetido ({arq})")
        arquivos_cat.add(arq)
        caminho_cat = VOD_CATEGORIA / arq
        arquivos_esperados.add(caminho_cat.resolve())
        if cat.get("caminho") != f"listas-prontas/vod/por-categoria/{arq}":
            erros.append(f"dados/vod.json: caminho da categoria {slug} fora do padrão")
        erros_cat, entradas_cat = _validar_vod_arquivo(caminho_cat, 0)
        erros += erros_cat
        if not caminho_cat.is_file():
            continue
        filmes_cat = sum(1 for e in entradas_cat if e.get("tvg-type") == "movie")
        series_cat = sum(1 for e in entradas_cat if e.get("tvg-type") == "series")
        ids_cat = set()
        for e in entradas_cat:
            mm = re.match(r"^ebc-vod-(\d+)", e.get("tvg-id"))
            if mm:
                ids_cat.add(mm.group(1))
            url = e.url.strip()
            if url in urls_cat:
                erros.append(f"{arq}: URL repetida entre categorias ({url[:80]})")
            urls_cat.add(url)
            if urls_completa and url not in urls_completa:
                erros.append(f"{arq}: entrada ausente na lista completa ({e.name!r})")
        if cat.get("entradas") != len(entradas_cat):
            erros.append(f"{arq}: índice diz {cat.get('entradas')} entradas, arquivo tem {len(entradas_cat)}")
        if cat.get("filmes") != filmes_cat:
            erros.append(f"{arq}: filmes divergem do índice")
        if cat.get("episodios") != series_cat:
            erros.append(f"{arq}: episódios divergem do índice")
        if cat.get("conteudos") != len(ids_cat):
            erros.append(f"{arq}: conteúdos divergem do índice")
        if cat.get("bytes") != caminho_cat.stat().st_size:
            erros.append(f"{arq}: bytes divergem do índice")
        soma_entradas += len(entradas_cat)
        soma_filmes += filmes_cat
        soma_episodios += series_cat
        soma_conteudos += len(ids_cat)

    if categorias:
        if indice.get("total_entradas") != soma_entradas:
            erros.append("dados/vod.json: soma das categorias difere de total_entradas")
        if indice.get("total_filmes") != soma_filmes:
            erros.append("dados/vod.json: soma das categorias difere de total_filmes")
        if indice.get("total_episodios") != soma_episodios:
            erros.append("dados/vod.json: soma das categorias difere de total_episodios")
        if indice.get("total_conteudos") != soma_conteudos:
            erros.append("dados/vod.json: soma das categorias difere de total_conteudos")
        resumo["categorias"] = len(categorias)
    if urls_completa and urls_cat != urls_completa:
        faltando = sorted(urls_completa - urls_cat)
        sobrando = sorted(urls_cat - urls_completa)
        if faltando:
            erros.append(f"listas VOD por categoria: {len(faltando)} URL(s) da completa fora das categorias")
        if sobrando:
            erros.append(f"listas VOD por categoria: {len(sobrando)} URL(s) fora da completa")

    if VOD_DIR.is_dir():
        no_disco = {p.resolve() for p in VOD_DIR.rglob("*.m3u")}
        for p in sorted(no_disco - arquivos_esperados):
            erros.append(f"{p.relative_to(ROOT)}: lista VOD sem registro no índice")
        for p in sorted(arquivos_esperados - no_disco):
            erros.append(f"{p.relative_to(ROOT)}: lista VOD do índice ausente no disco")
    else:
        erros.append("listas-prontas/vod/ não existe")

    # listas.json: campo vod com URLs raw/página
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
    except (OSError, ValueError) as exc:
        erros.append(f"listas.json inválido ao validar VOD: {exc}")

    index = ROOT / "index.html"
    if index.is_file():
        html = index.read_text(encoding="utf-8")
        if 'id="vod"' not in html:
            erros.append("index.html: seção VOD (id=\"vod\") ausente")
        if "TV Brasil Play" not in html:
            erros.append("index.html: sem menção à fonte TV Brasil Play")
        for url in urls_site:
            if url not in html:
                erros.append(f"index.html: link VOD ausente ({url.rsplit('/', 1)[-1]})")
    else:
        erros.append("index.html não existe")
    readme = ROOT / "README.md"
    if readme.is_file():
        texto = readme.read_text(encoding="utf-8")
        for trecho in ("<!-- VOD:INICIO -->", "<!-- VOD:FIM -->", "TV Brasil Play", "atualizar_vod.py"):
            if trecho not in texto:
                erros.append(f"README.md: bloco VOD sem {trecho!r}")
        for url in urls_site:
            if url not in texto:
                erros.append(f"README.md: link VOD ausente ({url.rsplit('/', 1)[-1]})")
    else:
        erros.append("README.md não existe")
    return erros, resumo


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
        f"{resumo_vod['episodios']} episódios, {resumo_vod['categorias']} categorias, "
        f"{resumo_vod['conteudos']} conteúdos; sem EPG e links no site/README/listas.json)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
