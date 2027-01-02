#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Pipeline apenas PT-BR: listas brasileiras em português (streams diretos + portais)."""
from __future__ import annotations

import json
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from m3u_core import (
    Entry, parse_m3u_file, write_m3u, clean_channel_name, channel_identity,
    normalize_url, url_dedup_key, is_direct_stream, is_youtube, sanitize_attr, url_host,
    EPG_HEADER, EPG_URL, EPG_GZ_URL, EPG_COBERTURA_URL, PAGES_URL
)
from filtros import br_mixed_reason, RADIO_FM_RE
from fontes_manifesto import ARQUIVOS, REPOS, FONTES_EXCLUIDAS, FONTES_VOD_EXCLUIDAS, FERRAMENTAS, EPG_RECURSOS, EPG_ENDPOINTS, DATA_COLETA
import fontes_descobertas as fd

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "dados" / "cache"
FONTES_DIR = ROOT / "fontes"
LISTAS_DIR = ROOT / "listas-prontas"
CAT_DIR = LISTAS_DIR / "por-categoria"
COM_EPG_DIR = LISTAS_DIR / "com-epg"
COM_EPG_CAT_DIR = COM_EPG_DIR / "por-categoria"
DADOS_DIR = ROOT / "dados"
FERR_DIR = ROOT / "ferramentas"

for d in [FONTES_DIR / "brasil", FONTES_DIR / "brasil" / "legado",
          LISTAS_DIR, CAT_DIR, COM_EPG_DIR, COM_EPG_CAT_DIR, DADOS_DIR, FERR_DIR]:
    d.mkdir(parents=True, exist_ok=True)


# Ordem dos blocos de group-title na Lista Completa (TV e depois rádios).
ORDEM_GRUPOS_TV = [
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
RADIOS_GENEROS = [
    ("musica", "Música"),
    ("noticias", "Notícias"),
    ("religiosas", "Religiosas"),
    ("esportes", "Esportes"),
    ("cultura-educacao", "Cultura e Educação"),
    ("variedades", "Variedades"),
    ("outros", "Outros"),
]
ORDEM_GRUPOS_RADIO = [f"Rádios - {nome}" for _, nome in RADIOS_GENEROS]
GRUPOS_RADIO = set(ORDEM_GRUPOS_RADIO)
ORDEM_GRUPOS_COMPLETA = ORDEM_GRUPOS_TV + ORDEM_GRUPOS_RADIO
ORDEM_GRUPOS_COMPLETA_INDEX = {g: i for i, g in enumerate(ORDEM_GRUPOS_COMPLETA)}
ORDEM_GRUPOS_RADIO_INDEX = {g: i for i, g in enumerate(ORDEM_GRUPOS_RADIO)}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

@dataclass
class ProcessedSource:
    chave: str
    nome: str
    entries: list[Entry] = field(default_factory=list)
    kept: list[Entry] = field(default_factory=list)
    rejected: list[tuple[Entry, str]] = field(default_factory=list)
    tipo: str = "estrita"
    meta: dict = field(default_factory=dict)

    def filter_br_mixed(self):
        self.kept = []
        self.rejected = []
        for e in self.entries:
            r = br_mixed_reason(e)
            if r:
                self.rejected.append((e, r))
            else:
                self.kept.append(e)


def load_source(chave: str, arquivo: dict) -> ProcessedSource:
    repo_key = arquivo["repo"]
    repo = REPOS.get(repo_key, {})
    cache_file = CACHE / arquivo["cache"]
    entries = parse_m3u_file(cache_file)
    tipo = repo.get("tipo", "desconhecido")
    ps = ProcessedSource(chave=chave, nome=repo_key, entries=entries, tipo=tipo)
    return ps


def load_discovered_sources(sources: dict) -> None:
    """Carrega as fontes aprovadas pela descoberta automática como fontes mistas.

    O manifesto `dados/fontes_descobertas.json` é gerado por
    `scripts/descobrir_fontes.py`; cada fonte aceita tem um cache em
    `dados/cache/` baixado por `scripts/coletar_fontes.py`. As entradas passam
    pelo mesmo filtro estrito da descoberta (sem credenciais, adulto, hosts
    bloqueados, marcas pagas, VOD ou conteúdo fora do idioma/país).
    """
    manifesto = fd.carregar_manifesto()
    for fonte in manifesto.get("fontes") or []:
        if not isinstance(fonte, dict):
            continue
        chave = str(fonte.get("chave") or "").strip()
        cache = Path(str(fonte.get("cache") or "")).name
        if not chave or not cache or chave in sources:
            continue
        caminho = CACHE / cache
        if not caminho.is_file():
            print(f"  [aviso] fonte descoberta {chave}: cache ausente ({cache}); ignorada")
            continue
        try:
            entries = parse_m3u_file(caminho)
        except Exception as exc:  # noqa: BLE001
            print(f"  [aviso] fonte descoberta {chave}: M3U inválido ({exc}); ignorada")
            continue
        ps = ProcessedSource(
            chave=chave,
            nome=str(fonte.get("repo") or "descoberta"),
            entries=entries,
            tipo="mista",
            meta={
                "url": str(fonte.get("url_repo") or ""),
                "estrelas": fonte.get("estrelas", "?"),
                "licenca": fonte.get("licenca") or "?",
                "commit": "automático",
                "data_commit": fonte.get("data_commit") or "?",
                "descricao": str(fonte.get("descricao") or ""),
                "descoberta": True,
            },
        )
        ps.kept = []
        ps.rejected = []
        for e in entries:
            motivo = fd.motivo_rejeicao_descoberta(e)
            if motivo:
                ps.rejected.append((e, motivo))
            else:
                ps.kept.append(e)
        sources[chave] = ps
        print(f"Loaded {chave} (descoberta): {len(entries)} entries -> {len(ps.kept)} mantidas")


def _chaves_descobertas(sources: dict) -> list[str]:
    return sorted(k for k, v in sources.items() if isinstance(v.meta, dict) and v.meta.get("descoberta"))


def deduplicate(pool: list[tuple[Entry, str]], source_priority: dict[str, int]) -> list[Entry]:
    """Deduplica por URL e por identidade de canal, mantendo a fonte prioritária."""
    seen_url: dict[str, tuple[Entry, str]] = {}
    seen_id: dict[str, tuple[Entry, str]] = {}
    result: list[Entry] = []
    for e, fonte in pool:
        ukey = url_dedup_key(e.url)
        if ukey in seen_url:
            existing, existing_fonte = seen_url[ukey]
            if source_priority.get(fonte, 99) < source_priority.get(existing_fonte, 99):
                seen_url[ukey] = (e, fonte)
                seen_id[channel_identity(e.name)] = (e, fonte)
                for i, r in enumerate(result):
                    if url_dedup_key(r.url) == ukey:
                        result[i] = e
                        break
            continue
        ident = channel_identity(e.name)
        if ident in seen_id:
            existing, existing_fonte = seen_id[ident]
            if source_priority.get(fonte, 99) < source_priority.get(existing_fonte, 99):
                seen_id[ident] = (e, fonte)
                seen_url[ukey] = (e, fonte)
                for i, r in enumerate(result):
                    if channel_identity(r.name) == ident:
                        result[i] = e
                        break
            continue
        seen_url[ukey] = (e, fonte)
        seen_id[ident] = (e, fonte)
        result.append(e)
    return result


def apply_tve_rs_override(entries: list[Entry]) -> list[Entry]:
    out = []
    for e in entries:
        if url_dedup_key(e.url) == "streaming.procergs.com.br:1935/tve/stve/playlist.m3u8":
            e = Entry(
                name="TVE RS",
                url=e.url,
                attrs={**e.attrs, "tvg-name": "TVE RS", "tvg-id": "tve-rs"},
                duration=e.duration,
                directives=e.directives,
                raw_extinf=e.raw_extinf,
                line_no=e.line_no
            )
        out.append(e)
    return out


def enrich_entry(e: Entry, fonte: str, grupo_original: str, tipo: str = "stream") -> dict:
    name = clean_channel_name(e.name)
    attrs = {
        "tvg-id": sanitize_attr(e.get("tvg-id", slugify(name))),
        "tvg-name": sanitize_attr(name),
        "tvg-logo": sanitize_attr(e.get("tvg-logo", "")),
        "group-title": sanitize_attr(grupo_original),
        "tvg-language": "Portuguese",
        "tvg-country": "BR",
        "fonte": fonte,
        "grupo-original": grupo_original,
        "tipo": tipo,
    }
    attrs = {k: v for k, v in attrs.items() if v}
    return {"name": name, "url": e.url, "attrs": attrs,
            "directives": list(e.directives or [])}


def slugify(s: str) -> str:
    s = (s or "").lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s or "canal"


# ---------------------------------------------------------------------------
# Processamento apenas fontes BR
# ---------------------------------------------------------------------------

def process_br_sources() -> dict[str, ProcessedSource]:
    sources = {}
    
    # Apenas arquivos do Brasil
    br_arquivos = [a for a in ARQUIVOS if a["chave"].startswith(("curadoria-", "bitinfinitus-br", "iptv-com-brasil",
                                                                   "free-tv-brasil", "ezebrdev-",
                                                                   "helenfernanda-", "samuelsantos-",
                                                                   "barretospti-", "0uand-brasil",
                                                                   "nexonic-brasil", "iptv-org-brasil",
                                                                   "portais-web-br", "legado-"))]
    
    for arq in br_arquivos:
        ps = load_source(arq["chave"], arq)
        sources[arq["chave"]] = ps
        print(f"Loaded {arq['chave']}: {len(ps.entries)} entries")
    
    # Fontes estritas BR
    for k in ["curadoria-publicos-br", "curadoria-regionais-br",
              "bitinfinitus-br", "iptv-com-brasil", "free-tv-brasil"]:
        ps = sources[k]
        ps.tipo = "estrita"
        ps.entries = apply_tve_rs_override(ps.entries)
        ps.kept = ps.entries[:]
        ps.rejected = []

    # Curadoria própria: valida as entradas com os mesmos filtros das fontes mistas
    for k in ["curadoria-publicos-br", "curadoria-regionais-br"]:
        sources[k].filter_br_mixed()
    
    # EzeBRdev (portais)
    ps = sources["ezebrdev-portais"]
    ps.tipo = "portais"
    ps.kept = ps.entries[:]
    ps.rejected = []
    # Portais extraídos: entram como fonte mista normal (TV + rádios; links tipo=portal descartados)
    # e passam pelos mesmos filtros das fontes comunitárias/agregadoras.
    ps = sources["portais-web-br"]
    ps.tipo = "mista"
    ps.entries = [e for e in ps.entries if (e.get("tipo") or "").lower() in ("tv", "radio")]
    # Streams de rádio que o portal marcou como TV (nome com frequência FM, ex.: Rádio Olinda FM 105.3)
    # são reclassificados para rádio antes dos filtros e da montagem das listas.
    for e in ps.entries:
        if (e.get("tipo") or "").lower() == "tv" and RADIO_FM_RE.search(e.name or ""):
            e.attrs["tipo"] = "radio"
    ps.filter_br_mixed()
    
    # Fontes mistas BR
    for k in ["helenfernanda-brasil", "samuelsantos-brasil", "barretospti-brasil",
              "0uand-brasil", "nexonic-brasil", "iptv-org-brasil"]:
        ps = sources[k]
        ps.tipo = "mista"
        if k == "helenfernanda-brasil":
            ps.entries = [e for e in ps.entries if "Brasil" in e.get("group-title", "")]
        ps.filter_br_mixed()
    
    # Legado
    for k in ["legado-joaoguidugli", "legado-jrgmayo-pluto"]:
        ps = sources[k]
        ps.tipo = "legado"
        ps.kept = ps.entries[:]
        ps.rejected = []
    
    # Fontes descobertas automaticamente (sempre tratadas como mistas)
    load_discovered_sources(sources)
    
    return sources


def write_fontes_br(sources: dict[str, ProcessedSource]):
    for k, ps in sources.items():
        if not ps.kept:
            continue
        if ps.tipo == "legado":
            out = FONTES_DIR / "brasil" / "legado" / f"{k}.m3u"
        else:
            out = FONTES_DIR / "brasil" / f"{k}.m3u"
        
        rows = []
        for e in ps.kept:
            grp = e.get("group-title", "")
            if ps.tipo == "portais":
                rows.append(enrich_entry(e, ps.chave, grp, tipo="portal"))
            elif (e.get("tipo") or "").lower() == "radio":
                rows.append(enrich_entry(e, ps.chave, grp, tipo="radio"))
            else:
                rows.append(enrich_entry(e, ps.chave, grp, tipo="stream"))
        write_m3u(out, rows)
        print(f"  Fontes: {out.relative_to(ROOT)} -> {len(rows)}")


def build_lista_oficial_br(sources: dict) -> list[dict]:
    pool = []
    src_map = {}
    src_obj = {}
    for k in ["curadoria-publicos-br", "bitinfinitus-br", "iptv-com-brasil", "free-tv-brasil"]:
        ps = sources[k]
        for e in ps.kept:
            if is_youtube(e.url):
                continue
            pool.append((e, k))
            src_map[url_dedup_key(e.url)] = k
            src_obj[id(e)] = k

    # A curadoria regional só entra na Oficial como override de URL para canais
    # que já fazem parte dela (ex.: AgroBrasil TV); não adiciona novos canais.
    ids_oficial = {channel_identity(e.name) for e, _ in pool}
    for e in sources["curadoria-regionais-br"].kept:
        if is_youtube(e.url) or channel_identity(e.name) not in ids_oficial:
            continue
        pool.append((e, "curadoria-regionais-br"))
        src_map[url_dedup_key(e.url)] = "curadoria-regionais-br"
        src_obj[id(e)] = "curadoria-regionais-br"

    priority = {"curadoria-publicos-br": 1, "curadoria-regionais-br": 2,
                "bitinfinitus-br": 3, "iptv-com-brasil": 4, "free-tv-brasil": 5}
    dedup = deduplicate(pool, priority)
    
    rows = []
    for e in dedup:
        src = src_obj.get(id(e)) or src_map.get(url_dedup_key(e.url), "desconhecido")
        rows.append(enrich_entry(e, src, e.get("group-title", "Geral"), tipo="stream"))
    return rows


def build_lista_portais_br(sources: dict) -> list[dict]:
    rows = []
    for e in sources["ezebrdev-portais"].kept:
        rows.append(enrich_entry(e, "ezebrdev-portais", e.get("group-title", "público"), tipo="portal"))
    for e in sources["free-tv-brasil"].kept:
        if is_youtube(e.url):
            rows.append(enrich_entry(e, "free-tv-brasil", e.get("group-title", "Geral"), tipo="portal"))
    return rows


def _texto_busca(texto) -> str:
    s = unicodedata.normalize("NFKD", str(texto or ""))
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    return re.sub(r"\s+", " ", s).strip()


def grupo_radio_br(nome: str, grupo_original: str) -> str:
    """Classifica uma rádio em ``Rádios - <Gênero>`` para o group-title."""
    g = _texto_busca(grupo_original)
    n = _texto_busca(clean_channel_name(nome))
    if "religio" in g or "gospel" in g or "crist" in g:
        return "Rádios - Religiosas"
    if "noticia" in g or "jornal" in g or "news" in g:
        return "Rádios - Notícias"
    if "esporte" in g or "futebol" in g or "sports" in g:
        return "Rádios - Esportes"
    if "cultura" in g or "educa" in g:
        return "Rádios - Cultura e Educação"
    if "musica" in g or "music" in g:
        return "Rádios - Música"
    if "variedade" in g or "entretenimento" in g:
        return "Rádios - Variedades"
    # Grupos genéricos ("Geral", "Brasil: rádios" etc.): tenta pelo nome.
    if any(k in n for k in ("gospel", "evangel", "catolic", "crist", "jesus", "deus",
                            "biblia", "padre", "oracao", "louvor", "igreja", "santo",
                            "santa", "radio maria", "aparecida", "cancao nova", "fonte viva")):
        return "Rádios - Religiosas"
    if any(k in n for k in ("news", "noticia", "jornal", "cnn", "bandnews")):
        return "Rádios - Notícias"
    if any(k in n for k in ("esporte", "futebol", "estadio", "tricolor", "grenal",
                            "torcida", "esportiva")):
        return "Rádios - Esportes"
    if any(k in n for k in ("cultura", "educa", "universit", "ufrgs", "faculdade",
                            "escola", "academ", "instituto")):
        return "Rádios - Cultura e Educação"
    if any(k in n for k in (" fm", " am", "web radio", "web rad", "musica", "music",
                            "rock", "pop", "samba", "pagode", "mpb", "sertanejo", "funk")):
        return "Rádios - Música"
    if "radio" in n or "radios" in n:
        return "Rádios - Variedades"
    return "Rádios - Outros"


def build_lista_completa_br(sources: dict) -> list[dict]:
    """Lista Completa: TV (Oficial + comunitárias/regionais filtradas) + rádios."""
    pool = []
    src_map = {}
    src_obj = {}
    for k in ["curadoria-publicos-br", "curadoria-regionais-br",
              "bitinfinitus-br", "iptv-com-brasil", "free-tv-brasil"]:
        ps = sources[k]
        for e in ps.kept:
            if not is_youtube(e.url):
                pool.append((e, k))
                src_map[url_dedup_key(e.url)] = k
                src_obj[id(e)] = k
    
    for k in ["helenfernanda-brasil", "samuelsantos-brasil", "barretospti-brasil",
              "0uand-brasil", "nexonic-brasil", "iptv-org-brasil", "portais-web-br"]:
        ps = sources[k]
        for e in ps.kept:
            if k == "portais-web-br" and (e.get("tipo") or "").lower() != "tv":
                continue
            if is_direct_stream(e.url) and not is_youtube(e.url):
                pool.append((e, k))
                src_map[url_dedup_key(e.url)] = k
                src_obj[id(e)] = k
    
    descobertas = _chaves_descobertas(sources)
    for k in descobertas:
        ps = sources[k]
        for e in ps.kept:
            if is_direct_stream(e.url) and not is_youtube(e.url):
                pool.append((e, k))
                src_map[url_dedup_key(e.url)] = k
                src_obj[id(e)] = k
    
    priority = {
        "curadoria-publicos-br": 0, "curadoria-regionais-br": 1,
        "bitinfinitus-br": 2, "iptv-com-brasil": 3, "free-tv-brasil": 4,
        "helenfernanda-brasil": 5, "samuelsantos-brasil": 6, "barretospti-brasil": 7,
        "0uand-brasil": 8, "nexonic-brasil": 9, "iptv-org-brasil": 10, "portais-web-br": 11
    }
    for i, k in enumerate(descobertas):
        priority[k] = 12 + i
    dedup = deduplicate(pool, priority)

    # Rádios ficam no fim da lista, com tipo="radio" e grupo por gênero
    # (ex.: "Rádios - Música", "Rádios - Notícias").
    radios = build_lista_radios_br(sources)
    radio_urls = {url_dedup_key(r["url"]) for r in radios}
    radio_ids = {channel_identity(r["name"]) for r in radios}

    rows = []
    for e in dedup:
        if url_dedup_key(e.url) in radio_urls or channel_identity(e.name) in radio_ids:
            continue
        src = src_obj.get(id(e)) or src_map.get(url_dedup_key(e.url), "desconhecido")
        grupo_original = e.get("group-title", "Geral")
        row = enrich_entry(e, src, grupo_original, tipo="stream")
        # Categoria limpa dentro da própria Lista Completa (a mesma de por-categoria/).
        row["attrs"]["group-title"] = categorize_br(
            row["name"], grupo_original, row["url"], "stream"
        )
        rows.append(row)
    for r in radios:
        rows.append({**r, "attrs": {
            **r["attrs"],
            "radio": "true",
            "type": "radio",
        }})
    # Agrupa os blocos por categoria em ordem fixa (TV por gênero e depois rádios
    # por gênero), preservando a ordem interna de prioridade das fontes.
    rows.sort(key=lambda r: ORDEM_GRUPOS_COMPLETA_INDEX.get(
        r["attrs"].get("group-title", ""), len(ORDEM_GRUPOS_COMPLETA)
    ))
    return rows


def build_lista_radios_br(sources: dict) -> list[dict]:
    pool = []
    src_map = {}
    src_obj = {}
    # Rádios do Helen
    for e in sources["helenfernanda-brasil"].kept:
        if "rádio" in e.get("group-title", "").lower() or "radio" in e.get("group-title", "").lower():
            pool.append((e, "helenfernanda-radios"))
            src_map[url_dedup_key(e.url)] = "helenfernanda-radios"
            src_obj[id(e)] = "helenfernanda-radios"
    # Catve FM / TikTok Radio das mistas
    for k in ["samuelsantos-brasil", "0uand-brasil", "barretospti-brasil", "nexonic-brasil", "iptv-org-brasil"]:
        ps = sources[k]
        for e in ps.kept:
            name = clean_channel_name(e.name).lower()
            if "catve fm" in name or "tiktok radio" in name:
                if is_direct_stream(e.url):
                    pool.append((e, k))
                    src_map[url_dedup_key(e.url)] = k
                    src_obj[id(e)] = k
    # Rádios do portais-web-br
    for e in sources["portais-web-br"].kept:
        if e.get("tipo") == "radio":
            pool.append((e, "portais-web-br"))
            src_map[url_dedup_key(e.url)] = "portais-web-br"
            src_obj[id(e)] = "portais-web-br"
    # Rádios de fontes descobertas automaticamente
    descobertas = _chaves_descobertas(sources)
    for i, k in enumerate(descobertas):
        ps = sources[k]
        for e in ps.kept:
            grupo = (e.get("group-title") or "").lower()
            nome = clean_channel_name(e.name).lower()
            if not (
                (e.get("tipo") or "").lower() == "radio"
                or "radio" in grupo or "rádio" in grupo
                or "radio" in nome or "rádio" in nome
            ):
                continue
            if is_direct_stream(e.url):
                pool.append((e, k))
                src_map[url_dedup_key(e.url)] = k
                src_obj[id(e)] = k
    
    priority = {"helenfernanda-radios": 1, "samuelsantos-brasil": 2, "0uand-brasil": 3,
                "barretospti-brasil": 4, "nexonic-brasil": 5, "iptv-org-brasil": 6, "portais-web-br": 7}
    for i, k in enumerate(descobertas):
        priority[k] = 8 + i
    dedup = deduplicate(pool, priority)
    
    rows = []
    for e in dedup:
        src = src_obj.get(id(e)) or src_map.get(url_dedup_key(e.url), "desconhecido")
        row = enrich_entry(e, src, e.get("group-title", "Rádios"), tipo="radio")
        grupo = grupo_radio_br(row["name"], row["attrs"].get("grupo-original", ""))
        row["attrs"].update({"group-title": grupo, "radio": "true", "type": "radio"})
        rows.append(row)
    rows.sort(key=lambda r: ORDEM_GRUPOS_RADIO_INDEX.get(
        r["attrs"].get("group-title", ""), len(ORDEM_GRUPOS_RADIO)
    ))
    return rows


def categorize_br(name: str, group: str, url: str, tipo: str = "stream") -> str:
    if tipo == "radio":
        return "Rádios"

    n = clean_channel_name(name).lower()
    g = (group or "").lower()
    
    if any(x in n for x in ["tve rs", "tve bahia", "tv cultura", "canal educação", "canal futura", "futura", "tve "]):
        return "TV Pública, Educativa e Cultura"
    if any(x in n for x in ["tv brasil", "canal gov", "radiobrás", "ebc"]):
        return "TV Pública, Educativa e Cultura"
    
    if any(x in n for x in ["tcm 10", "sic tv", "canal rural", "canal do boi", "agrocanal", "agrobrasil tv"]):
        return "TV Aberta, Regional e Comunitária"

    if any(x in n for x in ["tv câmara", "tv camara", "tv senado", "tv justiça", "tv justica",
                            "assembleia", "câmara", "camara", "legislativo"]):
        return "TV Legislativa e Justiça"
    
    if any(x in n for x in ["record news", "pluto tv record news", "jovem pan news", "times brasil", "veja tv",
                            "plena tv", "aratu on", "bmc news", "canal 38", "metropolitano noticias",
                            "nery tv", "tv brusque", "video news", "euronews", "sbt news"]):
        return "Notícias"
    if "notícias" in g or "noticias" in g or "news" in g:
        return "Notícias"
    
    if any(x in n for x in ["pluto tv esportes", "pfl mma", "sft combat", "sporty net",
                            "tv matic fight", "all sports", "motorvision", "ponte preta",
                            "vitrine esporte", "unique sports"]):
        return "Esportes"
    if "esportes" in g or "sports" in g or "esporte" in g:
        return "Esportes"
    
    if any(x in n for x in ["pluto tv cine", "pluto tv filmes", "pluto tv series", "pluto tv novelas",
                            "filmes suspense", "cine terror", "filmes acao", "filmes aventura",
                            "filmes comédia", "filmes drama", "filmes romance", "filmes clássicos",
                            "moviesphere", "mytime movie", "runtime", "cindie tv", "classique tv",
                            "filmelier", "tokusato", "adrenalina pura", "pluto tv bang bang",
                            "pluto tv terror", "pluto tv retro", "netmovies", "masterchef",
                            "pluto tv aliens", "pluto tv investigação", "detetives médicos",
                            "pronto socorro", "pluto tv misterios", "pluto tv negocio",
                            "pluto tv policial", "pluto tv ficção", "pluto tv anime"]):
        return "Filmes e Séries"
    if any(x in g for x in ["filmes", "movies", "séries", "series", "cinema"]):
        return "Filmes e Séries"
    
    if any(x in n for x in ["pluto tv kids", "pluto tv junior", "pluto tv anime", "bob esponja",
                            "oggy", "naruto", "tokusato", "turma da mônica", "dora", "beyblade",
                            "boruto", "death note", "pokemon", "yu-gi-oh", "one piece",
                            "canal 29", "xtreme tv", "toon googles", "toon goggles",
                            "pluto tv desenhos", "pluto tv clássicos"]):
        return "Infantil e Animação"
    if any(x in g for x in ["infantil", "kids", "animação", "animation", "infantil"]):
        return "Infantil e Animação"
    
    if any(x in n for x in ["pluto tv natureza", "pluto tv animais", "pluto tv investigação",
                            "detetives médicos", "naturetime", "pluto tv historia", "pluto tv paisagens",
                            "pluto tv vida real", "space today", "pluto tv mistérios",
                            "demand africa", "pluto tv documentário"]):
        return "Documentários e Natureza"
    if any(x in g for x in ["documentários", "documentary", "documentarios", "educativos"]):
        return "Documentários e Natureza"
    
    if any(x in n for x in ["trace brazuca", "trace toca", "pluto tv shows", "pluto tv música",
                            "kpoptv", "lamore rock", "pluto tv stingray", "catve fm", "tiktok radio",
                            "radio", "fm ", "kpop"]):
        return "Música"
    if any(x in g for x in ["música", "music", "radio", "radios", "rádios"]):
        return "Música"
    
    if any(x in n for x in ["evangelizar", "novo tempo", "rede gospel", "rede século", "rede super",
                            "rede vida", "tv aparecida", "tv pai eterno", "tv maná", "sbnglobal",
                            "tenda tv", "maanaim", "impd", "plenitude", "rit tv", "despertar tv",
                            "gospel cartoon", "gospel movie", "kuriakos", "canção nova", "cana nova"]):
        return "Religioso"
    if any(x in g for x in ["religioso", "cristianismo", "religious", "igreja"]):
        return "Religioso"
    
    if any(x in n for x in ["pluto tv retro", "pluto tv canais", "pluto tv canal", "pluto tv viagens",
                            "pluto tv cozinha", "pluto tv variedades", "astral tv", "bem melhor",
                            "u miss tv", "viajando", "pet lovers", "nosey escândalos", "masterchef brasil",
                            "geekdot", "locomotion", "fora tedio", "tv max", "tv caravelas",
                            "bem mais tv", "central tv", "coletiva tv", "com brasil", "d+ tv",
                            "istv", "ngt", "nova era", "primer tv", "record", "rede brasil",
                            "rede sptv", "rede tv", "rede utv", "sbt", "sol brasil", "top mix",
                            "tv a folha", "tv cnb", "tv galega", "tv gramado", "tv grande natal",
                            "tv marchetti", "tv metropole", "tv nova nordeste", "tvs surubim",
                            "wtj tv", "zoom", "sou tv", "adesso tv", "amazon sat", "araruna tv",
                            "boas novas", "canal 25", "canal fdr", "conecta mais", "elemental",
                            "elytv", "eutv", "fala litoral", "fonte tv", "l!ke", "mais um",
                            "play tv", "rbatv", "rede meio norte", "rede sbc", "rede tv mais",
                            "rede tv parana", "sbt interior", "sbt nacional", "tv critica",
                            "tv aldeia", "tv aliança", "tv alternativa", "tv arapuan",
                            "tv birigui", "tv brasil oeste", "tv cajui", "tv cidade verde",
                            "tv clube", "tv cultura", "tv destak", "tv difusao", "tv encontro",
                            "tv gazeta", "tv guara", "tv guarapari", "tv interlagos", "tv mais marica",
                            "tv marajoara", "tv mega brejo", "tv metropole", "tv passo fundo",
                            "tv petropolis", "tv profissao", "tv sao raimundo", "tv show fortaleza",
                            "tv tercio anjo", "tv vicosa", "tv vila real", "tv zoom", "tv+pet",
                            "tvcom df", "tvcom maceio", "tvitap", "tvlatina", "tvmatic", "tvnbn",
                            "uma tv", "unisul", "unitv", "vrt channel", "zoom"]):
        return "Entretenimento e Variedades"
    if any(x in g for x in ["variedades", "geral", "general", "entretenimento", "entertainment"]):
        return "Entretenimento e Variedades"
    
    if any(x in n for x in ["tv ", "canal ", "rede ", "band ", "record", "sbt", "cultura"]):
        return "TV Aberta, Regional e Comunitária"
    
    return "Outros"


def slug_categoria(titulo: str) -> str:
    """Slug legível para o arquivo da categoria (sem acentos)."""
    s = unicodedata.normalize("NFKD", titulo or "")
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s or "outros"


def write_categorized_lists(rows: list[dict], base_name: str):
    by_cat = defaultdict(list)
    for r in rows:
        cat = categorize_br(
            r["name"], r["attrs"].get("grupo-original", ""), r["url"],
            r["attrs"].get("tipo", "stream"),
        )
        by_cat[cat].append(r)

    gerados = set()
    for cat, cat_rows in sorted(by_cat.items()):
        if not cat_rows:
            continue
        safe = slug_categoria(cat)
        out = CAT_DIR / f"{base_name}-{safe}.m3u"
        # Padrão: sem EPG no cabeçalho (o usuário escolhe o guia no player).
        write_m3u(out, cat_rows)
        # Versão opcional com o EPG do projeto embutido no cabeçalho.
        write_m3u(COM_EPG_CAT_DIR / out.name, cat_rows, header=EPG_HEADER)
        gerados.add(out.name)
        print(f"  Categoria: {cat} -> {len(cat_rows)}")

    # Remove listas de categoria antigas (ex.: sobras de renomeações/remoções).
    for diretorio in (CAT_DIR, COM_EPG_CAT_DIR):
        for antigo in sorted(diretorio.glob("*.m3u")):
            if antigo.name not in gerados:
                antigo.unlink()
                print(f"  Categoria removida (obsoleta): {antigo.relative_to(LISTAS_DIR)}")


def remover_legado():
    """Remove a estrutura antiga (sem-epg/ e arquivos 'Ampliada')."""
    sem_epg = LISTAS_DIR / "sem-epg"
    if sem_epg.is_dir():
        for arq in sem_epg.glob("*.m3u"):
            arq.unlink()
        try:
            sem_epg.rmdir()
        except OSError:
            pass
    for antigo in (LISTAS_DIR / "Brasil-PT-BR-Ampliada.m3u",
                   COM_EPG_DIR / "Brasil-PT-BR-Ampliada.m3u"):
        if antigo.exists():
            antigo.unlink()


def generate_relatorio_br(sources: dict, listas: dict):
    lines = [
        "# Relatório das Listas IPTV - Brasil (PT-BR apenas)",
        f"**Data de geração:** {DATA_COLETA}",
        f"**Diretório base:** `{ROOT}`",
        "",
        "## Resumo das Listas Prontas",
        "",
    ]
    for nome, rows in listas.items():
        lines.append(f"- **{nome}.m3u**: {len(rows)} entradas")
    
    lines += [
        "",
        "## Fontes Processadas (apenas Brasil)",
        "",
        "| Fonte | Tipo | Entradas originais | Mantidas | Rejeitadas |",
        "|-------|------|-------------------|----------|------------|",
    ]
    for k, ps in sorted(sources.items()):
        if ps.kept or ps.rejected:
            lines.append(f"| {k} | {ps.tipo} | {len(ps.entries)} | {len(ps.kept)} | {len(ps.rejected)} |")
    
    lines += [
        "",
        "## EPG (Guia de Programação)",
        "",
        f"- Gerado por `scripts/gerar_epg_br.py` no workflow do GitHub Pages (sem dependências externas).",
        f"- XMLTV público: {EPG_URL} (gzip: {EPG_GZ_URL}).",
        f"- Cobertura real e lista de canais sem grade: {EPG_COBERTURA_URL}.",
        "- Lista Completa (`listas-prontas/Brasil-PT-BR-Completa.m3u`): já vem com o EPG embutido no cabeçalho `#EXTM3U url-tvg=\"...\" x-tvg-url=\"...\"` (link principal do README/site).",
        "- Demais listas padrão (Oficial, Portais, `por-categoria/`): cabeçalho `#EXTM3U` sem EPG embutido, para o usuário configurar o guia que preferir; versões com EPG ficam em `listas-prontas/com-epg/`. Os IDs do XMLTV coincidem com os `tvg-id` das listas.",
        "- O EPG não altera as listas nem inclui canais: apenas gera grade para os `tvg-id` já existentes.",
        "",
        "## Critérios de Filtragem",
        "",
        "- **Blocklist de TV paga**: marcas conhecidas (Globo/Globoplay/Globosat, SporTV, Premiere, Telecine, ESPN, Fox/Star, Disney, Cartoon Network, Nickelodeon, HBO/Max, Warner/TNT/TBS, Discovery, Paramount, AMC, Universal/Syfy, History/A&E, etc.) aplicada **somente a fontes mistas**.",
        "- **Hosts/IPs bloqueados**: 30+ IPs/hosts de restream pirata conhecidos, aplicados **somente a fontes mistas**.",
        "- **Idioma**: remove canais somente em inglês/chinês/espanhol/etc. via padrões (FOREIGN_BR_PATTERNS).",
        "- **Canais de Portugal**: remove entradas com nomes RTP/SIC/TVI/CMTV/Sport TV/Benfica TV ou tvg-id `.pt@`.",
        "- **Credenciais**: detecta URLs com `username=.../password=...` ou paths Xtream.",
        "- **Conteúdo adulto**: detecta por palavras-chave no nome/grupo.",
        "- **Fontes estritas preservadas**: bitinfinitus, iptv-com, Free-TV, EzeBRdev — mantêm suas entradas originais. A curadoria própria também é tratada como estrita, mas passa por uma checagem de sanidade com os filtros de fontes mistas.",
        "- **Portais extraídos (`portais-web-br`)**: streams de TV e rádios extraídos dos 22 portais entram como fonte mista normal (Lista Completa, categorias e rádios). Links de página (`tipo=portal`, 424 entradas) são descartados; adulto, credenciais, hosts bloqueados, marcas pagas e idioma estrangeiro são filtrados. Rádios são isentas do filtro de marcas pagas.",
        "- **Fontes descobertas automaticamente**: repositórios com licença aberta explícita, não arquivados/fork e atualizados no último ano passam por filtro estrito (sem credenciais, adulto, hosts bloqueados, marcas pagas ou VOD; mínimo de canais e de links novos). As aprovadas entram como fontes mistas na Lista Completa/categorias/rádios; as rejeitadas ficam documentadas em `FONTES-NAO-INCLUIDAS.md`.",
        "- **Recuperação automática de links**: quando uma URL falha de forma definitiva, o monitor procura nos caches de fontes legais um link alternativo do mesmo canal (mesma identidade de nome; país compatível no caso internacional), testa os candidatos e troca a URL nas listas ativas se algum responder OK, preservando `#EXTINF`/diretivas e registrando o histórico em `dados/saude_listas.json`.",
        "- **Curadoria própria (streams oficiais verificados)**: TVE Bahia (IRDEB), TVE RS (Procergs), TCM 10 HD (Mossoró/RN), SIC TV (Rondônia), Canal Rural, Canal do Boi e AgroCanal (SBA/Equipea), além do stream oficial da AgroBrasil TV (com `#EXTVLCOPT:http-referrer`). URLs conferidas em 31/12/2026. Na Oficial, a AgroBrasil TV (já listada via Free-TV) tem a URL fora do ar substituída por esse stream oficial; os demais canais regionais/agro entram apenas na Lista Completa.",
        "- **Exceções de filtro**: canais locais gratuitos com nomes parecidos com marcas pagas — TCM Canal 10 / TCM 10 HD (não é o TCM/Turner), PUC TV (Bahia/Goiás etc.), Viva Web TV, Viva e Eduque, TV Terra Viva, Classique TV Séries, TV Diário (Sertão, Macapá, Santa Maria, do Brasil) e TV Sudoeste (Rede TV PR); `SIC TV` é emissora de Rondônia, não a SIC de Portugal. Rádios não passam pelo filtro de marcas pagas.",
        "",
        "## Deduplicação",
        "",
        "- Prioridade de fonte: curadoria pública > curadoria regional > bitinfinitus > iptv-com > Free-TV > fontes mistas (helen > samuel > barretos > 0uand > nexonic > iptv-org > portais > descobertas automaticamente).",
        "- Chave primária: URL normalizada (ignora http/https, www., barra final).",
        "- Chave secundária: identidade de nome limpo (aliases para TV Brasil/TVE RS/Canal Gov/Futura/TV Cultura/Euronews/ARTV/etc.).",
        "- **Override TVE RS**: URL `streaming.procergs.com.br:1935/tve/stve/playlist.m3u8` rotulada como 'TVE Bahia' no bitinfinitus prevalece como 'TVE RS' (Free-TV). A curadoria própria usa a URL oficial HTTPS de TVE RS e o stream oficial distinto de TVE Bahia (IRDEB).",
        "- **Override AgroBrasil TV**: o antigo IP `45.162.230.234:1935` (fora do ar) é substituído pelo stream oficial `live.agrobrasiltv.com.br/memfs/...m3u8`, que exige `Referer` do site; a diretiva `#EXTVLCOPT:http-referrer=https://live.agrobrasiltv.com.br/ao-vivo.html` vai antes da URL (compatível com VLC, Kodi, OTT Navigator e players que leem `#EXTVLCOPT`).",
        "",
        "## Categorias PT-BR",
        "",
        "Mapeamento automático baseado no nome limpo e grupo original.",
        "",
        "## Fontes Excluídas",
        "",
        "Ver `FONTES-NAO-INCLUIDAS.md` para lista completa com motivos.",
        "",
        "## Ferramentas de Apoio",
        "",
        "Ver `ferramentas/CATALOGO-FERRAMENTAS.md` e `ferramentas/catalogo-ferramentas.json`.",
    ]
    (ROOT / "RELATORIO-DAS-LISTAS.md").write_text("\n".join(lines), encoding="utf-8")
    print("  RELATORIO-DAS-LISTAS.md gerado")


def generate_readme_br(listas: dict, sources: dict | None = None):
    n_oficial = len(listas["Brasil-PT-BR-Oficial-Publico"])
    n_portais = len(listas["Brasil-PT-BR-Portais-Oficiais"])
    n_completa = len(listas["Brasil-PT-BR-Completa"])
    n_radios = len(listas["Radios-PT-BR"])
    descobertas = _chaves_descobertas(sources or {})
    linhas_descobertas: list[str] = []
    if descobertas and sources:
        linhas_descobertas.append(
            f"- **Fontes descobertas automaticamente ({len(descobertas)})**: aprovadas com licença aberta explícita e filtragem estrita "
            "(sem credenciais, adulto, hosts bloqueados, marcas pagas ou VOD); entram como fontes mistas na Lista Completa, categorias e rádios:"
        )
        for k in descobertas:
            ps = sources[k]
            meta = ps.meta or {}
            linhas_descobertas.append(
                f"  - `{k}` — {ps.nome} ({meta.get('licenca') or '?'}, {len(ps.kept)} canais mantidos)"
            )
    else:
        linhas_descobertas.append(
            "- **Fontes descobertas automaticamente**: nenhuma fonte nova aprovada até o momento; critérios e candidatos rejeitados em `FONTES-NAO-INCLUIDAS.md`."
        )
    lines = [
        "# Listas IPTV - Brasil (foco PT-BR) + Outras línguas",
        "",
        f"**Última atualização:** {DATA_COLETA}",
        "",
        "Coleção organizada de listas M3U com canais em **português do Brasil (PT-BR)**, ",
        "separadas por origem e com listas prontas para uso direto. O foco é o Brasil; ",
        "há também uma área separada com listas de **outras línguas**, organizadas por idioma e país.",
        "",
        "## Estrutura",
        "",
        "```",
        "Listas-IPTV-Brasil/",
        "├── fontes/",
        "│   ├── brasil/           # Recortes por projeto (estritas, mistas, portais)",
        "│   └── brasil/legado/    # Projetos antigos/arquivados",
        "├── listas-prontas/",
        f"│   ├── Brasil-PT-BR-Oficial-Publico.m3u        # {n_oficial} canais públicos/oficiais (streams diretos)",
        f"│   ├── Brasil-PT-BR-Portais-Oficiais.m3u       # {n_portais} portais/YouTube oficiais (EzeBRdev + Free-TV)",
        f"│   ├── Brasil-PT-BR-Completa.m3u               # Lista completa: TV (Oficial + comunitárias/regionais/portais filtrados) + rádios, com EPG embutido ({n_completa} entradas)",
        f"│   ├── Radios-PT-BR.m3u                        # Apenas rádios PT-BR ({n_radios} entradas)",
        "│   ├── por-categoria/                          # Lista Completa por categoria (TV por gênero + rádios por gênero) — padrão sem EPG",
        "│   ├── com-epg/                                # Versões com o EPG do projeto embutido no cabeçalho (Completa, Oficial, Portais e categorias)",
        "│   └── internacional/                          # Área separada de outras línguas: <idioma>/<idioma>-<pais>.m3u (sem EPG)",
        "├── scripts/              # Pipeline das listas (atualizar_listas_br.py, atualizar_internacional.py) e do EPG (gerar_epg_br.py)",
        "├── epg/                  # EPG gerado no deploy (não versionado): brasil.xml(.gz) e cobertura.json",
        "├── ferramentas/          # Catálogo de ferramentas de gestão/validação (NÃO players)",
        "├── dados/                # Cache, manifestos, relatórios",
        "├── README.md             # Este arquivo",
        "├── CATALOGO.md           # Catálogo detalhado de fontes e canais",
        "├── FONTES-NAO-INCLUIDAS.md  # Fontes avaliadas e excluídas com motivos",
        "└── RELATORIO-DAS-LISTAS.md # Relatório técnico da geração",
        "```",
        "",
        "## Listas Prontas - Resumo",
        "",
    ]
    for nome, rows in listas.items():
        lines.append(f"- **{nome}.m3u**: {len(rows)} entradas")
    
    lines += [
        "",
        "A **Lista Completa** reúne os canais de TV da Oficial, os comunitários/regionais filtrados, os streams de TV extraídos dos portais e as rádios; as listas por categoria saem dela. Os canais ficam em blocos contíguos por `group-title`: a TV nas categorias (TV Pública, TV Aberta/Regional, Notícias, Esportes, Filmes e Séries, Infantil e Animação, Documentários e Natureza, Música, Religioso, Entretenimento e Variedades, etc.) e as rádios nos subgrupos `Rádios - Música`, `Rádios - Notícias`, `Rádios - Religiosas`, `Rádios - Esportes`, `Rádios - Cultura e Educação`, `Rádios - Variedades` e `Rádios - Outros` (os mesmos usados em `Radios-PT-BR.m3u`). Os **Portais Oficiais** ficam separados porque são páginas/YouTube, não streams diretos.",
        "",
        "> **EPG:** a **Lista Completa** já vem com o EPG do projeto embutido no cabeçalho (`url-tvg`/`x-tvg-url`), então o player carrega a grade automaticamente. As demais listas de TV têm versão padrão sem EPG e versão com EPG embutido em `listas-prontas/com-epg/`.",
        "",
        "## 📺 EPG (Guia de Programação)",
        "",
        "O projeto gera um EPG XMLTV próprio, atualizado automaticamente (e localmente com `python3 scripts/gerar_epg_br.py`).",
        "",
        "**XMLTV completo (cole no seu player):**",
        "",
        "```text",
        EPG_URL,
        "```",
        "",
        "**XMLTV compactado (gzip):**",
        "",
        "```text",
        EPG_GZ_URL,
        "```",
        "",
        "**Cobertura (canais com/sem grade):**",
        "",
        "```text",
        EPG_COBERTURA_URL,
        "```",
        "",
        "- **Fontes e detalhes técnicos:** `ferramentas/EPG-E-RECURSOS.md`",
        "- **Lista Completa com EPG embutido:** `listas-prontas/Brasil-PT-BR-Completa.m3u` traz `url-tvg` e `x-tvg-url` no cabeçalho apontando para o XMLTV.",
        "- **Demais listas:** as versões padrão (Oficial, Portais, `por-categoria/` e rádios) vêm com `#EXTM3U` simples; as versões com o EPG do projeto embutido ficam em `listas-prontas/com-epg/` com `url-tvg` e `x-tvg-url` no cabeçalho.",
        "",
        "As versões em `listas-prontas/com-epg/` trazem `url-tvg` e `x-tvg-url` no cabeçalho `#EXTM3U` apontando para o XMLTV, e os `<channel id>` do EPG são exatamente os `tvg-id` das listas. Só são usadas fontes públicas, gratuitas e legais (EBC/TV Brasil, Rede Século 21, TV UFOP, mi.tv, Vivo Play, Claro TV, Pluto TV BR, Samsung TV Plus BR e Plex), filtradas pelos canais já presentes nas listas. Canais sem grade pública ficam de fora e aparecem em `cobertura.json`; entradas com o mesmo `tvg-id` compartilham a mesma grade.",
        "",
        "## ⏰ Atualização",
        "",
        "As listas e o EPG são atualizados automaticamente **todos os dias às 23:59 e às 06:00** (horário de Brasília).",
        "",
        "O pipeline diário também procura **novas fontes públicas/legais** automaticamente (licença aberta explícita e filtros de legalidade) e executa o **monitor de saúde** das listas: quando um canal com falha definitiva precisa ser substituído, o monitor testa links alternativos do mesmo canal nos caches legais e troca a URL nas listas ativas se algum candidato responder OK, preservando nome, `tvg-id`, logo, grupo e EPG (histórico em `dados/saude_listas.json`). Sem alternativa viável, a entrada é arquivada após 3 dias de falha e reavaliada semanalmente.",
        "",
        "## Fontes Principais",
        "",
        "### Estritas / Curadas",
        "- **Curadoria própria (streams oficiais verificados)**: TVE Bahia (IRDEB), TVE RS (Procergs), TCM 10 HD (Mossoró/RN), SIC TV (Rondônia), Canal Rural, Canal do Boi e AgroCanal (SBA/Equipea), além do stream oficial da AgroBrasil TV. TVE Bahia e TVE RS entram na Oficial e na Lista Completa; a AgroBrasil TV também aparece na Oficial (substituindo a URL fora do ar vinda da Free-TV), e os demais canais regionais/agro entram apenas na Lista Completa.",
        "- **bitinfinitus/public-domain-catalog**: 10 canais públicos (TV Brasil, Canal Gov, TV Cultura, TV Senado, TV Câmara, TV Justiça, Canal Educação, Futura, TVE RS — original rotulado como TVE Bahia/IRDEB — e TV Cultura Pará).",
        "- **iptv-com/iptv**: 16 canais comunitários/regionais (Canal Sete, Canal UOL, Chroma TV, Cinturão Verde, Conexão TV, Fala Litoral, Fonte TV, MBC Brasil TV, Nova Era TV, TV Clube, TV Comunitária, TV Mais Maricá, TV Passo Fundo, TV Terceiro Anjo, TV Viçosa, Unisul TV).",
        "- **Free-TV/IPTV**: 8 streams diretos BR usados (COM Brasil, Futura, Record News, ISTV, Rede Brasil, TV Câmara, TVE RS, TV Cultura; a AgroBrasil TV da fonte é substituída pelo stream oficial da curadoria) + 2 YouTube (SBT, RBC).",
        "- **EzeBRdev/tv-aberta-legal**: 82 portais oficiais (páginas WebTV/YouTube) — **não são streams diretos**.",
        "",
        "### Comunitárias / Mistas (filtradas)",
        "- helenfernanda/gratis, SamuelSantos-R/cattv-playlist, barretospti/iptv-unified-br, 0uand/iptv-mundial, nexonic-technologies/nexonic-iptv, iptv-org/iptv.",
        "- **Portais extraídos (portais-web-br)**: streams de TV e rádios extraídos de 22 portais públicos (grupos de TV aberta/local/WebTV, categorias e rádios), com links de página descartados; entram na Lista Completa, nas categorias e nas rádios como qualquer fonte mista.",
        "- Filtros aplicados: blocklist TV paga (rádios isentas), hosts suspeitos, idioma estrangeiro, canais Portugal, credenciais, adulto, remoções manuais; exceções para canais locais gratuitos (TCM Canal 10, PUC TV, Viva Web TV, Viva e Eduque, TV Terra Viva, Classique TV Séries, TV Diário e TV Sudoeste/Rede TV PR).",
        *linhas_descobertas,
        "",
        "### Legado",
        "- `joaoguidugli/FTA-IPTV-Brasil` (2021, arquivado) — 101 canais FTA.",
        "- `jrgmayo/m3u_Links/BRASIL_PLUTO.m3u` (2022) — 58 canais Pluto TV (URLs `stitcher-ipv4.pluto.tv` dão 403; `jmp2.uk` funciona).",
        "",
        "## ⚠️ Avisos Importantes",
        "",
        "- **EPG:** a **Lista Completa** já vem com o EPG do projeto embutido no cabeçalho (funciona direto em players que leem `url-tvg`/`x-tvg-url`). As demais listas padrão vêm sem EPG no cabeçalho; para usar o EPG do projeto automaticamente nelas, pegue a versão “Com EPG embutido” em `listas-prontas/com-epg/`; para o seu próprio guia, use a lista padrão e configure o XMLTV no app.",
        "- **EzeBRdev = Portais/YouTube**: não são streams M3U diretos; abrem no navegador/app YouTube.",
        "- **Free-TV YouTube**: SBT e RBC existem apenas como links YouTube.",
        "- **Curadoria própria**: os canais TVE Bahia, TVE RS, TCM 10 HD, SIC TV, Canal Rural, Canal do Boi, AgroCanal e AgroBrasil TV usam URLs oficiais das emissoras/plataformas (IRDEB, Procergs, TCM, Parecis/Stream, Cloudecast/Canal Rural, Equipea/SBA, live.agrobrasiltv.com.br), conferidas em 31/12/2026. Disponibilidade pode mudar sem aviso.",
        "- **AgroBrasil TV exige Referer**: o stream oficial só responde com `Referer: https://live.agrobrasiltv.com.br/ao-vivo.html`; a lista traz `#EXTVLCOPT:http-referrer=...` antes da URL. Funciona em VLC, Kodi, OTT Navigator e players que respeitam `#EXTVLCOPT`; em apps que ignoram essa diretiva, use o link oficial `https://live.agrobrasiltv.com.br/ao-vivo.html` (ou o YouTube oficial).",
        "- **Listas mistas**: canais comunitários/regionais podem ser retransmissões não oficiais; curadoria remove marcas pagas/hosts conhecidos, mas **não garante autorização nem disponibilidade contínua**.",
        "- **Legalidade**: listas excluem canais de TV paga, VOD, adulto e credenciais conhecidos. Fontes mistas filtradas; fontes estritas declaradas como abertas/legais pelos autores; curadoria própria usa os streams oficiais divulgados pelas emissoras. Responsabilidade de uso é do usuário.",
        "- **Rádios por gênero**: `Radios-PT-BR.m3u` e o bloco de rádios da Lista Completa usam `group-title` `Rádios - Música`, `Rádios - Notícias`, `Rádios - Religiosas`, `Rádios - Esportes`, `Rádios - Cultura e Educação`, `Rádios - Variedades` e `Rádios - Outros`.",
        "- **Atributos M3U**: `tvg-id`, `tvg-name`, `tvg-logo`, `group-title` (PT-BR), `tvg-language`, `tvg-country`, `fonte`, `grupo-original`, `tipo` (`stream`, `portal` ou `radio`).",
        "",
        "## Ferramentas de Apoio",
        "",
        "Ver `ferramentas/CATALOGO-FERRAMENTAS.md` para ferramentas de validação, edição, proxy e EPG (não são players/apps de IPTV).",
        "",
        "## Licenças das Fontes",
        "",
        "- helenfernanda: CC0-1.0",
        "- Free-TV: sem licença declarada",
        "- EzeBRdev: MIT (código) / NOASSERTION",
        "- 0uand: NOASSERTION",
        "- barretospti / SamuelSantos: sem licença",
        "- iptv-com: Unlicense",
        "- nexonic: MIT",
        "- iptv-org: Unlicense",
        "- bitinfinitus: sem licença",
        "- portais-web-br: streams públicos extraídos dos 22 portais (links de página descartados; filtragem de fonte mista)",
        "- curadoria própria: dados do próprio projeto (Listas-IPTV-Brasil)",
        "",
        "---",
        f"Gerado em {DATA_COLETA} pelo pipeline `scripts/atualizar_listas_br.py`.",
    ]
    (ROOT / "README.md").write_text("\n".join(lines), encoding="utf-8")
    print("  README.md gerado")


def generate_catalogo_br(sources: dict, listas: dict):
    lines = [
        "# Catálogo de Fontes e Canais (PT-BR)",
        f"**Data:** {DATA_COLETA}",
        "",
        "## Fontes Incluídas",
        "",
    ]
    for k, ps in sorted(sources.items()):
        if ps.kept:
            repo = ps.meta if ps.meta else REPOS.get(ps.nome, {})
            lines.append(f"### {k} ({ps.tipo})")
            lines.append(f"- **Repositório**: {ps.nome} ({repo.get('url','')})")
            lines.append(f"- **Estrelas**: {repo.get('estrelas','?')} | **Licença**: {repo.get('licenca','?')}")
            lines.append(f"- **Commit**: {repo.get('commit','?')} ({repo.get('data_commit','?')})")
            lines.append(f"- **Entradas**: {len(ps.entries)} → mantidas: {len(ps.kept)} | rejeitadas: {len(ps.rejected)}")
            if ps.rejected:
                reasons = Counter(r.split(":")[0] for _, r in ps.rejected)
                lines.append(f"- **Motivos rejeição**: {dict(reasons)}")
            lines.append("- **Canais (amostra)**:")
            for e in ps.kept[:10]:
                lines.append(f"  - {clean_channel_name(e.name)} [{e.get('group-title','')}] ({url_host(e.url)})")
            if len(ps.kept) > 10:
                lines.append(f"  - ... e mais {len(ps.kept)-10}")
            lines.append("")
    
    lines += [
        "## Listas Prontas - Detalhes",
        "",
    ]
    for nome, rows in listas.items():
        lines.append(f"### {nome}.m3u ({len(rows)} entradas)")
        by_src = Counter(r["attrs"].get("fonte", "?") for r in rows)
        lines.append(f"- **Por fonte**: {dict(by_src)}")
        by_cat = Counter(
            r["attrs"].get("group-title") if r["attrs"].get("tipo") == "radio"
            else categorize_br(r["name"], r["attrs"].get("grupo-original", ""), r["url"], r["attrs"].get("tipo", "stream"))
            for r in rows
        )
        lines.append(f"- **Por categoria**: {dict(by_cat)}")
        lines.append("")
    
    (ROOT / "CATALOGO.md").write_text("\n".join(lines), encoding="utf-8")
    print("  CATALOGO.md gerado")


def generate_fontes_nao_incluidas():
    def _esc(valor) -> str:
        return str(valor if valor is not None else "").replace("|", "\\|").replace("\n", " ").strip()

    lines = [
        "# Fontes Avaliadas e Não Incluídas",
        f"**Data:** {DATA_COLETA}",
        "",
        "Fontes (repositórios, listas, portais e EPGs) avaliadas durante a coleta e **excluídas** das listas finais, com motivos.",
        "",
        "## Repositórios e listas de canais lineares",
        "",
        "| Fonte | Estrelas | Motivo |",
        "|-------------|----------|--------|",
    ]
    for f in FONTES_EXCLUIDAS:
        lines.append(f"| [{f['repo']}]({f['url']}) | {f.get('estrelas','?')} | {_esc(f['motivo'])} |")

    lines += [
        "",
        "## Fontes VOD avaliadas e não incluídas",
        "",
        "Plataformas, portais e acervos de filmes/séries avaliados para as listas VOD e descartados por DRM, geobloqueio, autenticação, termos de uso, links não estáveis ou licenciamento incerto:",
        "",
        "| Fonte | Motivo |",
        "|-------|--------|",
    ]
    for f in FONTES_VOD_EXCLUIDAS:
        nome = _esc(f.get("fonte"))
        url = str(f.get("url") or "")
        celula = f"[{nome}]({url})" if url else nome
        lines.append(f"| {celula} | {_esc(f.get('motivo'))} |")

    manifesto = fd.carregar_manifesto()
    fontes_d = [f for f in manifesto.get("fontes") or [] if isinstance(f, dict)]
    rejeitadas = [r for r in manifesto.get("rejeitadas") or [] if isinstance(r, dict)]
    lines += [
        "",
        "## Descoberta automática de fontes",
        "",
        "O script `scripts/descobrir_fontes.py` consulta a API do GitHub por repositórios recentes com playlists M3U/M3U8 e só aprova fontes com:",
        "",
        "- licença aberta explícita no GitHub (MIT, Apache-2.0, BSD, GPL/LGPL/AGPL, MPL-2.0, Unlicense, CC0, CC BY/BY-SA, ISC ou Zlib);",
        "- repositório não arquivado, não desativado, não fork, atualizado no último ano e de tamanho razoável;",
        "- ausência de termos de conteúdo pago, Xtream/pirata ou VOD no nome/descrição/tópicos;",
        "- playlist com pelo menos 8 canais legais/diretos após filtros (sem credenciais, adulto, hosts bloqueados, marcas pagas, VOD ou idioma/país fora do escopo), proporção mínima de 35% de entradas mantidas e pelo menos 3 URLs novas em relação ao projeto.",
        "",
    ]
    if fontes_d:
        lines += [
            f"Fontes aprovadas até o momento ({len(fontes_d)}):",
            "",
            "| Fonte | Repositório | Licença | Playlist | Mantidas/novas | Data |",
            "|-------|-------------|---------|----------|----------------|------|",
        ]
        for f in fontes_d:
            repo = str(f.get("repo") or "?")
            url_repo = str(f.get("url_repo") or "")
            repo_cel = f"[{repo}]({url_repo})" if url_repo else repo
            resumo = f.get("resumo") if isinstance(f.get("resumo"), dict) else {}
            mant = f"{resumo.get('mantidas', '?')}/{resumo.get('entradas', '?')} mantidas, {resumo.get('urls_novas', '?')} novas"
            lines.append(
                f"| `{_esc(f.get('chave'))}` | {repo_cel} | {_esc(f.get('licenca') or '?')} | "
                f"`{_esc(f.get('arquivo') or '?')}` | {mant} | {_esc(f.get('descoberto_em') or f.get('data_commit') or '?')} |"
            )
        lines.append("")
    else:
        lines += ["Nenhuma fonte nova aprovada pela descoberta automática até o momento.", ""]

    if rejeitadas:
        ordenadas = sorted(
            rejeitadas,
            key=lambda r: (str(r.get("data") or ""), str(r.get("repo") or "").lower()),
            reverse=True,
        )
        mostrar = ordenadas[:200]
        lines += [
            f"Candidatos rejeitados pela descoberta automática ({len(ordenadas)} registrados):",
            "",
            "| Repositório | Estrelas | Licença | Motivo | Data |",
            "|-------------|----------|---------|--------|------|",
        ]
        for r in mostrar:
            repo = _esc(r.get("repo") or "?")
            url_repo = str(r.get("url") or "")
            repo_cel = f"[{repo}]({url_repo})" if url_repo else repo
            estrelas = r.get("estrelas")
            estrelas_txt = "?" if estrelas is None else str(estrelas)
            lines.append(
                f"| {repo_cel} | {estrelas_txt} | {_esc(r.get('licenca') or '?')} | "
                f"{_esc(r.get('motivo') or '?')} | {_esc(r.get('data') or '?')} |"
            )
        if len(ordenadas) > len(mostrar):
            lines += [
                "",
                f"_Mostrando os {len(mostrar)} candidatos rejeitados mais recentes de {len(ordenadas)}; lista completa em `dados/fontes_descobertas.json`._",
            ]
        lines.append("")

    lines += [
        "",
        "---",
        "",
        "## Critérios de Exclusão",
        "",
        "- **Sem playlist M3U própria** (apenas README com links).",
        "- **Credenciais Xtream / M3U com login/senha** embutidos.",
        "- **Canais de TV paga / retransmissão não autorizada** (Globo, SporTV, Premiere, Telecine, HBO, Disney, etc.).",
        "- **Conteúdo VOD / filmes / séries** sem licenciamento ou com links expiráveis/DRM (fora do escopo de canais lineares; VOD só entra com fontes públicas/diretas de acervos abertos como EBC, Retina Latina, Internet Archive, Wikimedia Commons e NASA; o VOD da Pluto TV foi excluído por exigir token por sessão/dispositivo).",
        "- **Sem curadoria de origem / legalidade** (listas colaborativas sem verificação).",
        "- **Projetos abandonados/antigos** sem manutenção (exceto legado documentado).",
        "- **Foco em EPG apenas** (não é playlist).",
        "- **Descoberta automática**: sem licença aberta explícita, fork/arquivado, desatualizado, com credenciais/adulto/marcas pagas/VOD/hosts bloqueados, poucos canais legais ou sem links novos.",
        "",
        "## Legado (mantido separadamente em `fontes/brasil/legado/`)",
        "",
        "- `joaoguidugli/FTA-IPTV-Brasil` (MIT, arquivado 2021) — 101 canais FTA.",
        "- `jrgmayo/m3u_Links/BRASIL_PLUTO.m3u` (2022) — 58 canais Pluto TV (URLs `stitcher-ipv4.pluto.tv` dão 403; `jmp2.uk` funciona).",
    ]
    (ROOT / "FONTES-NAO-INCLUIDAS.md").write_text("\n".join(lines), encoding="utf-8")
    print("  FONTES-NAO-INCLUIDAS.md gerado")

def generate_ferramentas():
    lines = [
        "# Catálogo de Ferramentas de Apoio a Listas IPTV",
        f"**Data:** {DATA_COLETA}",
        "",
        "> **Nota**: Estas são ferramentas para **gerenciar, validar, editar, proxy e gerar EPG** de listas M3U. ",
        "> **Não são players/apps de reprodução de IPTV**.",
        "",
        "## Validação de Links",
        "",
    ]
    for f in FERRAMENTAS:
        cat = f.get("categoria", "Outros")
        if cat not in ["Validação de links", "Validação de links (interface web)"]:
            continue
        lines.append(f"### {f['nome']}")
        lines.append(f"- **Repo**: [{f['repo']}]({f['url']}) | ★{f['estrelas']} | {f['licenca']}")
        lines.append(f"- **Stack**: {f['stack']}")
        lines.append(f"- **Comando**: `{f['comando']}`")
        lines.append(f"- **Descrição**: {f['descricao']}")
        lines.append(f"- **Ressalva**: {f['ressalva']}")
        lines.append("")
    
    lines += ["## Gestão/Edição de Listas + EPG", ""]
    for f in FERRAMENTAS:
        cat = f.get("categoria", "Outros")
        if "gestão" in cat.lower() or "editor" in cat.lower() or "proxy" in cat.lower():
            lines.append(f"### {f['nome']}")
            lines.append(f"- **Repo**: [{f['repo']}]({f['url']}) | ★{f['estrelas']} | {f['licenca']}")
            lines.append(f"- **Stack**: {f['stack']}")
            lines.append(f"- **Comando**: `{f['comando']}`")
            lines.append(f"- **Descrição**: {f['descricao']}")
            lines.append(f"- **Ressalva**: {f['ressalva']}")
            lines.append("")
    
    lines += ["## Geração de EPG (XMLTV)", ""]
    for f in FERRAMENTAS:
        cat = f.get("categoria", "Outros")
        if "epg" in cat.lower() or "xmltv" in cat.lower():
            lines.append(f"### {f['nome']}")
            lines.append(f"- **Repo**: [{f['repo']}]({f['url']}) | ★{f['estrelas']} | {f['licenca']}")
            lines.append(f"- **Stack**: {f['stack']}")
            lines.append(f"- **Comando**: `{f['comando']}`")
            lines.append(f"- **Descrição**: {f['descricao']}")
            lines.append(f"- **Ressalva**: {f['ressalva']}")
            lines.append("")
    
    lines += ["## Bibliotecas / Utilitários", ""]
    for f in FERRAMENTAS:
        cat = f.get("categoria", "Outros")
        if "biblioteca" in cat.lower() or "navegação" in cat.lower() or "consulta" in cat.lower():
            lines.append(f"### {f['nome']}")
            lines.append(f"- **Repo**: [{f['repo']}]({f['url']}) | ★{f['estrelas']} | {f['licenca']}")
            lines.append(f"- **Stack**: {f['stack']}")
            lines.append(f"- **Comando**: `{f['comando']}`")
            lines.append(f"- **Descrição**: {f['descricao']}")
            lines.append(f"- **Ressalva**: {f['ressalva']}")
            lines.append("")
    
    (FERR_DIR / "CATALOGO-FERRAMENTAS.md").write_text("\n".join(lines), encoding="utf-8")
    
    ferr_json = {
        "data_coleta": DATA_COLETA,
        "ferramentas": FERRAMENTAS,
        "epg_recursos": EPG_RECURSOS,
        "epg_endpoints": EPG_ENDPOINTS
    }
    (FERR_DIR / "catalogo-ferramentas.json").write_text(
        json.dumps(ferr_json, ensure_ascii=False, indent=2), encoding="utf-8")
    
    lines = [
        "# EPG e Recursos Adicionais",
        f"**Data:** {DATA_COLETA}",
        "",
        "## EPG próprio do projeto (pronto para usar)",
        "",
        f"- **XMLTV completo:** {EPG_URL}",
        f"- **XMLTV compactado (gzip):** {EPG_GZ_URL}",
        f"- **Cobertura e canais sem grade:** {EPG_COBERTURA_URL}",
        "- **Gerador:** `scripts/gerar_epg_br.py` (Python padrão, sem dependências externas), executado no workflow do GitHub Pages e regenerado a cada push e periodicamente.",
        "- **Uso nas listas:** a Lista Completa (`listas-prontas/Brasil-PT-BR-Completa.m3u`) já vem com `url-tvg` e `x-tvg-url` no cabeçalho apontando para o XMLTV; as demais listas padrão ficam sem EPG e as versões com EPG ficam em `listas-prontas/com-epg/`. Os `<channel id>` do XMLTV são exatamente os `tvg-id` das listas.",
        "- **Fontes combinadas (por prioridade):** EBC/TV Brasil (site oficial), Rede Século 21 (API oficial), TV UFOP (XMLTV oficial), mi.tv (guia público filtrado), Vivo Play (API pública de programação), Claro TV (guia oficial) e i.mjh.nz (Pluto TV BR, Samsung TV Plus BR e Plex, filtrados).",
        "- **Política:** somente canais presentes nas listas; sem TV paga, sem canais estrangeiros e sem fontes de procedência duvidosa. Canais sem grade pública ficam fora do XML e são listados em `cobertura.json`; nomes normalizados e aliases manuais remapeiam os IDs das fontes para os nossos `tvg-id`.",
        "",
        "## Projetos de EPG (XMLTV)",
        "",
    ]
    for r in EPG_RECURSOS:
        lines.append(f"### {r['nome']}")
        lines.append(f"- **URL**: {r['url']} | ★{r['estrelas']} | {r['licenca']}")
        lines.append(f"- **Descrição**: {r['descricao']}")
        lines.append("")

    lines += [
        "## Endpoints XMLTV verificados (31/12/2026)",
        "",
        "| Fonte | URL | Status | Observação |",
        "|---|---|---|---|",
    ]
    for ep in EPG_ENDPOINTS:
        lines.append(f"| {ep['nome']} | {ep['url']} | {ep['status']} | {ep['observacao']} |")

    lines += [
        "",
        "> Estes endpoints são guias XMLTV (não são playlists). Vários são multi-país; use apenas os ids correspondentes aos canais da sua lista.",
        "",
        "## Como usar EPG com as listas",
        "",
        f"1. O caminho recomendado é usar o EPG próprio já pronto: `{EPG_URL}`. A Lista Completa já vem com o EPG embutido no cabeçalho (`url-tvg`/`x-tvg-url`); nas demais listas, use a versão em `listas-prontas/com-epg/` para embutir o guia ou configure a URL do XMLTV manualmente no app.",
        "2. Se o player (TiviMate, IPTV Smarters, OTT Navigator etc.) pedir a URL do XMLTV manualmente, cole a mesma URL acima ou a versão gzip.",
        "3. Para regenerar localmente: `python3 scripts/gerar_epg_br.py` (requer apenas Python 3 e acesso à internet).",
        "4. Para gerar do zero com `iptv-org/epg`: `npm run grab --- --sites=br --channels=...` (filtre pelos ids das nossas listas) ou use um dos endpoints verificados acima (ex.: PlutoTV/br.xml, SamsungTVPlus/br.xml).",
        "5. O `iptv-com/epg` ainda não publicou o guia `guides/brazil.xml` (404 em 31/12/2026); acompanhe o repositório antes de configurar.",
        "",
        "## Sites de programação brasileiros conhecidos",
        "- Canal Gov, TV Brasil, TV Cultura, TV Senado, TV Câmara,",
        "- Pluto TV Brasil (guias FAST), Guia TV (guia.tv.br), Zap (zap.com.br),",
        "- Canais legislativos (camara.leg.br, senado.leg.br, almg.gov.br, etc.).",
    ]
    (FERR_DIR / "EPG-E-RECURSOS.md").write_text("\n".join(lines), encoding="utf-8")
    
    cli = '''#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CLI para gerenciar listas geradas: resumo, validar, filtrar, deduplicar, buscar."""
from __future__ import annotations
import sys, json, re
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
from m3u_core import parse_m3u_file, write_m3u, url_dedup_key, is_direct_stream, is_youtube

LISTAS_DIR = Path(__file__).parent.parent / "listas-prontas"

def cmd_resumo(_):
    for f in sorted(LISTAS_DIR.glob("*.m3u")):
        es = parse_m3u_file(f)
        streams = sum(1 for e in es if is_direct_stream(e.url))
        portals = sum(1 for e in es if is_youtube(e.url))
        print(f"{f.name:45}  total={len(es):4}  streams={streams:4}  portals={portals:4}")

def cmd_validar(args):
    f = LISTAS_DIR / args[0] if args else LISTAS_DIR / "Brasil-PT-BR-Completa.m3u"
    es = parse_m3u_file(f)
    print(f"Validando {f.name} ({len(es)} entradas)...")
    seen = {}
    for e in es:
        k = url_dedup_key(e.url)
        if k in seen:
            print(f"  DUP URL: {e.name} == {seen[k].name}")
        seen[k] = e
    for e in es:
        if not e.get("tvg-id"):
            print(f"  MISSING tvg-id: {e.name}")
        if not e.get("group-title"):
            print(f"  MISSING group-title: {e.name}")
    print("  OK")

def cmd_filtrar(args):
    if len(args) < 3:
        print("Uso: filtrar <arquivo.m3u> <campo> <valor> [saida.m3u]")
        return
    arq, campo, valor, *resto = args
    f = LISTAS_DIR / arq
    out = LISTAS_DIR / (resto[0] if resto else f"filtrado-{arq}")
    es = parse_m3u_file(f)
    kept = [e for e in es if valor.lower() in e.get(campo, "").lower()]
    rows = [{"name": e.name, "url": e.url, "attrs": e.attrs} for e in kept]
    write_m3u(out, rows)
    print(f"  {len(kept)}/{len(es)} -> {out.name}")

def cmd_buscar(args):
    if not args:
        print("Uso: buscar <termo> [arquivo.m3u]")
        return
    termo = args[0].lower()
    alvo = args[1] if len(args) > 1 else None
    files = [LISTAS_DIR / alvo] if alvo else sorted(LISTAS_DIR.glob("*.m3u"))
    for f in files:
        es = parse_m3u_file(f)
        hits = [e for e in es if termo in e.name.lower() or termo in e.url.lower() or termo in e.get("group-title","").lower()]
        if hits:
            print(f"\n{f.name}: {len(hits)} resultados")
            for e in hits[:10]:
                print(f"  {e.name} | {e.get('group-title','')} | {e.url[:80]}")
            if len(hits) > 10:
                print(f"  ... e mais {len(hits)-10}")

def main():
    if len(sys.argv) < 2:
        print("Comandos: resumo | validar [arquivo] | filtrar <arq> <campo> <valor> [saida] | buscar <termo> [arquivo]")
        return
    cmd, *args = sys.argv[1:]
    {"resumo": cmd_resumo, "validar": cmd_validar, "filtrar": cmd_filtrar, "buscar": cmd_buscar}.get(cmd, lambda _: print("Comando desconhecido"))(args)

if __name__ == "__main__":
    main()
'''
    (FERR_DIR / "gerenciar_listas.py").write_text(cli, encoding="utf-8")
    (FERR_DIR / "gerenciar_listas.py").chmod(0o755)
    print("  Ferramentas geradas em ferramentas/")


def main():
    print("=== Pipeline Listas IPTV Brasil (PT-BR apenas) ===")
    print(f"Diretório: {ROOT}")
    
    sources = process_br_sources()
    
    print("\n--- Gravando fontes/brasil/ ---")
    write_fontes_br(sources)
    
    print("\n--- Construindo listas-prontas/ ---")
    remover_legado()
    listas = {}

    def gravar_tv(nome: str, rows: list[dict], epg_no_padrao: bool = False):
        # A Lista Completa vai com o EPG do projeto embutido no cabeçalho (link principal do README/site).
        # As demais listas padrão ficam sem EPG; as versões com EPG ficam em com-epg/.
        header = EPG_HEADER if epg_no_padrao else "#EXTM3U"
        write_m3u(LISTAS_DIR / f"{nome}.m3u", rows, header=header)
        write_m3u(COM_EPG_DIR / f"{nome}.m3u", rows, header=EPG_HEADER)

    listas["Brasil-PT-BR-Oficial-Publico"] = build_lista_oficial_br(sources)
    gravar_tv("Brasil-PT-BR-Oficial-Publico", listas["Brasil-PT-BR-Oficial-Publico"])
    print(f"  Oficial: {len(listas['Brasil-PT-BR-Oficial-Publico'])}")

    listas["Brasil-PT-BR-Portais-Oficiais"] = build_lista_portais_br(sources)
    gravar_tv("Brasil-PT-BR-Portais-Oficiais", listas["Brasil-PT-BR-Portais-Oficiais"])
    print(f"  Portais: {len(listas['Brasil-PT-BR-Portais-Oficiais'])}")

    listas["Brasil-PT-BR-Completa"] = build_lista_completa_br(sources)
    gravar_tv("Brasil-PT-BR-Completa", listas["Brasil-PT-BR-Completa"], epg_no_padrao=True)
    print(f"  Lista Completa: {len(listas['Brasil-PT-BR-Completa'])}")

    listas["Radios-PT-BR"] = build_lista_radios_br(sources)
    write_m3u(LISTAS_DIR / "Radios-PT-BR.m3u", listas["Radios-PT-BR"])
    print(f"  Rádios: {len(listas['Radios-PT-BR'])}")

    print("\n--- Listas por categoria ---")
    write_categorized_lists(listas["Brasil-PT-BR-Completa"], "Brasil-PT-BR-Completa")
    
    print("\n--- Gerando documentação ---")
    generate_relatorio_br(sources, listas)
    generate_readme_br(listas, sources)
    generate_catalogo_br(sources, listas)
    generate_fontes_nao_incluidas()
    generate_ferramentas()
    
    print("\n--- Dados auxiliares ---")
    manifesto = {
        "data_coleta": DATA_COLETA,
        "fontes_processadas": {k: {"tipo": v.tipo,
                                    "originais": len(v.entries), "mantidas": len(v.kept),
                                    "rejeitadas": len(v.rejected)} for k, v in sources.items()},
        "listas_geradas": {k: len(v) for k, v in listas.items()},
    }
    (DADOS_DIR / "manifesto.json").write_text(json.dumps(manifesto, ensure_ascii=False, indent=2), encoding="utf-8")
    print("  dados/manifesto.json")
    
    print("\n=== CONCLUÍDO (PT-BR apenas) ===")
    print(f"Listas em: {LISTAS_DIR}")
    print(f"Fontes em: {FONTES_DIR}/brasil")
    print(f"Ferramentas em: {FERR_DIR}")

if __name__ == "__main__":
    main()