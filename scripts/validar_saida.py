#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Valida as listas geradas antes de commitar/publicar.

Estrutura validada:
- Padrão (raiz de listas-prontas/ e por-categoria/): #EXTM3U sem EPG no cabeçalho.
- com-epg/ (espelhando a raiz e por-categoria/): mesmas entradas, cabeçalho com URL do EPG.
- Radios-PT-BR.m3u: apenas versão padrão (rádios não têm EPG).
- internacional/: área separada de outras línguas, por idioma/país, sem EPG,
  classificada por tipo de fonte (publico ou comunitario).

Uso:
    python3 scripts/validar_saida.py
"""
from __future__ import annotations

import json
import sys
import zipfile
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import m3u_core as m  # noqa: E402
from filtros import BLOCKED_HOSTS  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
LISTAS = ROOT / "listas-prontas"
POR_CATEGORIA = LISTAS / "por-categoria"
COM_EPG = LISTAS / "com-epg"
COM_EPG_CATEGORIA = COM_EPG / "por-categoria"
INTERNACIONAL = LISTAS / "internacional"
INDICE_INTL = ROOT / "dados" / "internacional.json"
PORTAIS = LISTAS / "portais"
CATEGORIAS_PORTAIS = [
    "tv-ao-vivo", "radios", "filmes-e-series", "noticias", "esportes",
    "infantil-e-animacao", "documentarios-e-ciencia", "musica", "religiao",
    "cultura-e-educacao", "variedades-e-entretenimento", "tv-aberta-e-local",
    "links-oficiais",
]
INDICE_PORTAIS = ROOT / "dados" / "portais.json"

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


def validar_par(padrao: Path, com_epg: Path, minimo: int = 1) -> list[str]:
    """Valida a versão padrão (sem EPG) e a com EPG, conferindo que só o cabeçalho muda."""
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


def _validar_entradas_portal(rel: str, entradas: list, portal: dict, tipo_esperado: str | None = None) -> list[str]:
    erros: list[str] = []
    pid = portal.get("id", "")
    for e in entradas:
        tipo = e.get("tipo")
        if tipo not in ("tv", "radio", "portal"):
            erros.append(f"{rel}: tipo inválido/ausente em {e.name} ({tipo})")
        if tipo_esperado and tipo != tipo_esperado:
            erros.append(f"{rel}: tipo {tipo} inesperado em {e.name} (esperado {tipo_esperado})")
        if e.get("portal") != portal.get("nome"):
            erros.append(f"{rel}: portal divergente em {e.name} ({e.get('portal')})")
        if e.get("fonte") != f"portal-{pid}":
            erros.append(f"{rel}: fonte divergente em {e.name} ({e.get('fonte')})")
        if not e.get("group-title"):
            erros.append(f"{rel}: entrada sem group-title ({e.name})")
        if not e.url.lower().startswith(("http://", "https://")):
            erros.append(f"{rel}: URL inválida em {e.name}")
        host = m.url_host(e.url)
        if host in BLOCKED_HOSTS or host.endswith("nxplay.com.br"):
            erros.append(f"{rel}: host bloqueado em {e.name} ({host})")
    return erros


def validar_portais() -> tuple[list[str], int, int]:
    """Valida a área de portais/diretórios usando o índice dados/portais.json."""
    erros: list[str] = []
    if not INDICE_PORTAIS.is_file():
        return (["dados/portais.json não existe"], 0, 0)
    try:
        indice = json.loads(INDICE_PORTAIS.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return ([f"dados/portais.json inválido: {exc}"], 0, 0)

    portais = indice.get("portais") or []
    if len(portais) != 22:
        erros.append(f"dados/portais.json: esperado 22 portais, encontrado {len(portais)}")
    if indice.get("total_portais") != len(portais):
        erros.append("dados/portais.json: total_portais inconsistente")
    vistos: set[Path] = set()
    soma_total = soma_tv = soma_radio = soma_link = 0
    for portal in portais:
        pid = portal.get("id", "")
        rel = portal.get("caminho", "")
        if not pid or not rel:
            erros.append("dados/portais.json: portal sem id/caminho")
            continue
        caminho = ROOT / rel
        if not caminho.is_file():
            erros.append(f"{rel} não existe")
            continue
        vistos.add(caminho.resolve())
        if caminho.parent != PORTAIS / pid:
            erros.append(f"{rel}: fora da pasta do portal {pid}")
        if caminho.name != f"{pid}-completa.m3u":
            erros.append(f"{rel}: nome de arquivo fora do padrão")
        if (portal.get("arquivos") or {}).get("completa") != rel:
            erros.append(f"dados/portais.json: arquivos.completa divergente em {pid}")
        erros += validar_lista(caminho, 1, proibir_epg=True)
        entradas = m.parse_m3u_file(caminho)
        if len(entradas) != portal.get("canais"):
            erros.append(f"{rel}: índice diz {portal.get('canais')} entradas, arquivo tem {len(entradas)}")
        erros += _validar_entradas_portal(rel, entradas, portal)
        tipos = Counter(e.get("tipo") for e in entradas)
        for chave, tipo in (("tv", "tv"), ("radios", "radio"), ("links", "portal")):
            esperado = portal.get(chave, 0)
            if tipos.get(tipo, 0) != esperado:
                erros.append(f"{rel}: contagem de {chave} diverge do índice")
        rel_var = (portal.get("arquivos") or {}).get("tv")
        rel_radio = (portal.get("arquivos") or {}).get("radios")
        rel_link = (portal.get("arquivos") or {}).get("links")
        for chave, rel_arquivo, tipo in (("tv", rel_var, "tv"), ("radios", rel_radio, "radio"), ("links", rel_link, "portal")):
            esperado = portal.get(chave, 0)
            if not rel_arquivo:
                if esperado:
                    erros.append(f"dados/portais.json: {pid} tem {esperado} {chave} mas não lista o arquivo")
                continue
            cv = ROOT / rel_arquivo
            if not cv.is_file():
                erros.append(f"{rel_arquivo} não existe")
                continue
            vistos.add(cv.resolve())
            if cv.name != f"{pid}-{'radios' if chave == 'radios' else chave}.m3u":
                erros.append(f"{rel_arquivo}: nome de arquivo fora do padrão")
            erros += validar_lista(cv, 1, proibir_epg=True)
            ev = m.parse_m3u_file(cv)
            if len(ev) != esperado:
                erros.append(f"{rel_arquivo}: {len(ev)} entradas (índice diz {esperado})")
            erros += _validar_entradas_portal(rel_arquivo, ev, portal, tipo_esperado=tipo)
        soma_total += portal.get("canais", 0)
        soma_tv += portal.get("tv", 0)
        soma_radio += portal.get("radios", 0)
        soma_link += portal.get("links", 0)

    for campo, soma in (("total_entradas", soma_total), ("total_tv", soma_tv),
                        ("total_radios", soma_radio), ("total_links", soma_link)):
        if indice.get(campo) != soma:
            erros.append(f"dados/portais.json: {campo} inconsistente ({indice.get(campo)} != {soma})")

    categorias = indice.get("categorias") or []
    slugs = [c.get("slug") for c in categorias]
    if sorted(slugs) != sorted(CATEGORIAS_PORTAIS):
        erros.append(f"dados/portais.json: categorias divergentes ({slugs})")
    for cat in categorias:
        rel = cat.get("caminho", "")
        if not rel:
            erros.append("dados/portais.json: categoria sem caminho")
            continue
        caminho = ROOT / rel
        if not caminho.is_file():
            erros.append(f"{rel} não existe")
            continue
        vistos.add(caminho.resolve())
        if caminho.parent != PORTAIS / "por-categoria":
            erros.append(f"{rel}: fora de portais/por-categoria")
        if caminho.name != f"portais-{cat.get('slug')}.m3u":
            erros.append(f"{rel}: nome de arquivo fora do padrão")
        erros += validar_lista(caminho, 1, proibir_epg=True)
        entradas = m.parse_m3u_file(caminho)
        if len(entradas) != cat.get("canais"):
            erros.append(f"{rel}: índice diz {cat.get('canais')} entradas, arquivo tem {len(entradas)}")

    rel_todos = indice.get("caminho_todos", "")
    if not rel_todos:
        erros.append("dados/portais.json: caminho_todos ausente")
    else:
        caminho_todos = ROOT / rel_todos
        if not caminho_todos.is_file():
            erros.append(f"{rel_todos} não existe")
        else:
            vistos.add(caminho_todos.resolve())
            erros += validar_lista(caminho_todos, 1, proibir_epg=True)
            entradas_todas = m.parse_m3u_file(caminho_todos)
            if len(entradas_todas) != indice.get("total_unicos"):
                erros.append(f"{rel_todos}: total_unicos inconsistente com o arquivo ({len(entradas_todas)})")

    if PORTAIS.is_dir():
        no_disco = {p.resolve() for p in PORTAIS.rglob("*.m3u")}
        for p in sorted(no_disco - vistos):
            erros.append(f"{p.relative_to(ROOT)}: lista de portal sem registro no índice")
        for p in sorted(vistos - no_disco):
            erros.append(f"{p.relative_to(ROOT)}: lista do índice ausente no disco")

    rel_zip = indice.get("caminho_zip", "")
    if not rel_zip:
        erros.append("dados/portais.json: caminho_zip ausente")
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
                    if "portais.json" not in nomes:
                        erros.append(f"{rel_zip}: sem portais.json")
                    no_zip = {n for n in nomes if n.endswith(".m3u")}
                    esperado_zip = {
                        "portais/" + p.relative_to(PORTAIS).as_posix()
                        for p in PORTAIS.rglob("*.m3u")
                    }
                    if no_zip != esperado_zip:
                        erros.append(f"{rel_zip}: conteúdo de M3Us diverge das listas geradas")
                    ruims = [n for n in nomes if n.endswith(".m3u") and zf.read(n).splitlines()[:1] != [b"#EXTM3U"]]
                    if ruims:
                        erros.append(f"{rel_zip}: {len(ruims)} M3U(s) sem cabeçalho #EXTM3U puro")
            except zipfile.BadZipFile as exc:
                erros.append(f"{rel_zip}: ZIP inválido ({exc})")
    total_unicos = len(m.parse_m3u_file(ROOT / rel_todos)) if rel_todos and (ROOT / rel_todos).is_file() else 0
    return erros, len(portais), total_unicos


def main() -> int:
    erros: list[str] = []

    for nome, minimo in MINIMOS.items():
        caminho = LISTAS / nome
        if nome in PRINCIPAIS_TV:
            erros += validar_par(caminho, COM_EPG / nome, minimo)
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
        erros.append("listas-prontas/sem-epg/ é estrutura antiga e não deve existir (o padrão agora é sem EPG)")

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
        pt = dados.get("listas_portais")
        if not pt or not pt.get("portais"):
            erros.append("listas.json: campo listas_portais ausente/vazio")
        else:
            for campo in ("url_zip_pagina", "url_zip_raw", "url_todos_raw", "url_todos_pagina"):
                if not pt.get(campo):
                    erros.append(f"listas.json: listas_portais sem {campo}")
            for portal in pt.get("portais", []):
                if not portal.get("url_completa_raw"):
                    erros.append(f"listas.json: portal {portal.get('id')} sem url_completa_raw")
                for v in portal.get("variantes", []):
                    if not v.get("url_raw"):
                        erros.append(f"listas.json: portal {portal.get('id')} com variante sem url_raw")
            for cat in pt.get("categorias", []):
                if not cat.get("url_raw"):
                    erros.append(f"listas.json: categoria de portal {cat.get('slug')} sem url_raw")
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
        if 'id="portais"' not in html or "Portais e diretórios" not in html:
            erros.append("index.html não tem a seção de portais e diretórios")
        for trecho in ("Baixar pacote de portais (.zip)", "downloads/portais-completo.zip",
                       "todos-os-portais.m3u"):
            if trecho not in html:
                erros.append(f"index.html não contém o atalho de download de portais: {trecho}")

    erros_intl, n_intl_listas, n_intl_canais = validar_internacional()
    erros += erros_intl
    erros_portais, n_portais, n_portais_unicos = validar_portais()
    erros += erros_portais

    if erros:
        print("VALIDAÇÃO FALHOU:")
        for e in erros[:50]:
            print(f"  - {e}")
        if len(erros) > 50:
            print(f"  ... e mais {len(erros) - 50} erro(s)")
        return 1
    total = sum(len(m.parse_m3u_file(LISTAS / n)) for n in MINIMOS)
    print(f"OK: validação passou ({len(MINIMOS)} listas principais, {len(categorias)} categorias, {total} entradas principais; padrão sem EPG + com-epg conferem)")
    print(f"OK: área internacional validada ({n_intl_listas} listas, {n_intl_canais} canais; sem EPG, classificadas por idioma/país/tipo)")
    print(f"OK: área de portais validada ({n_portais} portais, {n_portais_unicos} entradas únicas no M3U geral; 13 categorias; sem EPG)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
