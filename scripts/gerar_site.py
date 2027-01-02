#!/usr/bin/env python3
"""Gera listas.json, index.html (GitHub Pages) e o bloco de links no README.

Uso:
    python3 scripts/gerar_site.py
"""
from __future__ import annotations

import html
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

OWNER = "Tenentedoexercitodeproplayersemjogos"
REPO = "Listas-IPTV-Brasil"
BRANCH = "main"
RAW_BASE = f"https://raw.githubusercontent.com/{OWNER}/{REPO}/{BRANCH}/"
PAGES_URL = f"https://{OWNER.lower()}.github.io/{REPO}/"
EPG_URL = PAGES_URL + "epg/brasil.xml"
EPG_GZ_URL = PAGES_URL + "epg/brasil.xml.gz"
EPG_COBERTURA_URL = PAGES_URL + "epg/cobertura.json"
EPG_DOC_URL = f"https://github.com/{OWNER}/{REPO}/blob/main/ferramentas/EPG-E-RECURSOS.md"

ROOT = Path(__file__).resolve().parent.parent
LISTAS_DIR = ROOT / "listas-prontas"

# Nomes amigáveis para as categorias (slug sem acentos).
TITULOS_CATEGORIA = {
    "documentarios-e-natureza": "Documentários e Natureza",
    "entretenimento-e-variedades": "Entretenimento e Variedades",
    "esportes": "Esportes",
    "filmes-e-series": "Filmes e Séries",
    "infantil-e-animacao": "Infantil e Animação",
    "musica": "Música",
    "noticias": "Notícias",
    "religioso": "Religioso",
    "tv-aberta-regional-e-comunitaria": "TV Aberta, Regional e Comunitária",
    "tv-legislativa-e-justica": "TV Legislativa e Justiça",
    "tv-publica-educativa-e-cultura": "TV Pública, Educativa e Cultura",
    "outros": "Outros",
    "radios": "Rádios",
}

TITULOS_PRINCIPAIS = {
    "Brasil-PT-BR-Oficial-Publico.m3u": "Brasil — Canais Públicos/Oficiais",
    "Brasil-PT-BR-Portais-Oficiais.m3u": "Brasil — Portais Oficiais",
    "Brasil-PT-BR-Completa.m3u": "Brasil — Lista Completa",
    "Radios-PT-BR.m3u": "Rádios PT-BR",
}


def info_arquivo(caminho: Path, categoria: str | None = None) -> dict:
    bruto = caminho.read_bytes()
    texto = bruto.decode("utf-8", errors="replace")
    canais = sum(1 for linha in texto.splitlines() if linha.startswith("#EXTINF"))
    playlist = ""
    for linha in texto.splitlines():
        if linha.startswith("#PLAYLIST:"):
            playlist = linha.split(":", 1)[1].strip()
            break
    rel = caminho.relative_to(ROOT).as_posix()
    if categoria:
        titulo = TITULOS_CATEGORIA.get(categoria, categoria.replace("-", " ").title())
    else:
        titulo = TITULOS_PRINCIPAIS.get(caminho.name, caminho.stem)

    primeira = texto.splitlines()[0] if texto else ""
    tem_epg = "url-tvg=" in primeira or "x-tvg-url=" in primeira

    # A Lista Completa já vem com o EPG do projeto embutido no cabeçalho (arquivo principal).
    # Nas demais listas, o arquivo padrão (raiz e por-categoria) vem sem EPG e a versão com EPG fica em com-epg/.
    rel_com_epg = None
    url_com_epg = None
    url_com_epg_pagina = None
    if caminho.parent in (LISTAS_DIR, LISTAS_DIR / "por-categoria"):
        candidato = LISTAS_DIR / "com-epg" / caminho.relative_to(LISTAS_DIR)
        if candidato.is_file():
            rel_com_epg = candidato.relative_to(ROOT).as_posix()
            url_com_epg = RAW_BASE + quote(rel_com_epg)
            url_com_epg_pagina = PAGES_URL + quote(rel_com_epg)

    return {
        "nome": titulo,
        "arquivo": caminho.name,
        "categoria": categoria,
        "caminho": rel,
        "url_raw": RAW_BASE + quote(rel),
        "url_pagina": PAGES_URL + quote(rel),
        "url_com_epg_raw": url_com_epg,
        "url_com_epg_pagina": url_com_epg_pagina,
        "caminho_com_epg": rel_com_epg,
        "tem_epg_embutido": tem_epg,
        "canais": canais,
        "bytes": len(bruto),
        "playlist": playlist,
    }


def coletar() -> tuple[list[dict], list[dict]]:
    principais = [
        info_arquivo(p)
        for p in sorted(LISTAS_DIR.glob("*.m3u"))
        if p.is_file() and p.name in TITULOS_PRINCIPAIS
    ]
    principais.sort(key=lambda x: list(TITULOS_PRINCIPAIS).index(x["arquivo"]))

    categorias = []
    cat_dir = LISTAS_DIR / "por-categoria"
    if cat_dir.is_dir():
        for p in sorted(cat_dir.glob("*.m3u")):
            prefixo = "Brasil-PT-BR-Completa-"
            slug = p.stem[len(prefixo):] if p.stem.startswith(prefixo) else p.stem
            categorias.append(info_arquivo(p, categoria=slug))
        ordem = list(TITULOS_CATEGORIA)
        categorias.sort(key=lambda x: ordem.index(x["categoria"])
                        if x["categoria"] in ordem else 999)
    return principais, categorias


def info_epg() -> dict:
    info = {
        "url_xml": EPG_URL,
        "url_gzip": EPG_GZ_URL,
        "url_cobertura": EPG_COBERTURA_URL,
        "documentacao": EPG_DOC_URL,
        "atualizado_em": None,
        "canais_com_epg": None,
        "entradas_com_epg": None,
        "total_entradas_lista": None,
        "total_canais_lista": None,
        "total_programas": None,
        "fontes": {},
    }
    cobertura = ROOT / "epg" / "cobertura.json"
    if cobertura.is_file():
        try:
            dados = json.loads(cobertura.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            dados = {}
        if dados.get("gerado_em"):
            info["atualizado_em"] = dados["gerado_em"]
        # Aceita também as chaves antigas (total_*_ampliada) de coberturas já publicadas.
        for novo, antigo in (("total_entradas_lista", "total_entradas_ampliada"),
                             ("total_canais_lista", "total_canais_ampliada")):
            if novo in dados:
                info[novo] = dados[novo]
            elif antigo in dados:
                info[novo] = dados[antigo]
        for chave in ("canais_com_epg", "entradas_com_epg", "total_programas", "fontes"):
            if chave in dados:
                info[chave] = dados[chave]
    return info


def info_internacional() -> dict:
    """Lê o índice gerado por atualizar_internacional.py e adiciona as URLs públicas."""
    vazio = {"gerado_em": None, "total_idiomas": 0, "total_listas": 0,
             "total_canais": 0, "fontes": {}, "idiomas": []}
    caminho = ROOT / "dados" / "internacional.json"
    if not caminho.is_file():
        return vazio
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return vazio
    idiomas = []
    for lang in dados.get("idiomas", []):
        paises = []
        for pais in lang.get("paises", []):
            item = dict(pais)
            rel = item.get("caminho", "")
            item["url_raw"] = RAW_BASE + quote(rel)
            item["url_pagina"] = PAGES_URL + quote(rel)
            paises.append(item)
        item_lang = {**lang, "paises": paises}
        rel_completo = lang.get("caminho_completo", "")
        if rel_completo:
            item_lang["url_completo_raw"] = RAW_BASE + quote(rel_completo)
            item_lang["url_completo_pagina"] = PAGES_URL + quote(rel_completo)
        item_lang["total_canais_completo"] = lang.get("total_canais_completo", lang.get("total_canais", 0))
        idiomas.append(item_lang)
    caminho_todas = dados.get("caminho_todas", "listas-prontas/internacional/todas-as-linguas.m3u")
    caminho_zip = dados.get("caminho_zip", "downloads/internacional-completo.zip")
    return {
        "gerado_em": dados.get("gerado_em"),
        "total_idiomas": dados.get("total_idiomas", len(idiomas)),
        "total_listas": dados.get("total_listas", sum(l["total_listas"] for l in idiomas)),
        "total_canais": dados.get("total_canais", sum(l["total_canais"] for l in idiomas)),
        "total_canais_todas": dados.get("total_canais_todas", sum(l["total_canais"] for l in idiomas)),
        "arquivo_todas": dados.get("arquivo_todas", "todas-as-linguas.m3u"),
        "url_todas_raw": RAW_BASE + quote(caminho_todas),
        "url_todas_pagina": PAGES_URL + quote(caminho_todas),
        "arquivo_zip": dados.get("arquivo_zip", caminho_zip),
        "url_zip_raw": RAW_BASE + quote(caminho_zip),
        "url_zip_pagina": PAGES_URL + quote(caminho_zip),
        "tamanho_zip_bytes": dados.get("tamanho_zip_bytes"),
        "fontes": dados.get("fontes", {}),
        "idiomas": idiomas,
    }


def info_vod() -> dict:
    """Lê o índice gerado por atualizar_vod.py e adiciona as URLs públicas."""
    caminho = ROOT / "dados" / "vod.json"
    if not caminho.is_file():
        return {}
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    def enriquecer(item: dict) -> dict:
        novo = dict(item)
        rel = novo.get("caminho") or ""
        if rel:
            novo["url_raw"] = RAW_BASE + quote(rel)
            novo["url_pagina"] = PAGES_URL + quote(rel)
        return novo

    completa = dict(dados.get("completa") or {})
    if not completa.get("caminho"):
        return {}
    completa = enriquecer(completa)
    def enriquecer_categoria(cat: dict) -> dict:
        nova = enriquecer(cat)
        subcats = []
        for sub in cat.get("subcategorias") or []:
            if isinstance(sub, dict) and sub.get("caminho"):
                subcats.append(enriquecer(sub))
        if subcats:
            nova["subcategorias"] = subcats
        return nova

    categorias = [
        enriquecer_categoria(cat) for cat in dados.get("categorias") or []
        if isinstance(cat, dict) and cat.get("caminho")
    ]
    if not categorias:
        return {}
    fontes = []
    for fonte in dados.get("fontes") or []:
        if not isinstance(fonte, dict) or not fonte.get("caminho"):
            continue
        item = enriquecer(fonte)
        item["categorias"] = [
            enriquecer(cat) for cat in fonte.get("categorias") or []
            if isinstance(cat, dict) and cat.get("caminho")
        ]
        fontes.append(item)
    return {**dados, "completa": completa, "categorias": categorias, "fontes": fontes}


def gerar_json(principais: list[dict], categorias: list[dict], epg: dict,
               internacional: dict | None = None, vod: dict | None = None) -> None:
    dados = {
        "repositorio": f"https://github.com/{OWNER}/{REPO}",
        "pagina": PAGES_URL,
        "branch": BRANCH,
        "atualizado_em": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "observacao": "url_raw é o link principal de cada lista; a Lista Completa já traz o EPG do projeto embutido no cabeçalho (url-tvg/x-tvg-url). Nas demais listas de TV, url_raw é a versão padrão sem EPG e url_com_epg_raw é a versão com o EPG embutido.",
        "epg": epg,
        "listas_principais": principais,
        "listas_por_categoria": categorias,
    }
    if internacional and internacional.get("idiomas"):
        dados["listas_internacionais"] = {
            "observacao": "Área separada das listas Brasil: organizada por idioma -> país/região e classificada por tipo de fonte (publico = Público/Oficial; comunitario = Comunitário filtrado). Sem EPG embutido.",
            **internacional,
        }
    if vod and vod.get("completa") and vod.get("categorias"):
        dados["vod"] = {
            **vod,
            "observacao": "VOD (sob demanda) de fontes públicas, gratuitas e legais (TV Brasil Play/EBC, Retina Latina, Internet Archive, Wikimedia Commons e NASA), separado das listas de canais lineares; sem EPG. Use a lista completa unificada, uma categoria (as listas gerais de Filmes e Séries já vêm com group-title por gênero, ex.: Filmes - Ação, Séries - Drama, e também têm subcategorias por gênero) ou a lista de uma fonte em apps compatíveis (ex.: Saimo TV).",
        }
    (ROOT / "listas.json").write_text(
        json.dumps(dados, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def kb(n: int) -> str:
    return f"{n / 1024:.0f} KB" if n >= 1024 else f"{n} B"


def _urlbox(e, label: str, url: str, primary: bool = False) -> str:
    cls = "btn primary" if primary else "btn"
    tag = f'<span class="urltag">{e(label)}</span>' if label else ""
    return (
        '        <div class="urlbox">\n'
        f'          <div class="urltext">{tag}<code>{e(url)}</code></div>\n'
        f'          <button class="{cls}" data-copy="{e(url)}">Copiar</button>\n'
        '        </div>'
    )


def card_html_intl(pais: dict, idioma_nome: str) -> str:
    e = html.escape
    pub = pais.get("publicos", 0)
    com = pais.get("comunitarios", 0)
    tipos = []
    if pub:
        tipos.append(f"Público/Oficial: {pub}")
    if com:
        tipos.append(f"Comunitário: {com}")
    detalhes = " · ".join([f"Idioma: {idioma_nome}"] + tipos)
    caixa = _urlbox(e, "", pais["url_raw"], primary=True)
    return f"""      <article class="card">
        <div class="card-top">
          <h3>{e(pais.get("bandeira", ""))} {e(pais["nome"])}</h3>
          <span class="badge">{pais["canais"]} canais</span>
        </div>
        <p class="file">{e(detalhes)}<br>{e(pais["arquivo"])}</p>
{caixa}
      </article>"""


def card_html(item: dict) -> str:
    e = html.escape
    urlbox = lambda label, url, primary=False: _urlbox(e, label, url, primary)

    if item.get("tem_epg_embutido"):
        caixas = urlbox("Com EPG embutido", item["url_raw"], primary=True)
    elif item.get("url_com_epg_raw"):
        caixas = "\n".join([
            urlbox("Sem EPG (padrão)", item["url_raw"], primary=True),
            urlbox("Com EPG embutido", item["url_com_epg_raw"]),
        ])
    else:
        caixas = urlbox("", item["url_raw"], primary=True)
    return f"""      <article class="card">
        <div class="card-top">
          <h3>{e(item["nome"])}</h3>
          <span class="badge">{item["canais"]} canais</span>
        </div>
        <p class="file">{e(item["arquivo"])} · {kb(item["bytes"])}</p>
{caixas}
      </article>"""


def internacional_html(internacional: dict | None) -> str:
    """Seção separada com as listas em outras línguas, agrupadas por idioma."""
    if not internacional or not internacional.get("idiomas"):
        return ""
    e = html.escape
    blocos = []
    for lang in internacional["idiomas"]:
        cards = "\n".join(card_html_intl(p, lang["nome"]) for p in lang["paises"])
        langfull = ""
        if lang.get("url_completo_raw"):
            caixa_lang = _urlbox(
                e,
                f"M3U com todas as listas de {lang['nome']} ({lang.get('total_canais_completo', lang['total_canais'])} canais)",
                lang["url_completo_raw"],
                primary=True,
            )
            langfull = (
                '    <div class="langfull">\n'
                f'{caixa_lang}\n'
                f'      <a class="btn" href="{e(lang.get("url_completo_pagina", ""))}" download>⬇️ Baixar M3U do idioma</a>\n'
                '    </div>\n'
            )
        blocos.append(
            '  <details class="lang">\n'
            f'    <summary><span>🌐 {e(lang["nome"])}</span>'
            f'<span class="langmeta">{lang["total_listas"]} países/regiões · {lang["total_canais"]} canais</span></summary>\n'
            f'{langfull}'
            '    <div class="grid">\n'
            f'{cards}\n'
            '    </div>\n'
            '  </details>'
        )

    zip_tam = internacional.get("tamanho_zip_bytes")
    zip_meta = f" · {kb(zip_tam)}" if zip_tam else ""
    caixa_todas = _urlbox(
        e,
        f"M3U único com todas as línguas ({internacional.get('total_canais_todas', internacional['total_canais'])} entradas)",
        internacional["url_todas_raw"],
        primary=False,
    )
    download_box = (
        '  <div class="intl-download">\n'
        '    <div class="intl-dlrow">\n'
        f'      <a class="btn primary" href="{e(internacional["url_zip_pagina"])}" download>⬇️ Baixar tudo (.zip)</a>\n'
        f'      <span class="dlmeta">Pacote com todas as {internacional["total_listas"]} listas por país + {internacional["total_idiomas"]} playlists por idioma + M3U único + LEIA-ME{zip_meta}</span>\n'
        '    </div>\n'
        f'{caixa_todas}\n'
        '    <div class="intl-dlrow" style="margin-top:8px">\n'
        f'      <a class="btn" href="{e(internacional["url_zip_raw"])}">Link direto do ZIP (raw)</a>\n'
        f'      <a class="btn" href="{e(internacional["url_todas_pagina"])}" download>⬇️ Baixar M3U único</a>\n'
        '    </div>\n'
        '  </div>\n'
    )
    return (
        '\n  <h2 id="internacional">🌎 Outras línguas e países</h2>\n'
        f'  <p style="margin:-4px 0 12px;color:var(--muted);font-size:.9rem">'
        f'Área separada das listas Brasil: <strong>{internacional["total_listas"]} listas</strong> em '
        f'<strong>{internacional["total_idiomas"]} idiomas</strong> ({internacional["total_canais"]} canais no total). '
        'Cada lista é classificada por <strong>idioma</strong>, <strong>país/região</strong> e '
        '<strong>tipo de fonte</strong> — <strong>Público/Oficial</strong> (Free-TV, M3UPT) ou '
        '<strong>Comunitário filtrado</strong> (iptv-org, nexonic-iptv). '
        'O EPG do projeto continua apenas para o Brasil.</p>\n'
        + download_box
        + "\n".join(blocos)
    )


VOD_ICONES = {
    "filmes": "🎞️",
    "series": "📺",
    "documentarios": "🎥",
    "infantil": "🧸",
    "novelas": "🌹",
}


VOD_FONTE_NOMES = {
    "ebc": "TV Brasil Play",
    "retina": "Retina Latina",
    "ia": "Internet Archive",
    "wikimedia": "Wikimedia Commons",
    "nasa": "NASA",
}


def vod_html(vod: dict | None) -> str:
    """Seção separada de VOD (filmes e séries sob demanda) de várias fontes públicas."""
    if not vod or not vod.get("completa") or not vod.get("categorias"):
        return ""
    e = html.escape
    comp = vod["completa"]
    total = vod.get("total_entradas", comp.get("entradas", 0))
    fontes = vod.get("fontes") or []
    detalhe_comp = []
    if comp.get("filmes"):
        detalhe_comp.append(f"{comp['filmes']} filmes/especiais")
    if comp.get("episodios"):
        detalhe_comp.append(f"{comp['episodios']} episódios")
    cards = [f"""      <article class="card">
        <div class="card-top">
          <h3>⭐ Todas as fontes — Lista completa</h3>
          <span class="badge">{comp.get("entradas", 0)} entradas</span>
        </div>
        <p class="file">{e(comp["arquivo"])} · {kb(comp.get("bytes", 0))}<br>{e(" · ".join(detalhe_comp))}</p>
{_urlbox(e, "M3U VOD (lista completa unificada)", comp["url_raw"], primary=True)}
      </article>"""]
    for cat in vod["categorias"]:
        icone = VOD_ICONES.get(cat.get("slug", ""), "🎬")
        detalhe = []
        if cat.get("filmes"):
            detalhe.append(f"{cat['filmes']} filmes")
        if cat.get("episodios"):
            detalhe.append(f"{cat['episodios']} episódios")
        if cat.get("conteudos"):
            detalhe.append(f"{cat['conteudos']} títulos")
        por_fonte = ", ".join(
            f"{VOD_FONTE_NOMES.get(p.get('id'), p.get('id'))}: {p.get('entradas', 0)}"
            for p in cat.get("por_fonte") or []
        )
        linha_fontes = (
            f'<br><span style="font-size:.82rem">Fontes: {e(por_fonte)}</span>'
            if por_fonte else ""
        )
        subcats = [sc for sc in cat.get("subcategorias") or [] if isinstance(sc, dict) and sc.get("url_raw")]
        bloco_sub = ""
        if subcats:
            chips = "\n".join(
                f'            <a class="btn" href="{e(sc["url_raw"])}" title="{e(sc["arquivo"])}" style="font-size:.78rem;padding:4px 8px">{e(sc["nome"])} ({sc["entradas"]})</a>'
                for sc in subcats
            )
            bloco_sub = (
                '\n        <details style="margin-top:4px">'
                f'<summary style="cursor:pointer;font-size:.86rem">Subcategorias por gênero ({len(subcats)})</summary>'
                '\n          <div style="display:flex;flex-wrap:wrap;gap:6px;margin-top:8px">\n'
                f'{chips}\n'
                '          </div>\n'
                '        </details>'
            )
        cards.append(f"""      <article class="card">
        <div class="card-top">
          <h3>{icone} {e(cat["nome"])}</h3>
          <span class="badge">{cat["entradas"]} entradas</span>
        </div>
        <p class="file">{e(cat["arquivo"])} · {kb(cat.get("bytes", 0))}<br>{e(" · ".join(detalhe))}{linha_fontes}</p>
{_urlbox(e, f"M3U VOD — {cat['nome']}", cat["url_raw"], primary=True)}{bloco_sub}
      </article>""")
    cards_html = "\n".join(cards)

    fonte_cards = []
    for fonte in fontes:
        detalhe = [f"{fonte.get('entradas', 0)} entradas"]
        if fonte.get("filmes"):
            detalhe.append(f"{fonte['filmes']} filmes")
        if fonte.get("episodios"):
            detalhe.append(f"{fonte['episodios']} episódios")
        if fonte.get("conteudos"):
            detalhe.append(f"{fonte['conteudos']} títulos")
        blocos = [
            f'<p class="file">{e(fonte.get("arquivo") or "")} · {kb(fonte.get("bytes", 0))}<br>'
            f'{e(" · ".join(detalhe))}<br>{e(fonte.get("idiomas") or "")} · {e(fonte.get("pais") or "")}</p>',
            f'<p class="file" style="margin-top:-8px">{e(fonte.get("descricao") or "")}</p>',
            f'<p class="file" style="margin-top:-8px"><strong>Licença/uso:</strong> {e(fonte.get("licenca") or "")} · '
            f'<a href="{e(fonte.get("url") or "#")}" target="_blank" rel="noopener">site da fonte</a></p>',
            _urlbox(e, f"M3U VOD — {fonte.get('nome')}", fonte["url_raw"], primary=True),
        ]
        cats_fonte = fonte.get("categorias") or []
        if cats_fonte:
            blocos.append(
                '<p class="file" style="margin-bottom:4px">Categorias só da TV Brasil Play (compatibilidade):</p>'
            )
            for cat in cats_fonte:
                blocos.append(_urlbox(e, f"{cat['nome']} ({cat['entradas']})", cat["url_raw"]))
        fonte_cards.append(f"""      <article class="card">
        <div class="card-top">
          <h3>📡 {e(fonte.get("nome") or fonte.get("id") or "")}</h3>
          <span class="badge">{fonte.get("entradas", 0)} entradas</span>
        </div>
{chr(10).join(blocos)}
      </article>""")
    fontes_html = ""
    if fonte_cards:
        fontes_html = (
            '\n  <h3 style="margin:24px 0 10px;font-size:1.02rem">📡 Listas completas por fonte</h3>'
            '\n  <section class="grid">\n'
            + "\n".join(fonte_cards)
            + "\n  </section>\n"
        )
    return f"""
  <h2 id="vod">🎬 Filmes e Séries sob demanda (VOD)</h2>
  <p style="margin:-4px 0 12px;color:var(--muted);font-size:.9rem">Listas <strong>VOD</strong> com <strong>{total} entradas</strong> ({vod.get("total_filmes", 0)} filmes e {vod.get("total_episodios", 0)} episódios de séries) de <strong>fontes públicas, gratuitas e legais</strong>: <strong>TV Brasil Play (EBC)</strong>, <strong>Retina Latina</strong>, <strong>Internet Archive</strong> (Blender e acervos de domínio público/Creative Commons), <strong>Wikimedia Commons</strong> (domínio público/Creative Commons) e <strong>NASA</strong> (domínio público). Use a <strong>lista completa unificada</strong>, escolha uma <strong>categoria</strong> ou a lista de uma <strong>fonte</strong>. Cada entrada traz <code>tvg-type="movie"</code>/<code>"series"</code> e <code>group-title</code> reconhecidos por apps compatíveis (como o Saimo TV) para preencher a seção <strong>Filmes e Séries</strong>; nas listas gerais de Filmes e Séries o <code>group-title</code> já vem organizado por gênero (ex.: <code>Filmes - Ação</code>, <code>Séries - Drama</code>). O VOD não tem EPG; alguns títulos usam streams restritos ao Brasil e a Retina Latina e o Wikimedia Commons usam MP4/WebM direto com diretiva de User-Agent.</p>
  <section class="grid">
{cards_html}
  </section>{fontes_html}"""


def gerar_html(principais: list[dict], categorias: list[dict], epg: dict,
               internacional: dict | None = None, vod: dict | None = None) -> None:
    total_canais = sum(i["canais"] for i in principais)
    n_completa = next(
        (i["canais"] for i in principais if i["arquivo"] == "Brasil-PT-BR-Completa.m3u"),
        total_canais,
    )
    atualizado = datetime.now(timezone.utc).strftime("%d/%m/%Y")
    cards_p = "\n".join(card_html(i) for i in principais)
    cards_c = "\n".join(card_html(i) for i in categorias)
    vod_secao = vod_html(vod)
    vod_pill = (
        f'\n      <span>🎬 {vod["total_entradas"]} entradas VOD ({len(vod.get("fontes") or []) or 1} fontes)</span>'
        if vod_secao else ""
    )
    vod_passo = (
        "\n      <li>Para <strong>filmes e séries sob demanda (VOD)</strong>, adicione a lista VOD completa "
        "ou uma categoria na mesma opção <em>Adicionar playlist</em>. Apps compatíveis (como o Saimo TV) "
        "reconhecem as entradas pelo <code>tvg-type</code> e pelo <code>group-title</code> e preenchem a "
        "seção <strong>Filmes e Séries</strong>. O VOD não usa EPG.</li>"
        if vod_secao else ""
    )
    internacional_secao = internacional_html(internacional)
    if epg.get("canais_com_epg"):
        fontes_txt = ", ".join(
            f"{nome} ({qtd})" for nome, qtd in (epg.get("fontes") or {}).items()
        )
        cobertura_html = (
            f'<p style="margin-top:0;color:#cbd5e1"><strong>{epg["entradas_com_epg"]}'
            f'/{epg["total_entradas_lista"]}</strong> entradas de TV da Lista Completa '
            f'({epg["canais_com_epg"]} IDs únicos) têm grade pública, com '
            f'<strong>{epg["total_programas"]}</strong> programas. '
            f'Fontes: {html.escape(fontes_txt)}. Atualizado em '
            f'<code>{html.escape(str(epg.get("atualizado_em") or ""))}</code>.</p>'
        )
    else:
        cobertura_html = (
            '<p style="margin-top:0;color:#cbd5e1">O XMLTV é gerado automaticamente '
            'no deploy do GitHub Pages com fontes públicas/legais, filtradas pelos canais '
            'das listas. A cobertura real fica disponível no arquivo '
            '<a href="' + EPG_COBERTURA_URL + '">cobertura.json</a>.</p>'
        )
    pagina = f"""<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Listas IPTV Brasil — M3U em português (PT-BR)</title>
<meta name="description" content="Listas M3U grátis de canais e rádios em português do Brasil, com links diretos para usar em qualquer app de IPTV.">
<style>
  :root {{
    color-scheme: dark;
    --bg: #0b0f17; --card: #121927; --card2: #0f1623; --line: #23304a;
    --txt: #e8eefc; --muted: #94a3b8; --accent: #38bdf8; --accent2: #22c55e;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; background: radial-gradient(1200px 500px at 50% -10%, #16233d 0%, var(--bg) 60%);
    color: var(--txt); font: 16px/1.55 system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
  }}
  main {{ max-width: 980px; margin: 0 auto; padding: 32px 18px 56px; }}
  header h1 {{ font-size: clamp(1.6rem, 4vw, 2.3rem); margin: 0 0 8px; letter-spacing: -0.02em; }}
  header p {{ margin: 0; color: var(--muted); max-width: 70ch; }}
  .pill {{ display: inline-flex; gap: 8px; flex-wrap: wrap; margin-top: 14px; }}
  .pill span {{ background: var(--card2); border: 1px solid var(--line); color: var(--muted);
    border-radius: 999px; padding: 4px 11px; font-size: 0.82rem; }}
  h2 {{ margin: 34px 0 12px; font-size: 1.15rem; display: flex; align-items: center; gap: 8px; }}
  .grid {{ display: grid; gap: 12px; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); }}
  .card {{ background: linear-gradient(180deg, var(--card) 0%, var(--card2) 100%);
    border: 1px solid var(--line); border-radius: 14px; padding: 14px 14px 12px; }}
  .card-top {{ display: flex; align-items: flex-start; justify-content: space-between; gap: 10px; }}
  .card h3 {{ margin: 0; font-size: 1rem; line-height: 1.3; }}
  .badge {{ white-space: nowrap; font-size: 0.75rem; color: #7dd3fc; background: #0c4a6e33;
    border: 1px solid #0c4a6e88; border-radius: 999px; padding: 2px 8px; }}
  .file {{ margin: 6px 0 12px; color: var(--muted); font-size: 0.78rem; word-break: break-all; }}
  .actions {{ display: flex; gap: 8px; flex-wrap: wrap; }}
  .urlbox {{ display: flex; gap: 8px; align-items: center; background: #0b1322;
    border: 1px solid var(--line); border-radius: 9px; padding: 7px 8px 7px 10px; margin-top: 8px; }}
  .urltext {{ flex: 1; min-width: 0; }}
  .urltag {{ display: block; font-size: 0.68rem; text-transform: uppercase; letter-spacing: .04em;
    color: var(--muted); margin-bottom: 2px; }}
  .urlbox code {{ display: block; background: transparent; border: 0; padding: 0;
    font-size: 0.72rem; line-height: 1.35; color: #cbd5e1; word-break: break-all; user-select: all; }}
  .urlbox .btn {{ flex-shrink: 0; padding: 6px 9px; font-size: 0.78rem; }}
  .btn {{ appearance: none; border: 1px solid var(--line); background: #162033; color: var(--txt);
    padding: 8px 11px; border-radius: 9px; font-size: 0.84rem; cursor: pointer; text-decoration: none;
    display: inline-flex; align-items: center; gap: 6px; }}
  .btn:hover {{ border-color: #3b5578; }}
  .btn.primary {{ background: #0e7490; border-color: #0891b2; }}
  .btn.primary:hover {{ background: #0891b2; }}
  .btn.ok {{ background: #166534; border-color: #15803d; }}
  .como {{ background: var(--card2); border: 1px solid var(--line); border-radius: 14px;
    padding: 16px 18px; margin-top: 30px; }}
  .como ol {{ margin: 8px 0 0; padding-left: 20px; color: #cbd5e1; }}
  details.lang {{ background: var(--card2); border: 1px solid var(--line); border-radius: 14px;
    padding: 10px 14px; margin: 10px 0; }}
  details.lang > summary {{ cursor: pointer; display: flex; justify-content: space-between; gap: 10px;
    flex-wrap: wrap; font-weight: 600; list-style: none; }}
  details.lang > summary::-webkit-details-marker {{ display: none; }}
  details.lang > summary::before {{ content: "▸"; color: var(--accent); margin-right: 6px; }}
  details.lang[open] > summary::before {{ content: "▾"; }}
  details.lang > summary span:first-child {{ margin-right: auto; }}
  details.lang .langmeta {{ color: var(--muted); font-weight: 400; font-size: 0.85rem; }}
  details.lang[open] {{ padding-bottom: 14px; }}
  details.lang .grid {{ margin-top: 12px; }}
  .intl-download {{ background: var(--card2); border: 1px solid var(--line); border-radius: 14px;
    padding: 12px 14px; margin: 0 0 14px; }}
  .intl-dlrow {{ display: flex; gap: 10px; align-items: center; flex-wrap: wrap; }}
  .intl-dlrow .dlmeta {{ color: var(--muted); font-size: 0.85rem; }}
  .intl-download .urlbox {{ margin-top: 10px; }}
  .intl-download a.btn {{ text-decoration: none; }}
  .langfull {{ margin: 12px 0 2px; }}
  .langfull .urlbox {{ margin: 0 0 8px; }}
  .langfull a.btn {{ text-decoration: none; }}
  footer {{ margin-top: 34px; color: var(--muted); font-size: 0.82rem; }}
  footer a, .como a {{ color: var(--accent); }}
  code {{ background: #162033; border: 1px solid var(--line); padding: 1px 6px; border-radius: 6px; }}
  @media (max-width: 520px) {{ .card {{ padding: 12px; }} }}
</style>
</head>
<body>
<main>
  <header>
    <h1>📺 Listas IPTV Brasil <span aria-hidden="true">🇧🇷</span></h1>
    <p>Listas M3U prontas com canais e rádios em português do Brasil. A <strong>Lista Completa</strong> já vem com o <strong>EPG embutido no cabeçalho</strong>; as demais listas de TV têm a versão padrão sem EPG e a opção <strong>Com EPG embutido</strong>. Use o botão <strong>Copiar</strong> (ou selecione o link na caixa) e cole no campo <strong>M3U URL / Playlist URL</strong> do seu app de IPTV.</p>
    <p style="margin-top:6px;font-size:.88rem">O foco do projeto é o Brasil; também há uma <a href="#vod">seção de filmes e séries sob demanda (VOD)</a> e uma <a href="#internacional">área separada com listas de outras línguas</a> classificadas por idioma e país.</p>
    <div class="pill">
      <span>📡 {n_completa} entradas na Lista Completa (TV + rádios)</span>
      <span>🗂️ {len(principais)} listas principais</span>
      <span>🎭 {len(categorias)} categorias</span>{vod_pill}
      <span>🔄 Atualizado em {atualizado}</span>
    </div>
  </header>

  <h2>⭐ Listas principais</h2>
  <p style="margin:-4px 0 12px;color:var(--muted);font-size:.9rem">A <strong>Lista Completa</strong> reúne todos os canais de TV (Oficial + comunitários/regionais/portais filtrados) e as rádios, já com o EPG embutido no cabeçalho. Os canais ficam em blocos contíguos por categoria no <code>group-title</code> (TV por gênero e rádios em <code>Rádios - Música</code>, <code>Rádios - Notícias</code>, <code>Rádios - Religiosas</code>, <code>Rádios - Esportes</code>, <code>Rádios - Cultura e Educação</code>, <code>Rádios - Variedades</code> e <code>Rádios - Outros</code>). Os <strong>Portais Oficiais</strong> ficam separados porque são páginas/YouTube, não streams diretos.</p>
  <section class="grid">
{cards_p}
  </section>

  <h2>🎭 Lista Completa por categoria</h2>
  <section class="grid">
{cards_c}
  </section>
{vod_secao}{internacional_secao}
  <h2>📺 EPG (guia de programação)</h2>
  <section class="como">
    {cobertura_html}
    <div class="urlbox">
      <div class="urltext"><span class="urltag">XMLTV (URL do EPG)</span><code>{EPG_URL}</code></div>
      <button class="btn primary" data-copy="{EPG_URL}">Copiar</button>
    </div>
    <div class="actions" style="margin-top:12px">
      <a class="btn" href="{EPG_GZ_URL}" target="_blank" rel="noopener">XMLTV .gz</a>
      <a class="btn" href="{EPG_COBERTURA_URL}" target="_blank" rel="noopener">Cobertura JSON</a>
    </div>
    <p style="margin:12px 0 0;color:var(--muted);font-size:.88rem">A <strong>Lista Completa</strong> já vem com o EPG do projeto embutido no cabeçalho (<code>url-tvg</code>/<code>x-tvg-url</code>) e funciona direto em players que leem esses campos. Nas demais listas, o link padrão vem sem EPG; para embutir o guia do projeto, copie a opção <strong>Com EPG embutido</strong> no cartão da lista (arquivos em <code>listas-prontas/com-epg/</code>). Para usar o seu próprio guia, use o link padrão e configure a URL do XMLTV no app. Os IDs do guia são exatamente os <code>tvg-id</code> das listas. Detalhes e fontes em <a href="{EPG_DOC_URL}" target="_blank" rel="noopener">EPG-E-RECURSOS.md</a>.</p>
  </section>

  <section class="como">
    <strong>Como usar</strong>
    <ol>
      <li>A <strong>Lista Completa</strong> já vem com o EPG do projeto embutido no cabeçalho. Nas demais listas, o link padrão vem <em>sem EPG</em>; se quiser o EPG do projeto já embutido, use a opção <em>Com EPG embutido</em> no cartão da lista; se preferir o seu próprio guia, use o link padrão e informe a URL do XMLTV no app.</li>
      <li>No seu player (IPTV Smarters, TiviMate, xCloudTv, VLC etc.), escolha <em>Adicionar playlist</em> → <em>M3U URL / Link</em> e cole o link.</li>
      <li>Aguarde carregar os canais. Se o app pedir a URL do EPG, use a URL do XMLTV mostrada na seção de EPG acima (ou a URL do seu guia).</li>{vod_passo}
      <li>Para mais listas da comunidade, confira as <a href="#tb">fontes recomendadas</a> abaixo.</li>
    </ol>
  </section>

  <h2 id="tb">🌍 Fontes e comunidades recomendadas</h2>
  <section class="como">
    <p style="margin-top:0;color:#cbd5e1">As listas acima são curadas em PT-BR. Para mais canais brasileiros, use diretamente as listas públicas da comunidade:</p>
    <ul>
      <li><a href="https://iptv-org.github.io/iptv/countries/br.m3u" target="_blank" rel="noopener">iptv-org/iptv — Brasil</a> — canais públicos do Brasil (<code>https://iptv-org.github.io/iptv/countries/br.m3u</code>).</li>
      <li><a href="https://raw.githubusercontent.com/Free-TV/IPTV/master/playlists/playlist_brazil.m3u8" target="_blank" rel="noopener">Free-TV/IPTV — Brasil</a> — canais públicos brasileiros.</li>
      <li><a href="https://github.com/iptv-com/iptv" target="_blank" rel="noopener">iptv-com/iptv</a> — canais comunitários.</li>
    </ul>
    <p style="margin-bottom:0;color:var(--muted);font-size:.85rem">A curadoria não garante disponibilidade contínua dos streams; canais de terceiros podem sair do ar ou mudar de URL sem aviso.</p>
  </section>

  <footer>
    <p>Índice completo em JSON: <a href="listas.json">listas.json</a> · Código e fontes: <a href="https://github.com/{OWNER}/{REPO}">GitHub</a></p>
    <p>Gerado em {atualizado}. Os canais pertencem aos seus respectivos donos; as listas reúnem apenas fontes públicas declaradas abertas/legais pelos autores. Uso sujeito aos termos de cada fonte.</p>
  </footer>
</main>
<script>
async function copiar(texto, btn) {{
  try {{
    if (navigator.clipboard && window.isSecureContext) {{
      await navigator.clipboard.writeText(texto);
    }} else {{
      const ta = document.createElement('textarea');
      ta.value = texto; ta.style.position = 'fixed'; ta.style.opacity = '0';
      document.body.appendChild(ta); ta.select(); document.execCommand('copy'); ta.remove();
    }}
    const antes = btn.textContent; btn.textContent = '✓ Copiado!'; btn.classList.add('ok');
    setTimeout(() => {{ btn.textContent = antes; btn.classList.remove('ok'); }}, 1500);
  }} catch (e) {{
    prompt('Copie o link:', texto);
  }}
}}
document.querySelectorAll('[data-copy]').forEach(btn => {{
  btn.addEventListener('click', () => copiar(btn.getAttribute('data-copy'), btn));
}});
</script>
</body>
</html>
"""
    (ROOT / "index.html").write_text(pagina, encoding="utf-8")


def gerar_readme(principais: list[dict], categorias: list[dict],
                 internacional: dict | None = None, vod: dict | None = None) -> None:
    readme = ROOT / "README.md"
    if not readme.exists():
        return
    conteudo = readme.read_text(encoding="utf-8")
    linhas = [
        "<!-- LISTAS:INICIO -->",
        "## 🔗 Links prontos para copiar",
        "",
        "Copie o link da lista e cole no campo **M3U URL / Playlist URL** do seu player. A **Lista Completa** já vem com o **EPG do projeto embutido no cabeçalho** (`url-tvg`/`x-tvg-url`) — funciona direto no player. As demais listas de TV têm a versão padrão sem EPG (para usar o guia que preferir) e a versão com EPG embutido na página e em `listas-prontas/com-epg/`. Na **Lista Completa**, os canais ficam em blocos contíguos por categoria (`group-title`) e as rádios em subgrupos `Rádios - Música`, `Rádios - Notícias`, `Rádios - Religiosas`, `Rádios - Esportes`, `Rádios - Cultura e Educação`, `Rádios - Variedades` e `Rádios - Outros`.",
        "",
        f"🌐 **Página com todos os links, botões de copiar e a opção “Com EPG embutido”:** {PAGES_URL}",
        "",
    ]
    for item in principais:
        linhas += [
            f"### {item['nome']} ({item['canais']} canais)",
            "",
            "```text",
            item["url_raw"],
            "```",
            "",
        ]
    linhas += [
        f"### Por categoria ({len(categorias)} listas)",
        "",
        "As versões por categoria (também sem EPG no cabeçalho) e as versões com EPG embutido estão na página acima e no índice JSON:",
        "",
        "```text",
        f"{PAGES_URL}listas.json",
        "```",
        "",
        "<!-- LISTAS:FIM -->",
    ]
    bloco = "\n".join(linhas) + "\n"
    padrao = re.compile(r"<!-- LISTAS:INICIO -->.*?<!-- LISTAS:FIM -->\n?", re.S)
    if padrao.search(conteudo):
        conteudo = padrao.sub(bloco, conteudo)
    else:
        # Insere depois do primeiro parágrafo (antes de "## Estrutura").
        marcador = "\n## Estrutura"
        if marcador in conteudo:
            conteudo = conteudo.replace(marcador, "\n" + bloco + marcador, 1)
        else:
            conteudo = conteudo.rstrip() + "\n\n" + bloco

    if internacional and internacional.get("idiomas"):
        bloco_intl = "\n".join([
            "<!-- INTERNACIONAL:INICIO -->",
            "## 🌎 Outras línguas e países",
            "",
            "Área separada das listas Brasil, organizada por **idioma → país/região** e classificada por **tipo de fonte** (Público/Oficial ou Comunitário filtrado). O EPG do projeto continua apenas para o Brasil.",
            "",
            f"- **{internacional['total_listas']} listas** em **{internacional['total_idiomas']} idiomas** ({internacional['total_canais']} canais no total)",
            "- Estrutura: `listas-prontas/internacional/<idioma>/<idioma>-<pais>.m3u`",
            "- **Baixar tudo (.zip):** " + PAGES_URL + "downloads/internacional-completo.zip (listas por país + M3U por idioma + M3U único + LEIA-ME)",
            "- **M3U único com todas as línguas:** " + RAW_BASE + "listas-prontas/internacional/todas-as-linguas.m3u",
            "- Por idioma: `listas-prontas/internacional/<idioma>/<idioma>-todas.m3u`",
            "- Classificação no M3U: `group-title` (idioma · país), `idioma`, `pais`, `tipo` (`publico` = Público/Oficial; `comunitario` = Comunitário filtrado) e `fonte`",
            "- Fontes: **Free-TV/IPTV** e **M3UPT** (públicas/oficiais) + **nexonic-iptv** e **iptv-org/iptv** (comunitárias filtradas); gerado por `scripts/atualizar_internacional.py`",
            f"- Todos os links: página na seção “Outras línguas e países” → {PAGES_URL}#internacional",
            f"- Índice JSON: {PAGES_URL}listas.json (campo `listas_internacionais`)",
            "<!-- INTERNACIONAL:FIM -->",
        ]) + "\n"
        padrao_intl = re.compile(r"<!-- INTERNACIONAL:INICIO -->.*?<!-- INTERNACIONAL:FIM -->\n?", re.S)
        if padrao_intl.search(conteudo):
            conteudo = padrao_intl.sub(bloco_intl, conteudo)
        else:
            marcador = "\n## Estrutura"
            if marcador in conteudo:
                conteudo = conteudo.replace(marcador, "\n" + bloco_intl + marcador, 1)
            else:
                conteudo = conteudo.rstrip() + "\n\n" + bloco_intl

    if vod and vod.get("completa") and vod.get("categorias"):
        comp = vod["completa"]
        fontes = vod.get("fontes") or []
        linhas_vod = [
            "<!-- VOD:INICIO -->",
            "## 🎬 Filmes e Séries sob demanda (VOD)",
            "",
            "Listas **VOD (sob demanda)** de **fontes públicas, gratuitas e legais** — **TV Brasil Play (EBC)**, **Retina Latina**, **Internet Archive** (Blender e acervos de domínio público/Creative Commons), **Wikimedia Commons** (domínio público/Creative Commons) e **NASA** (domínio público) — separadas das listas de canais lineares e **sem EPG**. Cada entrada traz `tvg-type=\"movie\"`/`\"series\"` e `group-title` reconhecidos por apps compatíveis (como o Saimo TV) para preencher a seção **Filmes e Séries**; nas listas gerais de Filmes e Séries o `group-title` já vem agrupado por gênero (ex.: `Filmes - Ação`, `Séries - Drama`).",
            "",
            f"- **Lista completa unificada:** {comp['entradas']} entradas ({vod.get('total_filmes', comp.get('filmes', 0))} filmes/especiais e {vod.get('total_episodios', comp.get('episodios', 0))} episódios de séries, {vod.get('total_conteudos', comp.get('conteudos', 0))} títulos)",
            "",
            "```text",
            comp["url_raw"],
            "```",
            "",
            "- **Por categoria (listas unificadas, todas as fontes):**",
        ]
        for cat in vod["categorias"]:
            por_fonte = ", ".join(
                f"{VOD_FONTE_NOMES.get(p.get('id'), p.get('id'))}: {p.get('entradas', 0)}"
                for p in cat.get("por_fonte") or []
            )
            sufixo = f" [{por_fonte}]" if por_fonte else ""
            linhas_vod.append(
                f"  - **{cat['nome']}** ({cat['entradas']} entradas{sufixo}) — {cat['url_raw']}"
            )
            subcats = [sc for sc in cat.get("subcategorias") or [] if isinstance(sc, dict) and sc.get("url_raw")]
            if subcats:
                linhas_vod.append(f"    - **Subcategorias por gênero de {cat['nome']}:**")
                for sc in subcats:
                    linhas_vod.append(
                        f"      - **{sc['nome']}** ({sc['entradas']} entradas) — {sc['url_raw']}"
                    )
        if fontes:
            linhas_vod += ["", "- **Por fonte (lista completa de cada uma):**"]
            for fonte in fontes:
                linhas_vod.append(
                    f"  - **{fonte.get('nome')}** — {fonte.get('entradas', 0)} entradas "
                    f"({fonte.get('filmes', 0)} filmes + {fonte.get('episodios', 0)} episódios, "
                    f"{fonte.get('conteudos', 0)} títulos; {fonte.get('idiomas', '')}; "
                    f"{fonte.get('licenca', '')}) — {fonte.get('url_raw')} · site: {fonte.get('url', '')}"
                )
            ebc_cats = next(
                (f.get("categorias") or [] for f in fontes if f.get("id") == "ebc"), []
            )
            if ebc_cats:
                linhas_vod += ["", "- **TV Brasil Play (EBC) por categoria (compatibilidade):**"]
                for cat in ebc_cats:
                    linhas_vod.append(
                        f"  - **{cat['nome']}** ({cat['entradas']} entradas) — {cat['url_raw']}"
                    )
        linhas_vod += [
            f"- Todos os links e botões de copiar: seção “Filmes e Séries sob demanda (VOD)” em {PAGES_URL}#vod",
            f"- Índice JSON: {PAGES_URL}listas.json (campo `vod`)",
            "- Observações: a EBC usa streams HLS oficiais (alguns títulos são restritos ao Brasil, `/geo`); a Retina Latina e o Wikimedia Commons usam MP4/WebM direto com diretiva `EXTVLCOPT` de User-Agent; Internet Archive, Wikimedia Commons e NASA trazem a licença no atributo `licenca` (domínio público, CC0 ou CC BY/BY-SA/BY-ND) e arquivos diretos (MP4/WebM). O VOD não tem EPG e não inclui fontes com links expiráveis/DRM (como o VOD da Pluto TV, cujos streams exigem token por sessão/dispositivo).",
            "- Gerado por `scripts/atualizar_vod.py`",
            "<!-- VOD:FIM -->",
        ]
        bloco_vod = "\n".join(linhas_vod) + "\n"
        padrao_vod = re.compile(r"<!-- VOD:INICIO -->.*?<!-- VOD:FIM -->\n?", re.S)
        if padrao_vod.search(conteudo):
            conteudo = padrao_vod.sub(bloco_vod, conteudo)
        else:
            # Insere antes da área internacional (ou antes de "## Estrutura").
            for marcador in ("<!-- INTERNACIONAL:INICIO -->", "\n## Estrutura"):
                if marcador in conteudo:
                    conteudo = conteudo.replace(marcador, bloco_vod + "\n" + marcador, 1)
                    break
            else:
                conteudo = conteudo.rstrip() + "\n\n" + bloco_vod
    readme.write_text(conteudo, encoding="utf-8")


def main() -> None:
    principais, categorias = coletar()
    epg = info_epg()
    internacional = info_internacional()
    vod = info_vod()
    gerar_json(principais, categorias, epg, internacional, vod)
    gerar_html(principais, categorias, epg, internacional, vod)
    gerar_readme(principais, categorias, internacional, vod)
    print(f"OK: {len(principais)} listas principais + {len(categorias)} categorias")
    print(f"Página: {PAGES_URL}")
    if epg.get("canais_com_epg"):
        print(f"EPG: {epg['entradas_com_epg']}/{epg['total_entradas_lista']} entradas de TV, {epg['total_programas']} programas")
    if vod:
        print(f"VOD: {vod.get('total_entradas', 0)} entradas em {len(vod.get('categorias') or [])} categorias")


if __name__ == "__main__":
    main()
