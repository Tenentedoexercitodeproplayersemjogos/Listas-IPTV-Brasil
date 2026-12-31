#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Gera as listas dos portais/diretórios a partir dos snapshots em `dados/portais/`.

Os 22 portais enviados pelo usuário foram coletados e normalizados em snapshots
JSON versionados no repositório (dados/portais/<portal>.json). Este script NÃO
faz requisições de rede: ele filtra, deduplica, classifica e grava as listas.

Saídas:
- listas-prontas/portais/<portal>/<portal>-completa.m3u (+ -tv, -radios, -links)
- listas-prontas/portais/por-categoria/portais-*.m3u (13 categorias)
- listas-prontas/portais/todos-os-portais.m3u
- downloads/portais-completo.zip
- dados/portais.json (índice)

Todas as listas têm cabeçalho `#EXTM3U` puro (sem EPG). O EPG do projeto
continua apenas para o Brasil e não é embutido nestas listas.
"""
from __future__ import annotations

import json
import re
import sys
import zipfile
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))

from m3u_core import (  # noqa: E402
    Entry, channel_identity, clean_channel_name, sanitize_attr, slugify,
    url_dedup_key, url_host, write_m3u,
)
from filtros import ADULT_RE, BLOCKED_HOSTS, CRED_RE, paid_hit, strip_acc  # noqa: E402
from fontes_portais import PORTAIS, PORTAIS_POR_ID  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SNAP_DIR = ROOT / "dados" / "portais"
OUT_DIR = ROOT / "listas-prontas" / "portais"
CAT_DIR = OUT_DIR / "por-categoria"
INDEX = ROOT / "dados" / "portais.json"
ZIP_PATH = ROOT / "downloads" / "portais-completo.zip"
ARQ_TODOS = OUT_DIR / "todos-os-portais.m3u"

CATEGORIAS_CANONICAS = [
    ("tv-aberta", "TV aberta, local e WebTV"),
    ("filmes", "Filmes"),
    ("series", "Séries"),
    ("novelas", "Novelas"),
    ("noticias", "Notícias e jornalismo"),
    ("esportes", "Esportes e futebol"),
    ("infantil", "Infantil, desenhos e animação"),
    ("documentarios", "Documentários, ciência e natureza"),
    ("musica", "Música"),
    ("religiao", "Religiosos"),
    ("cultura", "Cultura e educação"),
    ("variedades", "Variedades e entretenimento"),
]
CANON_SLUGS = [s for s, _ in CATEGORIAS_CANONICAS]
CANON_NOMES = dict(CATEGORIAS_CANONICAS)

# 13 listas combinadas (inclui TV ao vivo, rádios, links e as áreas temáticas).
COMBINADAS = [
    {"slug": "tv-ao-vivo", "nome": "TV ao vivo", "kinds": ["tv"]},
    {"slug": "radios", "nome": "Rádios", "kinds": ["radio"]},
    {"slug": "filmes-e-series", "nome": "Filmes, séries e novelas", "cats": ["filmes", "series", "novelas"]},
    {"slug": "noticias", "nome": "Notícias e jornalismo", "cats": ["noticias"]},
    {"slug": "esportes", "nome": "Esportes e futebol", "cats": ["esportes"]},
    {"slug": "infantil-e-animacao", "nome": "Infantil, desenhos e animação", "cats": ["infantil"]},
    {"slug": "documentarios-e-ciencia", "nome": "Documentários, ciência e natureza", "cats": ["documentarios"]},
    {"slug": "musica", "nome": "Música", "cats": ["musica"]},
    {"slug": "religiao", "nome": "Religiosos", "cats": ["religiao"]},
    {"slug": "cultura-e-educacao", "nome": "Cultura e educação", "cats": ["cultura"]},
    {"slug": "variedades-e-entretenimento", "nome": "Variedades e entretenimento", "cats": ["variedades"]},
    {"slug": "tv-aberta-e-local", "nome": "TV aberta, local e WebTV", "cats": ["tv-aberta"]},
    {"slug": "links-oficiais", "nome": "Links oficiais e portais", "kinds": ["link"]},
]

LANG_NAMES = {
    "pt": "Portuguese", "en": "English", "es": "Spanish", "fr": "French",
    "ar": "Arabic", "de": "German", "it": "Italian",
}
TIPO_ATTR = {"tv": "tv", "radio": "radio", "link": "portal"}
KIND_PRIORITY = {"tv": 0, "radio": 0, "link": 1}
CTRL_RE = re.compile(r"[\x00-\x1f\x7f]+")
# Formatos musicais com a palavra "adult" não são conteúdo adulto.
ADULT_FORMAT_RE = re.compile(
    r"^adult(?:\s+(?:contemporary|album alternative|alternative|standards|hits|rock|pop|r&b|top\s*40))?$",
    re.I,
)
SEX_RE = re.compile(r"(?<![a-z])sex(?![a-z])", re.I)
# Exceções de marcas pagas para canais locais/comunitários gratuitos que colidem com nomes de marcas pagas.
PAID_PORTAL_EXCEPTIONS_RE = re.compile(
    r"^(?:"
    r"tcm[-\s]*(?:canal\s*)?10(?:\s+(?:hd|fhd|sd))?"
    r"|tcm[-\s]*tv cabo mossor[oó]"
    r"|puc tv bahia"
    r"|viva web tv(?: ao vivo)?"
    r"|viva vida tv"
    r"|viva e eduque"
    r"|tv terra viva"
    r"|classique tv s[eé]ries(?:\s+\d+)?(?:\s+ao vivo|\s+-\s+.*)?"
    r"|tv di[aá]rio\s+(?:do sert[aã]o|macap[aá]|de santa maria|do brasil\b.*)"
    r"|tv sudoeste\s*\(rede ?tv pr\)"
    r")$",
    re.I,
)


def limpar_url(url: str) -> str:
    """Remove caracteres de controle e parâmetros de IP de URLs AMAGI/OTTera."""
    url = CTRL_RE.sub("", (url or "")).strip()
    if not url.lower().startswith(("http://", "https://")):
        return ""
    host = url_host(url)
    if any(m in host for m in ("amagi", "ottera", "now3", "playout")):
        try:
            p = urlsplit(url)
            pares = parse_qsl(p.query, keep_blank_values=True)
            limpos = [(k, v) for k, v in pares if k.lower() not in {"ip"}]
            if len(limpos) != len(pares):
                url = urlunsplit((p.scheme, p.netloc, p.path, urlencode(limpos), p.fragment))
        except ValueError:
            pass
    return url


def _texto_limpo(v, limite: int = 240) -> str:
    s = str(v or "").replace("\r", " ").replace("\n", " ")
    s = re.sub(r"\s+", " ", s).strip()
    return s[:limite]


def preparar_entrada(rec: dict, portal: dict) -> tuple[dict | None, str | None]:
    """Valida/filtra uma entrada do snapshot e devolve (registro, motivo_exclusao)."""
    nome = clean_channel_name(rec.get("name") or "")
    if not nome:
        return None, "vazio"
    url = limpar_url(rec.get("url") or "")
    if not url:
        return None, "url-invalida"
    kind = rec.get("kind") or "tv"
    if kind not in ("tv", "radio", "link"):
        kind = "tv"
    if CRED_RE.search(url):
        return None, "credenciais"
    host = url_host(url)
    if host in BLOCKED_HOSTS or host.endswith("nxplay.com.br"):
        return None, "host-bloqueado"
    raw_cats = []
    for r in rec.get("raw_categories") or []:
        r = _texto_limpo(r, 80)
        if r and r not in raw_cats:
            raw_cats.append(r)
    cats = [c for c in (rec.get("categories") or []) if c in CANON_SLUGS]
    if kind == "radio":
        cats = [c for c in cats if c not in ("tv-aberta", "filmes", "series", "novelas")]
    cats = list(dict.fromkeys(cats))
    if not cats:
        cats = ["musica"] if kind == "radio" else ["variedades"]
    cats_adulto = " ".join(c for c in raw_cats if not ADULT_FORMAT_RE.match(c.strip()))
    if ADULT_RE.search(nome) or SEX_RE.search(nome) or ADULT_RE.search(cats_adulto):
        return None, "adulto"
    # Marcas pagas: apenas TV/links de agregadores; rádios (BandNews FM, Rádio Globo,
    # Rádio Disney, Jovem Pan News etc.) são estações gratuitas e não entram no filtro de TV paga.
    if portal.get("tipo") == "agregador" and kind != "radio":
        nome_norm = strip_acc(nome).strip()
        excecao = bool(PAID_PORTAL_EXCEPTIONS_RE.match(nome_norm))
        # Stream oficial da Band News (AMAGI) incluído a partir do VidKS TV.
        if portal.get("id") == "vidks" and kind == "tv" and nome_norm == "band news":
            excecao = True
        if not excecao:
            pago = paid_hit(Entry(name=nome, url=url))
            if pago:
                return None, f"pago:{pago}"
    logo = _texto_limpo(rec.get("logo") or "", 500)
    if not logo.lower().startswith(("http://", "https://")):
        logo = ""
    site = _texto_limpo(rec.get("site") or "", 500)
    if not site.lower().startswith(("http://", "https://")):
        site = ""
    country = (str(rec.get("country") or "BR").strip().upper() or "BR")[:2]
    language = (str(rec.get("language") or "pt").strip().lower() or "pt")[:2]
    return {
        "name": nome,
        "url": url,
        "kind": kind,
        "categories": cats,
        "raw_categories": raw_cats[:8],
        "logo": logo,
        "site": site,
        "location": _texto_limpo(rec.get("location") or "", 120),
        "language": language,
        "country": country,
        "description": _texto_limpo(rec.get("description") or "", 240),
    }, None


def montar_linha(rec: dict, portal: dict) -> dict:
    cats = rec["categories"]
    grupo = CANON_NOMES.get(cats[0], "Variedades e entretenimento")
    attrs = {
        "tvg-id": slugify(rec["name"]),
        "tvg-name": sanitize_attr(rec["name"]),
        "tvg-logo": sanitize_attr(rec["logo"]),
        "group-title": sanitize_attr(grupo),
        "tvg-language": LANG_NAMES.get(rec["language"], rec["language"]),
        "tvg-country": rec["country"],
        "fonte": f"portal-{portal['id']}",
        "portal": sanitize_attr(portal["nome"]),
        "grupo-original": sanitize_attr(", ".join(rec["raw_categories"][:4]) or grupo),
        "tipo": TIPO_ATTR[rec["kind"]],
    }
    attrs = {k: v for k, v in attrs.items() if v != ""}
    return {
        "name": rec["name"], "url": rec["url"], "attrs": attrs,
        "kind": rec["kind"], "categories": cats, "portal_id": portal["id"],
        "portal_nome": portal["nome"], "scrape": rec,
    }


def dedup_linhas(rows: list[dict]) -> list[dict]:
    """Remove repetidos por URL e por identidade (channel_identity) preservando a ordem."""
    vistos_url: set[str] = set()
    vistos_id: set[str] = set()
    saida: list[dict] = []
    for row in rows:
        ukey = url_dedup_key(row["url"])
        ident = channel_identity(row["name"], radio=(row["kind"] == "radio"))
        if ukey in vistos_url or (ident and ident in vistos_id):
            continue
        vistos_url.add(ukey)
        if ident:
            vistos_id.add(ident)
        saida.append(row)
    return saida


def _limpar_saida() -> None:
    if not OUT_DIR.exists():
        return
    for arq in sorted(OUT_DIR.rglob("*"), reverse=True):
        if arq.is_file():
            arq.unlink()
        elif arq.is_dir():
            try:
                arq.rmdir()
            except OSError:
                pass


def criar_pacote_zip(indice_bytes: bytes, total_portais: int, total_unicos: int) -> int:
    ZIP_PATH.parent.mkdir(parents=True, exist_ok=True)
    leia_me = "\n".join([
        "Listas IPTV - Portais e diretórios (TV, rádios e links)",
        "=====================================================",
        "",
        f"Pacote com as listas geradas a partir de {total_portais} portais/diretórios.",
        "",
        "O que tem aqui dentro:",
        f"- todos-os-portais.m3u: M3U único com todas as entradas ({total_unicos} URLs únicas).",
        "- <portal>/<portal>-completa.m3u: lista completa de cada portal.",
        "- <portal>/<portal>-tv.m3u, -radios.m3u, -links.m3u: recortes por tipo (quando existem).",
        "- por-categoria/portais-*.m3u: 13 listas temáticas (TV ao vivo, rádios, filmes e séries, notícias, esportes, infantil, documentários, música, religião, cultura, variedades, TV aberta/local e links oficiais).",
        "- portais.json: índice com contagens, categorias e caminhos.",
        "",
        "Classificação:",
        "- tipo=tv: stream de TV; tipo=radio: stream de rádio; tipo=portal: link/página oficial do canal ou portal.",
        "- Cada entrada traz portal, fonte=portal-<id>, grupo-original e group-title (categoria canônica).",
        "- Cabeçalho #EXTM3U puro: estas listas NÃO têm EPG embutido; o EPG do projeto é apenas do Brasil.",
        "- Fontes públicas/legais; conteúdo adulto, credenciais, hosts bloqueados e marcas pagas em fontes agregadoras foram filtrados.",
        "",
        "Como usar:",
        "- No celular/PC, extraia o ZIP e importe no player a lista do portal, da categoria ou todos-os-portais.m3u.",
        "- Ou copie a URL de uma lista direto da página do projeto (botão Copiar).",
        "",
        "Site: https://tenentedoexercitodeproplayersemjogos.github.io/Listas-IPTV-Brasil/#portais",
        "Repositório: https://github.com/Tenentedoexercitodeproplayersemjogos/Listas-IPTV-Brasil",
        "",
    ]).encode("utf-8")
    tmp = ZIP_PATH.with_suffix(".tmp")
    with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        def add_bytes(nome: str, data: bytes) -> None:
            zi = zipfile.ZipInfo(nome, date_time=(2020, 1, 1, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o644 << 16
            zf.writestr(zi, data)

        add_bytes("LEIA-ME.txt", leia_me)
        add_bytes("portais.json", indice_bytes)
        for arq in sorted(OUT_DIR.rglob("*.m3u")):
            add_bytes("portais/" + arq.relative_to(OUT_DIR).as_posix(), arq.read_bytes())
    tmp.replace(ZIP_PATH)
    return ZIP_PATH.stat().st_size


def _upsert_bloco(caminho: Path, inicio: str, fim: str, bloco: str) -> None:
    """Substitui (ou acrescenta) um bloco marcado no fim do documento."""
    texto = caminho.read_text(encoding="utf-8") if caminho.is_file() else ""
    padrao = re.compile(re.escape(inicio) + r".*?" + re.escape(fim) + r"\n?", re.S)
    if padrao.search(texto):
        texto = padrao.sub(lambda _m: bloco + "\n", texto)
    else:
        texto = texto.rstrip() + "\n\n" + bloco + "\n"
    caminho.write_text(texto, encoding="utf-8")


def atualizar_documentos(indice: dict) -> None:
    """Mantém CATALOGO.md, RELATORIO e FONTES com a seção de portais sempre atualizada.

    O `atualizar_listas_br.py` regrava esses arquivos a cada execução; por isso a
    seção é acrescentada/atualizada aqui (o workflow roda este script depois).
    """
    portais = indice.get("portais") or []
    categorias = indice.get("categorias") or []
    inicio, fim = "<!-- PORTAIS:INICIO -->", "<!-- PORTAIS:FIM -->"

    linhas_cat = [
        inicio,
        f"## Portais e Diretórios ({indice.get('total_portais', 0)} fontes)",
        "",
        "Canais e links coletados de portais/diretórios públicos e legais, com snapshots versionados em `dados/portais/*.json`. "
        "Gerado por `scripts/atualizar_portais.py`; todas as listas têm cabeçalho `#EXTM3U` puro (sem EPG).",
        "",
        f"- **Entradas por portal**: {indice.get('total_entradas', 0)} ({indice.get('total_tv', 0)} TV, {indice.get('total_radios', 0)} rádios, {indice.get('total_links', 0)} links)",
        f"- **Entradas únicas no M3U geral**: {indice.get('total_unicos', 0)} (dedup por URL e identidade)",
        f"- **M3U único**: `{indice.get('caminho_todos', '')}`",
        f"- **ZIP**: `{indice.get('caminho_zip', '')}`",
        "",
        "| Portal | Tipo | Entradas | TV | Rádios | Links | Site |",
        "|--------|------|----------|----|--------|-------|------|",
    ]
    for p in portais:
        linhas_cat.append(
            f"| {p['nome']} | {p['tipo']} | {p['canais']} | {p['tv']} | {p['radios']} | {p['links']} | {p['site']} |"
        )
    linhas_cat += [
        "",
        f"### Listas por categoria ({len(categorias)})",
        "",
        "| Categoria | Arquivo | Entradas |",
        "|-----------|---------|----------|",
    ]
    for c in categorias:
        linhas_cat.append(f"| {c['nome']} | `{c['caminho']}` | {c['canais']} |")
    linhas_cat += [
        "",
        "### Listas por portal",
        "",
        "- `listas-prontas/portais/<portal>/<portal>-completa.m3u`",
        "- `listas-prontas/portais/<portal>/<portal>-tv.m3u`, `-radios.m3u`, `-links.m3u` (quando existem entradas do tipo)",
        "- `listas-prontas/portais/por-categoria/portais-*.m3u` (13 listas temáticas)",
        "",
        "Cada entrada traz `portal`, `fonte=portal-<id>`, `grupo-original`, `group-title` (categoria canônica) e `tipo` (`tv`, `radio` ou `portal` para links).",
        fim,
    ]
    _upsert_bloco(ROOT / "CATALOGO.md", inicio, fim, "\n".join(linhas_cat))

    linhas_rel = [
        inicio,
        "## Portais e Diretórios (22 fontes)",
        "",
        f"- **Portais processados**: {indice.get('total_portais', 0)} (snapshots em `dados/portais/*.json`, coleta de 2026-12-31)",
        f"- **Entradas brutas nos snapshots**: {indice.get('entradas_brutas', 0)}",
        f"- **Entradas após filtros**: {indice.get('total_entradas', 0)} ({indice.get('total_tv', 0)} TV, {indice.get('total_radios', 0)} rádios, {indice.get('total_links', 0)} links)",
        f"- **Entradas únicas no M3U geral**: {indice.get('total_unicos', 0)}",
        "",
        "| Portal | Tipo | Entradas | TV | Rádios | Links | Filtrados |",
        "|--------|------|----------|----|--------|-------|-----------|",
    ]
    for p in portais:
        filt = ", ".join(f"{k}: {v}" for k, v in (p.get("filtrados") or {}).items()) or "—"
        linhas_rel.append(
            f"| {p['nome']} | {p['tipo']} | {p['canais']} | {p['tv']} | {p['radios']} | {p['links']} | {filt} |"
        )
    linhas_rel += [
        "",
        "### Critérios e deduplicação",
        "",
        "- **Fontes públicas/legais**: portais e diretórios com streams/players públicos; entradas sem stream direto entram como link oficial (`tipo=portal`).",
        "- **Filtros**: conteúdo adulto (`ADULT_RE`, ignorando formatos musicais como Adult Contemporary), credenciais (`CRED_RE`), hosts bloqueados (`BLOCKED_HOSTS`, inclusive `nxplay.com.br`) e marcas pagas (`paid_hit`) aplicadas a TV/links dos portais do tipo `agregador` (rádios ficam fora do filtro de TV paga; canais locais gratuitos homônimos têm exceção explícita).",
        "- **Runtime**: removidos parâmetros de IP (`ip=`) e metadados de dispositivo/região das URLs AMAGI/OTTera.",
        "- **Deduplicação por portal**: URL normalizada + identidade (`channel_identity`), preferindo streams a links do mesmo canal.",
        "- **Deduplicação combinada**: URL normalizada + identidade, com streams antes de links; o M3U único tem "
        f"{indice.get('total_unicos', 0)} entradas únicas.",
        "- **Sem EPG embutido**: todas as listas de portais usam `#EXTM3U` puro.",
        fim,
    ]
    _upsert_bloco(ROOT / "RELATORIO-DAS-LISTAS.md", inicio, fim, "\n".join(linhas_rel))

    linhas_fontes = [
        inicio,
        "## Portais e Diretórios — observações e limitações",
        "",
        "- **LG Channels**: a lineup Brasil tem 226 canais em 11 categorias, mas a API pública web não expõe `mediaStaticUrl`; o portal entra como link oficial (`tipo=portal`).",
        "- **VidKS TV**: o site apresentou bloqueio Cloudflare (403/limite) durante a coleta; os canais listados na página inicial entram como link do player oficial e o stream oficial da Band News (AMAGI) foi incluído como TV (backup nxplay descartado).",
        "- **CXTv**: das 724 páginas de canal listadas, 103 responderam 200 e 621 responderam 403 durante a coleta; canais com stream direto entram como TV e os demais como link da página do canal.",
        "- **Streema**: coletadas as 600 primeiras estações brasileiras (20 páginas); o site limitou as páginas seguintes. O diretório completo tem 14.816 estações do Brasil.",
        "- **myTuner Radio**: coletadas as 900 primeiras estações (15 páginas de 60) das 7.059 do diretório Brasil; o restante continua disponível no portal.",
        "- **Runtime**: URLs OTTera/AMAGI tiveram parâmetros de IP/dispositivo removidos.",
        "- **Links de portais**: SBT, MinasPlay, A12/TV Aparecida, Canção Nova, Rede Vida, LG Channels e parte de VidKS/CXTv entram como link oficial/player, não como stream direto.",
        "- **Disponibilidade**: streams de agregadores podem mudar ou sair do ar sem aviso; a curadoria remove marcas pagas em agregadores, conteúdo adulto, credenciais e hosts bloqueados conhecidos.",
        fim,
    ]
    _upsert_bloco(ROOT / "FONTES-NAO-INCLUIDAS.md", inicio, fim, "\n".join(linhas_fontes))


def main() -> int:
    print("=== Atualizando listas dos portais e diretórios ===")
    _limpar_saida()

    portais_out = []
    entradas_globais: list[tuple[int, dict]] = []
    total_tv = total_radio = total_link = 0
    total_bruto = 0
    for ordem, portal in enumerate(PORTAIS):
        pid = portal["id"]
        snap_path = SNAP_DIR / f"{pid}.json"
        if not snap_path.is_file():
            print(f"  [aviso] snapshot ausente: {snap_path.relative_to(ROOT)}")
            continue
        try:
            snap = json.loads(snap_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            print(f"  [erro] snapshot inválido {pid}: {exc}")
            continue
        brutas = snap.get("entradas") or []
        aceitas: list[dict] = []
        bloqueios: Counter = Counter()
        for rec in brutas:
            ok, motivo = preparar_entrada(rec, portal)
            if motivo:
                bloqueios[motivo.split(":", 1)[0]] += 1
                continue
            aceitas.append(ok)
        # Streams primeiro (para que link do mesmo canal não vença o stream), depois por nome.
        aceitas.sort(key=lambda r: (KIND_PRIORITY[r["kind"]], r["name"].casefold()))
        linhas = [montar_linha(r, portal) for r in aceitas]
        linhas = dedup_linhas(linhas)

        dir_portal = OUT_DIR / pid
        dir_portal.mkdir(parents=True, exist_ok=True)
        arquivos: dict[str, str] = {}

        def gravar(chave: str, nome_arq: str, subset: list[dict], minimo: int = 1) -> None:
            if len(subset) < minimo:
                return
            caminho = dir_portal / nome_arq
            write_m3u(caminho, subset)
            arquivos[chave] = caminho.relative_to(ROOT).as_posix()

        gravar("completa", f"{pid}-completa.m3u", linhas)
        por_tipo = {
            "tv": [r for r in linhas if r["kind"] == "tv"],
            "radios": [r for r in linhas if r["kind"] == "radio"],
            "links": [r for r in linhas if r["kind"] == "link"],
        }
        gravar("tv", f"{pid}-tv.m3u", por_tipo["tv"])
        gravar("radios", f"{pid}-radios.m3u", por_tipo["radios"])
        gravar("links", f"{pid}-links.m3u", por_tipo["links"])

        cat_counts = Counter(c for r in linhas for c in r["categories"])
        n_tv = len(por_tipo["tv"])
        n_radio = len(por_tipo["radios"])
        n_link = len(por_tipo["links"])
        total_bruto += len(brutas)
        total_tv += n_tv
        total_radio += n_radio
        total_link += n_link
        for row in linhas:
            entradas_globais.append((ordem, row))
        portais_out.append({
            "id": pid,
            "nome": portal["nome"],
            "site": portal["site"],
            "url_fonte": portal["url_fonte"],
            "tipo": portal["tipo"],
            "descricao": portal["descricao"],
            "coletado_em": snap.get("coletado_em"),
            "arquivo": f"{pid}-completa.m3u",
            "caminho": arquivos.get("completa"),
            "arquivos": arquivos,
            "canais": len(linhas),
            "tv": n_tv,
            "radios": n_radio,
            "links": n_link,
            "categorias": {s: cat_counts.get(s, 0) for s in CANON_SLUGS if cat_counts.get(s)},
            "filtrados": dict(sorted(bloqueios.items())),
        })
        print(f"  {pid:12s} {len(linhas):4d} entradas (tv {n_tv}, rádio {n_radio}, link {n_link})"
              + (f" — {len(brutas) - len(aceitas)} filtradas" if len(aceitas) != len(brutas) else ""))

    if not entradas_globais:
        print("AVISO: nenhum snapshot disponível; nada gerado.")
        return 0

    # Ordena para as listas combinadas: streams antes de links, depois portal e nome.
    entradas_globais.sort(key=lambda it: (KIND_PRIORITY[it[1]["kind"]], it[0], it[1]["name"].casefold()))

    # 13 listas por categoria/grupo.
    categorias_out = []
    for grupo in COMBINADAS:
        selecionadas = []
        for _ordem, row in entradas_globais:
            if "kinds" in grupo and row["kind"] in grupo["kinds"]:
                selecionadas.append(row)
            elif "cats" in grupo and any(c in grupo["cats"] for c in row["categories"]):
                selecionadas.append(row)
        unicas = dedup_linhas(selecionadas)
        if not unicas:
            continue
        arquivo = f"portais-{grupo['slug']}.m3u"
        caminho = CAT_DIR / arquivo
        write_m3u(caminho, unicas)
        categorias_out.append({
            "slug": grupo["slug"],
            "nome": grupo["nome"],
            "arquivo": arquivo,
            "caminho": caminho.relative_to(ROOT).as_posix(),
            "canais": len(unicas),
        })
        print(f"  categoria {grupo['slug']:30s} {len(unicas):4d} entradas")

    todas = dedup_linhas([row for _ordem, row in entradas_globais])
    write_m3u(ARQ_TODOS, todas)

    indice = {
        "gerado_em": datetime.now(timezone(timedelta(hours=-3))).strftime("%Y-%m-%d"),
        "titulo": "Portais e diretórios (TV, rádios e links)",
        "total_portais": len(portais_out),
        "total_entradas": total_tv + total_radio + total_link,
        "total_tv": total_tv,
        "total_radios": total_radio,
        "total_links": total_link,
        "total_unicos": len(todas),
        "entradas_brutas": total_bruto,
        "arquivo_todos": ARQ_TODOS.name,
        "caminho_todos": ARQ_TODOS.relative_to(ROOT).as_posix(),
        "arquivo_zip": ZIP_PATH.relative_to(ROOT).as_posix(),
        "caminho_zip": ZIP_PATH.relative_to(ROOT).as_posix(),
        "categorias_canonicas": [{"slug": s, "nome": n} for s, n in CATEGORIAS_CANONICAS],
        "portais": portais_out,
        "categorias": categorias_out,
    }
    indice_bytes = (json.dumps(indice, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    indice["tamanho_zip_bytes"] = criar_pacote_zip(indice_bytes, len(portais_out), len(todas))
    INDEX.write_text(json.dumps(indice, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    atualizar_documentos(indice)
    print(f"OK: {len(portais_out)} portais, {len(todas)} entradas únicas em todos-os-portais.m3u")
    print(f"ZIP: {ZIP_PATH.relative_to(ROOT)} ({indice['tamanho_zip_bytes']} bytes)")
    print(f"Índice: {INDEX.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
