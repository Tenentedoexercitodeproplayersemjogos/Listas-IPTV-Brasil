#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Pipeline principal: baixa/usa cache, filtra, deduplica e gera listas finais."""
from __future__ import annotations

import json
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

# Adiciona scripts ao path
sys.path.insert(0, str(Path(__file__).parent))

from m3u_core import (
    Entry, parse_m3u_file, write_m3u, clean_channel_name, channel_identity,
    normalize_url, url_dedup_key, is_direct_stream, is_youtube, sanitize_attr, url_host
)
from filtros import br_mixed_reason
from fontes_manifesto import ARQUIVOS, REPOS, FONTES_EXCLUIDAS, FERRAMENTAS, EPG_RECURSOS, DATA_COLETA

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "dados" / "cache"
FONTES_DIR = ROOT / "fontes"
LISTAS_DIR = ROOT / "listas-prontas"
CAT_DIR = LISTAS_DIR / "por-categoria"
DADOS_DIR = ROOT / "dados"
FERR_DIR = ROOT / "ferramentas"

for d in [FONTES_DIR / "brasil", FONTES_DIR / "brasil" / "legado", FONTES_DIR / "portugal",
          FONTES_DIR / "multipais", LISTAS_DIR, CAT_DIR, DADOS_DIR, FERR_DIR]:
    d.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------------------
# Configuração de recortes/allowlists
# ---------------------------------------------------------------------------

# M3UPT allowlist por índice (1-based)
M3UPT_TV_KEEP = {
    1, 2, 3, 4, 5, 6, 7, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20,
    21, 22, 23, 24, 25, 26, 27, 28, 37, 39, 40, 41, 42, 43, 44, 45, 120, 121,
    139, 158, 159, 160, 161, 162, 163, 164, 165, 166
}
M3UPT_RADIO_KEEP = set(range(167, 252)) - {197, 249, 250, 251}  # exclui 197,249,250,251
M3UPT_BR_LUSOFONIA = {8, 29, 30, 31, 32, 33, 34, 35, 36, 118, 119, 125, 44}

# Thomraider allowlist (TV 1-based)
THOM_TV_KEEP = {1,2,3,4,5,6,7,9,10,11,12,13,14,15,16,28,29,30,31,32,33,34,
                37,38,39,40,43,44,45,48,52,53,54,55,56}
THOM_RADIO_KEEP = set(range(66, 103))  # 66-102 inclusive

# 0uand Portugal allowlist
OUAND_PT_KEEP = {1,2,3,4,5,6, 11,12,13,14,15,16,17,18,19,20, 22, 24, 27,28,29,30}

# Nexonic Portugal allowlist (tvg-language Portuguese)
NEX_PT_KEEP = {1,2,7,8,9,16,17,18,19,20,21,22,23,24,25,26}  # IDs with tvg-language Portuguese

# iptv-org Portugal allowlist (1-based, all except paid/foreign)
IPTVORG_PT_KEEP = {1,2,5,8,9,10,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,32,33,34,43,44,45,46,47,48}
# drop 3,4,6,7,11-16,33,35,36,40,41,42

# bitinfinitus PT keep (only ARTV + Euronews PT)
BITINF_PT_KEEP = {1, 2}  # indices in its own list

# Free-TV Portugal keep (all 15 are OK)
FREETV_PT_KEEP = set(range(1, 16))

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
    tipo: str = "estrita"  # estrita, mista, portais, legado
    pais: str = "BR"  # BR, PT, MULTI

    def filter_br_mixed(self):
        """Filtra entradas de fonte mista brasileira."""
        self.kept = []
        self.rejected = []
        for e in self.entries:
            r = br_mixed_reason(e)
            if r:
                self.rejected.append((e, r))
            else:
                self.kept.append(e)

    def filter_by_indices(self, keep_indices: set[int], desc: str = ""):
        """Filtra por índice 1-based."""
        self.kept = [e for i, e in enumerate(self.entries, 1) if i in keep_indices]
        self.rejected = [(e, f"fora-do-recorte-{desc}") for i, e in enumerate(self.entries, 1) if i not in keep_indices]

    def filter_pt_name_id(self, keep_indices: set[int]):
        """Para fontes mistas PT: mantém apenas índices da allowlist."""
        self.kept = [e for i, e in enumerate(self.entries, 1) if i in keep_indices]
        self.rejected = [(e, "fora-recorte-pt") for i, e in enumerate(self.entries, 1) if i not in keep_indices]

    def filter_radios(self, keep_indices: set[int]):
        self.kept = [e for i, e in enumerate(self.entries, 1) if i in keep_indices]
        self.rejected = [(e, "fora-recorte-radio") for i, e in enumerate(self.entries, 1) if i not in keep_indices]


def load_source(chave: str, arquivo: dict) -> ProcessedSource:
    repo_key = arquivo["repo"]
    repo = REPOS.get(repo_key, {})
    cache_file = CACHE / arquivo["cache"]
    entries = parse_m3u_file(cache_file)
    tipo = repo.get("tipo", "desconhecido")
    ps = ProcessedSource(chave=chave, nome=repo_key, entries=entries, tipo=tipo)
    return ps


def deduplicate(entries: list[Entry], source_priority: dict[str, int]) -> list[Entry]:
    """Deduplica por URL normalizada, depois por identidade de nome.
    Prioridade de fonte: menor número = maior prioridade."""
    seen_url = {}
    seen_id = {}
    result = []
    
    for e in entries:
        ukey = url_dedup_key(e.url)
        if ukey in seen_url:
            # Já tem essa URL; mantém a de maior prioridade
            existing = seen_url[ukey]
            if source_priority.get(e.attrs.get('fonte', ''), 99) < source_priority.get(existing.attrs.get('fonte', ''), 99):
                seen_url[ukey] = e
                # substitui na result
                for i, r in enumerate(result):
                    if url_dedup_key(r.url) == ukey:
                        result[i] = e
                        break
            continue
        
        ident = channel_identity(e.name)
        if ident in seen_id:
            existing = seen_id[ident]
            if source_priority.get(e.attrs.get('fonte', ''), 99) < source_priority.get(existing.attrs.get('fonte', ''), 99):
                seen_id[ident] = e
                for i, r in enumerate(result):
                    if channel_identity(r.name) == ident:
                        result[i] = e
                        break
            continue
        
        seen_url[ukey] = e
        seen_id[ident] = e
        result.append(e)
    
    return result


def apply_tve_rs_override(entries: list[Entry]) -> list[Entry]:
    """Corrige TVE Bahia (bitinfinitus) que aponta para URL da TVE RS."""
    out = []
    for e in entries:
        if url_dedup_key(e.url) == "streaming.procergs.com.br:1935/tve/stve/playlist.m3u8":
            # Override: prevalece nome "TVE RS" (da Free-TV)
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


def enrich_entry(e: Entry, fonte: str, grupo_original: str, tipo: str = "stream",
                 pais: str = "BR", grupo_ptbr: str | None = None) -> dict:
    """Prepara dict para escrita M3U com atributos sanitizados."""
    name = clean_channel_name(e.name)
    radio = tipo == "radio"
    
    attrs = {
        "tvg-id": sanitize_attr(e.get("tvg-id", slugify(name))),
        "tvg-name": sanitize_attr(name),
        "tvg-logo": sanitize_attr(e.get("tvg-logo", "")),
        "group-title": sanitize_attr(grupo_ptbr or grupo_original),
        "tvg-language": "Portuguese",
        "tvg-country": pais,
        "fonte": fonte,
        "grupo-original": grupo_original,
        "tipo": tipo,
    }
    # Remove atributos vazios
    attrs = {k: v for k, v in attrs.items() if v}
    return {"name": name, "url": e.url, "attrs": attrs}


def slugify(s: str) -> str:
    s = (s or "").lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s or "canal"


# ---------------------------------------------------------------------------
# Pipeline principal
# ---------------------------------------------------------------------------

def process_all_sources() -> dict[str, ProcessedSource]:
    sources = {}
    
    for arq in ARQUIVOS:
        ps = load_source(arq["chave"], arq)
        sources[arq["chave"]] = ps
        print(f"Loaded {arq['chave']}: {len(ps.entries)} entries")
    
    # --- Fontes estritas BR ---
    for k in ["bitinfinitus-br", "iptv-com-brasil", "free-tv-brasil"]:
        ps = sources[k]
        ps.pais = "BR"
        ps.tipo = "estrita"
        # Aplica override TVE RS antes do filtro
        ps.entries = apply_tve_rs_override(ps.entries)
        ps.kept = ps.entries[:]  # todas passam
        ps.rejected = []
    
    # --- EzeBRdev (portais) ---
    ps = sources["ezebrdev-portais"]
    ps.pais = "BR"
    ps.tipo = "portais"
    ps.kept = ps.entries[:]
    ps.rejected = []
    
    # --- Fontes mistas BR ---
    for k in ["helenfernanda-brasil", "samuelsantos-brasil", "barretospti-brasil",
              "0uand-brasil", "nexonic-brasil", "iptv-org-brasil"]:
        ps = sources[k]
        ps.pais = "BR"
        ps.tipo = "mista"
        if k == "helenfernanda-brasil":
            # Só grupo "Brasil:*"
            ps.entries = [e for e in ps.entries if "Brasil" in e.get("group-title", "")]
        ps.filter_br_mixed()
    
    # --- Fontes Portugal / multilíngue ---
    # M3UPT
    ps = sources["m3upt"]
    ps.pais = "PT"
    ps.tipo = "estrita"
    original_entries = ps.entries[:]  # preserve for lusofonia
    # TV - filter using original indices
    tv_entries = []
    for i, e in enumerate(original_entries, 1):
        if not e.get("radio") and i in M3UPT_TV_KEEP:
            tv_entries.append(e)
    ps.entries = tv_entries
    ps.kept = tv_entries
    ps.rejected = []
    # Rádios - filter using original indices
    rad_entries = []
    for i, e in enumerate(original_entries, 1):
        if e.get("radio") and i in M3UPT_RADIO_KEEP:
            rad_entries.append(e)
    ps_rad = ProcessedSource("m3upt-radios", "M3UPT-Rádios", rad_entries, tipo="estrita", pais="PT")
    ps_rad.kept = rad_entries
    ps_rad.rejected = []
    sources["m3upt-radios"] = ps_rad
    # Lusofonia/BR recorte
    ps_luso = ProcessedSource("m3upt-lusofonia", "M3UPT-Lusofonia-BR",
                              [original_entries[i-1] for i in M3UPT_BR_LUSOFONIA],
                              tipo="estrita", pais="MULTI")
    ps_luso.kept = ps_luso.entries[:]
    sources["m3upt-lusofonia"] = ps_luso
    
    # bitinfinitus PT
    ps = sources["bitinfinitus-pt"]
    ps.pais = "PT"
    ps.tipo = "estrita"
    ps.filter_by_indices(BITINF_PT_KEEP, "bitinfinitus-pt")
    
    # Free-TV Portugal
    ps = sources["free-tv-portugal"]
    ps.pais = "PT"
    ps.tipo = "estrita"
    ps.filter_by_indices(FREETV_PT_KEEP, "free-tv-pt")
    
    # Thomraider
    ps = sources["thomraider-tv"]
    ps.pais = "PT"
    ps.tipo = "mista"
    # TV - filter using original indices
    tv_entries = []
    for i, e in enumerate(ps.entries, 1):
        if not e.get("radio") and i in THOM_TV_KEEP:
            tv_entries.append(e)
    ps.entries = tv_entries
    ps.kept = tv_entries
    ps.rejected = []
    # Rádios - filter using original indices
    rad_entries = []
    for i, e in enumerate(sources["thomraider-tv"].entries, 1):
        if e.get("radio") and i in THOM_RADIO_KEEP:
            rad_entries.append(e)
    ps_rad = ProcessedSource("thomraider-radios", "Thomraider-Rádios", rad_entries, tipo="mista", pais="PT")
    ps_rad.kept = rad_entries
    ps_rad.rejected = []
    sources["thomraider-radios"] = ps_rad
    
    # 0uand Portugal
    ps = sources["0uand-portugal"]
    ps.pais = "PT"
    ps.tipo = "mista"
    ps.filter_by_indices(OUAND_PT_KEEP, "0uand-pt")
    
    # Nexonic Portugal
    ps = sources["nexonic-portugal"]
    ps.pais = "PT"
    ps.tipo = "mista"
    ps.filter_by_indices(NEX_PT_KEEP, "nexonic-pt")
    
    # iptv-org Portugal
    ps = sources["iptv-org-portugal"]
    ps.pais = "PT"
    ps.tipo = "mista"
    ps.filter_by_indices(IPTVORG_PT_KEEP, "iptvorg-pt")
    
    # iptv-org por (multilíngue) -> separa BR e não-BR
    ps_por = sources["iptv-org-por"]
    por_entries = ps_por.entries
    br_por = [e for e in por_entries if re.search(r'\.br@', e.get("tvg-id", ""))]
    # Aplica filtro BR misto nas entradas .br@
    kept_br = []
    for e in br_por:
        if not br_mixed_reason(e):
            kept_br.append(e)
    sources["iptv-org-por-br"] = ProcessedSource("iptv-org-por-br", "iptv-org-por-BR", br_por, kept=kept_br, tipo="mista", pais="BR")
    
    # Nexonic pt-language -> separa grupos
    ps_npl = sources["nexonic-pt-language"]
    by_group = defaultdict(list)
    for e in ps_npl.entries:
        by_group[e.get("tvg-country", "?")].append(e)
    
    # Portugal
    pt_entries = by_group.get("PT", []) + by_group.get("Portugal", [])
    sources["nexonic-pt-language-pt"] = ProcessedSource("nexonic-pt-language-pt", "Nexonic-PT-lang",
                                                         pt_entries, tipo="mista", pais="PT")
    # PALOP/Outros Lusófonos
    palop_entries = (by_group.get("MZ", []) + by_group.get("AO", []) + 
                     by_group.get("CV", []) + by_group.get("MO", []) +
                     by_group.get("FR", []))  # Euronews PT, Trace Brazuca
    sources["nexonic-pt-language-palop"] = ProcessedSource("nexonic-pt-language-palop", "Nexonic-PALOP",
                                                            palop_entries, tipo="mista", pais="PALOP")
    # Índia (Angel TV Portuguese)
    in_entries = by_group.get("IN", [])
    sources["nexonic-pt-language-in"] = ProcessedSource("nexonic-pt-language-in", "Nexonic-India",
                                                         in_entries, tipo="mista", pais="PALOP")
    # UK (FIFA+ Portuguese)
    uk_entries = by_group.get("UK", []) + by_group.get("United Kingdom", [])
    sources["nexonic-pt-language-uk"] = ProcessedSource("nexonic-pt-language-uk", "Nexonic-UK",
                                                         uk_entries, tipo="mista", pais="PALOP")
    
    # Legado
    for k in ["legado-joaoguidugli", "legado-jrgmayo-pluto"]:
        ps = sources[k]
        ps.pais = "BR"
        ps.tipo = "legado"
        ps.kept = ps.entries[:]
        ps.rejected = []
    
    return sources


def write_fontes(sources: dict[str, ProcessedSource]):
    """Grava recortes por fonte em fontes/"""
    for k, ps in sources.items():
        if not ps.kept:
            continue
        if ps.pais == "BR" and ps.tipo != "legado":
            out = FONTES_DIR / "brasil" / f"{k}.m3u"
        elif ps.pais == "BR" and ps.tipo == "legado":
            out = FONTES_DIR / "brasil" / "legado" / f"{k}.m3u"
        elif ps.pais == "PT":
            out = FONTES_DIR / "portugal" / f"{k}.m3u"
        else:
            out = FONTES_DIR / "multipais" / f"{k}.m3u"
        
        rows = []
        for e in ps.kept:
            grp = e.get("group-title", "")
            if ps.tipo == "portais":
                rows.append(enrich_entry(e, ps.chave, grp, tipo="portal", grupo_ptbr=grp))
            else:
                rows.append(enrich_entry(e, ps.chave, grp, tipo="stream"))
        write_m3u(out, rows)
        print(f"  Fontes: {out.relative_to(ROOT)} -> {len(rows)}")


def build_lista_oficial_br(sources: dict) -> list[dict]:
    """Brasil-PT-BR-Oficial-Publico.m3u: bitinfinitus(10) + iptv-com(16) + Free-TV(9 diretos) deduplicados."""
    pool = []
    src_map = {}
    for k in ["bitinfinitus-br", "iptv-com-brasil", "free-tv-brasil"]:
        ps = sources[k]
        for e in ps.kept:
            if is_youtube(e.url):
                continue  # SBT/RBC são YouTube, vão para portais
            pool.append((e, k))
            src_map[url_dedup_key(e.url)] = k
    
    # Deduplica com prioridade
    priority = {"bitinfinitus-br": 1, "iptv-com-brasil": 2, "free-tv-brasil": 3}
    dedup = deduplicate([e for e, _ in pool], priority)
    
    rows = []
    for e in dedup:
        src = src_map.get(url_dedup_key(e.url), "desconhecido")
        rows.append(enrich_entry(e, src, e.get("group-title", "Geral"), tipo="stream"))
    return rows


def build_lista_portais_br(sources: dict) -> list[dict]:
    """Brasil-PT-BR-Portais-Oficiais.m3u: EzeBRdev (82) + YouTube SBT/RBC da Free-TV = 84."""
    rows = []
    # EzeBRdev
    for e in sources["ezebrdev-portais"].kept:
        rows.append(enrich_entry(e, "ezebrdev-portais", e.get("group-title", "público"), tipo="portal"))
    # YouTube SBT/RBC da Free-TV
    for e in sources["free-tv-brasil"].kept:
        if is_youtube(e.url):
            rows.append(enrich_entry(e, "free-tv-brasil", e.get("group-title", "Geral"), tipo="portal"))
    return rows


def build_lista_ampliada_br(sources: dict) -> list[dict]:
    """Brasil-PT-BR-Ampliada.m3u: oficial + comunitárias filtradas (só streams diretos)."""
    # Começa com a oficial
    pool = []
    src_map = {}
    for k in ["bitinfinitus-br", "iptv-com-brasil", "free-tv-brasil"]:
        ps = sources[k]
        for e in ps.kept:
            if not is_youtube(e.url):
                pool.append((e, k))
                src_map[url_dedup_key(e.url)] = k
    
    # Adiciona fontes mistas BR (já filtradas)
    for k in ["helenfernanda-brasil", "samuelsantos-brasil", "barretospti-brasil",
              "0uand-brasil", "nexonic-brasil", "iptv-org-brasil"]:
        ps = sources[k]
        for e in ps.kept:
            if is_direct_stream(e.url) and not is_youtube(e.url):
                pool.append((e, k))
                src_map[url_dedup_key(e.url)] = k
    
    priority = {
        "bitinfinitus-br": 1, "iptv-com-brasil": 2, "free-tv-brasil": 3,
        "helenfernanda-brasil": 4, "samuelsantos-brasil": 5, "barretospti-brasil": 6,
        "0uand-brasil": 7, "nexonic-brasil": 8, "iptv-org-brasil": 9
    }
    dedup = deduplicate([e for e, _ in pool], priority)
    
    rows = []
    for e in dedup:
        src = src_map.get(url_dedup_key(e.url), "desconhecido")
        rows.append(enrich_entry(e, src, e.get("group-title", "Geral"), tipo="stream"))
    return rows


def build_lista_portugal(sources: dict) -> list[dict]:
    """Portugal-PT-PT.m3u: canais de Portugal (M3UPT, bitinfinitus, Free-TV, Thomraider, 0uand, Nexonic, iptv-org)."""
    pool = []
    src_map = {}
    pt_sources = ["m3upt", "bitinfinitus-pt", "free-tv-portugal", "thomraider-tv",
                  "0uand-portugal", "nexonic-portugal", "iptv-org-portugal"]
    for k in pt_sources:
        ps = sources[k]
        for e in ps.kept:
            pool.append((e, k))
            src_map[url_dedup_key(e.url)] = k
    
    priority = {k: i for i, k in enumerate(pt_sources, 1)}
    dedup = deduplicate([e for e, _ in pool], priority)
    
    rows = []
    for e in dedup:
        src = src_map.get(url_dedup_key(e.url), "desconhecido")
        rows.append(enrich_entry(e, src, e.get("group-title", "Geral"), tipo="stream", pais="PT"))
    return rows


def build_lista_palop(sources: dict) -> list[dict]:
    """Outros-Paises-PT-PALOP.m3u: PALOP e outros países lusófonos."""
    pool = []
    src_map = {}  # url_dedup_key -> source name
    # M3UPT PALOP
    for i in [37, 39, 40, 41, 42, 43]:  # TDM Macau PT, TV Zimbo, TVM, TVM Int, Muzangala, TV BRICS PT
        if i <= len(sources["m3upt"].entries):
            e = sources["m3upt"].entries[i-1]
            pool.append((e, "m3upt-palop"))
            src_map[url_dedup_key(e.url)] = "m3upt-palop"
    # iptv-org por não-BR/PT (ao, mz, cv, mo, fr-Euronews/Trace, uk-FIFA, in-Angel)
    ps = sources["iptv-org-por"]
    for e in ps.entries:
        tid = e.get("tvg-id", "")
        m = re.search(r'\.([a-z]{2})@', tid)
        if m and m.group(1) in ("ao", "mz", "cv", "mo", "fr", "uk", "in"):
            # Filtra: exclui canais não lusófonos / pagos / ingleses
            name_low = clean_channel_name(e.name).lower()
            if any(x in name_low for x in ["eurosport", "rakuten", "trace urban", "trace latina",
                                            "fashion box", "fast & fun", "game toon", "travelxp",
                                            "5-minute-crafts", "failarmy", "ubisoft", "red bull",
                                            "eurochannel", "jimjam", "babyfirst", "nuevo tiempo",
                                            "ebs", "akaku", "cgtn", "al jazeera", "france 24",
                                            "dw", "nhk", "arirang", "cnn international", "bbc news",
                                            "sky news", "africanews", "trt world", "bloomberg",
                                            "cna international", "ntd news", "telesur", "hispantv",
                                            "press tv", "rt "]):
                continue
            pool.append((e, "iptv-org-por-palop"))
            src_map[url_dedup_key(e.url)] = "iptv-org-por-palop"
    # Nexonic PALOP/outros
    for k in ["nexonic-pt-language-palop", "nexonic-pt-language-in", "nexonic-pt-language-uk"]:
        for e in sources[k].kept:
            pool.append((e, k))
            src_map[url_dedup_key(e.url)] = k
    
    priority = {"m3upt-palop": 1, "iptv-org-por-palop": 2, "nexonic-pt-language-palop": 3,
                "nexonic-pt-language-in": 4, "nexonic-pt-language-uk": 5}
    dedup = deduplicate([e for e, _ in pool], priority)
    
    rows = []
    for e in dedup:
        src = src_map.get(url_dedup_key(e.url), "desconhecido")
        rows.append(enrich_entry(e, src, e.get("group-title", "Geral"), tipo="stream", pais="PALOP"))
    return rows


def build_lista_radios(sources: dict) -> list[dict]:
    """Radios-PT-BR-e-PT.m3u: M3UPT rádios + Thomraider rádios + helen 3 rádios + possíveis Catve FM/TikTok Radio."""
    pool = []
    src_map = {}
    # M3UPT rádios
    for e in sources["m3upt-radios"].kept:
        pool.append((e, "m3upt-radios"))
        src_map[url_dedup_key(e.url)] = "m3upt-radios"
    # Thomraider rádios
    for e in sources["thomraider-radios"].kept:
        pool.append((e, "thomraider-radios"))
        src_map[url_dedup_key(e.url)] = "thomraider-radios"
    # Helen rádios
    for e in sources["helenfernanda-brasil"].kept:
        if "rádio" in e.get("group-title", "").lower() or "radio" in e.get("group-title", "").lower():
            pool.append((e, "helenfernanda-radios"))
            src_map[url_dedup_key(e.url)] = "helenfernanda-radios"
    # Catve FM / TikTok Radio (se existirem nas mistas e forem streams)
    for k in ["samuelsantos-brasil", "0uand-brasil", "barretospti-brasil", "nexonic-brasil", "iptv-org-brasil"]:
        ps = sources[k]
        for e in ps.kept:
            name = clean_channel_name(e.name).lower()
            if "catve fm" in name or "tiktok radio" in name:
                if is_direct_stream(e.url):
                    pool.append((e, k))
                    src_map[url_dedup_key(e.url)] = k
    
    priority = {"m3upt-radios": 1, "thomraider-radios": 2, "helenfernanda-radios": 3,
                "samuelsantos-brasil": 4, "0uand-brasil": 5, "barretospti-brasil": 6,
                "nexonic-brasil": 7, "iptv-org-brasil": 8}
    dedup = deduplicate([e for e, _ in pool], priority)
    
    rows = []
    for e in dedup:
        src = src_map.get(url_dedup_key(e.url), "desconhecido")
        rows.append(enrich_entry(e, src, e.get("group-title", "Rádios"), tipo="radio", pais="BR"))
    return rows


def categorize_br(name: str, group: str, url: str) -> str:
    """Mapeia para categorias PT-BR."""
    n = clean_channel_name(name).lower()
    g = (group or "").lower()
    
    # TV Pública, Educativa e Cultura
    if any(x in n for x in ["tve rs", "tve bahia", "tve bahia", "tve paraná", "tve rio", "tv cultura",
                            "canal educação", "canal futura", "futura", "tve "]):
        return "TV Pública, Educativa e Cultura"
    if any(x in n for x in ["tv brasil", "canal gov", "radiobrás", "ebc"]):
        return "TV Pública, Educativa e Cultura"
    
    # TV Legislativa e Justiça
    if any(x in n for x in ["tv câmara", "tv camara", "tv senado", "tv justiça", "tv justica",
                            "assembleia", "câmara", "camara", "legislativo"]):
        return "TV Legislativa e Justiça"
    
    # Notícias
    if any(x in n for x in ["record news", "rtn noticias", "rtp noticias", "sic noticias",
                            "cnn portugal", "jovem pan news", "times brasil", "veja tv",
                            "plena tv", "stv", "j3news", "aratu on", "bmc news", "canal 38",
                            "metropolitano noticias", "nery tv", "tv brusque", "video news",
                            "pluto tv record news", "euronews", "sbt news"]):
        return "Notícias"
    if "notícias" in g or "noticias" in g or "news" in g:
        return "Notícias"
    
    # Esportes
    if any(x in n for x in ["pluto tv esportes", "pfl mma", "sft combat", "sporty net",
                            "tv matic fight", "all sports", "motorvision", "ponte preta",
                            "vitrine esporte", "unique sports"]):
        return "Esportes"
    if "esportes" in g or "sports" in g or "esporte" in g:
        return "Esportes"
    
    # Filmes e Séries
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
    
    # Infantil e Animação
    if any(x in n for x in ["pluto tv kids", "pluto tv junior", "pluto tv anime", "bob esponja",
                            "oggy", "naruto", "tokusato", "turma da mônica", "dora", "beyblade",
                            "boruto", "death note", "pokemon", "yu-gi-oh", "one piece",
                            "canal 29", "xtreme tv", "toon googles", "toon goggles",
                            "pluto tv desenhos", "pluto tv clássicos"]):
        return "Infantil e Animação"
    if any(x in g for x in ["infantil", "kids", "animação", "animation", "infantil"]):
        return "Infantil e Animação"
    
    # Documentários e Natureza
    if any(x in n for x in ["pluto tv natureza", "pluto tv animais", "pluto tv investigação",
                            "detetives médicos", "naturetime", "pluto tv historia", "pluto tv paisagens",
                            "pluto tv vida real", "space today", "pluto tv mistérios",
                            "demand africa", "pluto tv documentário"]):
        return "Documentários e Natureza"
    if any(x in g for x in ["documentários", "documentary", "documentarios", "educativos"]):
        return "Documentários e Natureza"
    
    # Música
    if any(x in n for x in ["trace brazuca", "trace toca", "pluto tv shows", "pluto tv música",
                            "kpoptv", "lamore rock", "pluto tv stingray", "catve fm", "tiktok radio",
                            "radio", "fm ", "kpop"]):
        return "Música"
    if any(x in g for x in ["música", "music", "radio", "radios", "rádios"]):
        return "Música"
    
    # Religioso
    if any(x in n for x in ["evangelizar", "novo tempo", "rede gospel", "rede século", "rede super",
                            "rede vida", "tv aparecida", "tv pai eterno", "tv maná", "sbnglobal",
                            "tenda tv", "maanaim", "impd", "plenitude", "rit tv", "despertar tv",
                            "gospel cartoon", "gospel movie", "kuriakos", "canção nova", "cana nova"]):
        return "Religioso"
    if any(x in g for x in ["religioso", "cristianismo", "religious", "igreja"]):
        return "Religioso"
    
    # Entretenimento e Variedades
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
    
    # TV Aberta, Regional e Comunitária (padrão para canais locais)
    if any(x in n for x in ["tv ", "canal ", "rede ", "band ", "record", "sbt", "cultura"]):
        return "TV Aberta, Regional e Comunitária"
    
    return "Outros"


def write_categorized_lists(rows: list[dict], base_name: str):
    """Escreve listas por categoria a partir de rows já enriquecidos."""
    by_cat = defaultdict(list)
    for r in rows:
        cat = categorize_br(r["name"], r["attrs"].get("grupo-original", ""), r["url"])
        by_cat[cat].append(r)
    
    for cat, cat_rows in sorted(by_cat.items()):
        if not cat_rows:
            continue
        safe = slugify(cat)
        out = CAT_DIR / f"{base_name}-{safe}.m3u"
        write_m3u(out, cat_rows)
        print(f"  Categoria: {cat} -> {len(cat_rows)}")


def generate_relatorio(sources: dict, listas: dict):
    """Gera RELATORIO-DAS-LISTAS.md"""
    lines = [
        "# Relatório das Listas IPTV - Brasil & Lusofonia",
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
        "## Fontes Processadas",
        "",
        "| Fonte | Tipo | País | Entradas originais | Mantidas | Rejeitadas |",
        "|-------|------|------|-------------------|----------|------------|",
    ]
    for k, ps in sorted(sources.items()):
        if ps.kept or ps.rejected:
            lines.append(f"| {k} | {ps.tipo} | {ps.pais} | {len(ps.entries)} | {len(ps.kept)} | {len(ps.rejected)} |")
    
    lines += [
        "",
        "## Critérios de Filtragem",
        "",
        "- **Blocklist de TV paga**: marcas conhecidas (Globo/Globoplay/Globosat, SporTV, Premiere, Telecine, ESPN, Fox/Star, Disney, Cartoon Network, Nickelodeon, HBO/Max, Warner/TNT/TBS, Discovery, Paramount, AMC, Universal/Syfy, History/A&E, etc.) aplicada **somente a fontes mistas**.",
        "- **Hosts/IPs bloqueados**: 30+ IPs/hosts de restream pirata conhecidos, aplicados **somente a fontes mistas**.",
        "- **Idioma**: remove canais somente em inglês/chinês/espanhol/etc. via padrões (FOREIGN_BR_PATTERNS).",
        "- **Portugal em listas BR**: remove entradas com nomes RTP/SIC/TVI/CMTV/Sport TV/Benfica TV ou tvg-id `.pt@`.",
        "- **Credenciais**: detecta URLs com `username=.../password=...` ou paths Xtream.",
        "- **Conteúdo adulto**: detecta por palavras-chave no nome/grupo.",
        "- **Fontes estritas preservadas**: bitinfinitus, M3UPT, iptv-com, Free-TV, EzeBRdev — mantêm suas entradas originais (mesmo hosts bloqueados nas mistas).",
        "",
        "## Deduplicação",
        "",
        "- Prioridade de fonte: bitinfinitus > iptv-com > Free-TV > fontes mistas (helen > samuel > barretos > 0uand > nexonic > iptv-org).",
        "- Chave primária: URL normalizada (ignora http/https, www., barra final).",
        "- Chave secundária: identidade de nome limpo (aliases para TV Brasil/TVE RS/Canal Gov/Futura/TV Cultura/Euronews/ARTV/etc.).",
        "- **Override TVE RS**: URL `streaming.procergs.com.br:1935/tve/stve/playlist.m3u8` rotulada como 'TVE Bahia' no bitinfinitus prevalece como 'TVE RS' (Free-TV).",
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


def generate_readme(listas: dict):
    """Gera README.md"""
    lines = [
        "# Listas IPTV - Brasil & Lusofonia",
        "",
        f"**Última atualização:** {DATA_COLETA}",
        "",
        "Coleção organizada de listas M3U com canais em português (PT-BR e PT-PT/PALOP), ",
        "separadas por origem e com listas prontas para uso direto.",
        "",
        "## Estrutura",
        "",
        "```",
        "Listas-IPTV-Brasil/",
        "├── fontes/",
        "│   ├── brasil/           # Recortes por projeto (estritas, mistas, portais)",
        "│   ├── brasil/legado/    # Projetos antigos/arquivados",
        "│   ├── portugal/         # Recortes Portugal (M3UPT, Thomraider, etc.)",
        "│   └── multipais/        # Recortes multilíngues/lusofonia",
        "├── listas-prontas/",
        "│   ├── Brasil-PT-BR-Oficial-Publico.m3u        # 31 canais públicos/oficiais (streams diretos)",
        "│   ├── Brasil-PT-BR-Portais-Oficiais.m3u       # 84 portais/YouTube oficiais (EzeBRdev + Free-TV)",
        "│   ├── Brasil-PT-BR-Ampliada.m3u               # Oficial + comunitárias filtradas (~400+ streams)",
        "│   ├── Portugal-PT-PT.m3u                      # Canais Portugal (~70)",
        "│   ├── Outros-Paises-PT-PALOP.m3u              # PALOP + lusofonia (~40)",
        "│   ├── Radios-PT-BR-e-PT.m3u                   # Rádios PT-BR + PT (~120)",
        "│   └── por-categoria/                          # Listas por gênero (Filmes, Esportes, Notícias, etc.)",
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
        "## Fontes Principais",
        "",
        "### Estritas / Curadas (Brasil)",
        "- **bitinfinitus/public-domain-catalog**: 10 canais públicos (TV Brasil, Canal Gov, TV Cultura, TV Senado, TV Câmara, TV Justiça, Canal Educação, Futura, TVE Bahia/RS, TV Cultura Pará).",
        "- **iptv-com/iptv**: 16 canais comunitários/regionais (Canal Sete, Canal UOL, Chroma TV, Cinturão Verde, Conexão TV, Fala Litoral, Fonte TV, MBC Brasil TV, Nova Era TV, TV Clube, TV Comunitária, TV Mais Maricá, TV Passo Fundo, TV Terceiro Anjo, TV Viçosa, Unisul TV).",
        "- **Free-TV/IPTV**: 9 streams diretos BR (COM Brasil, AgroBrasil TV, Futura, Record News, ISTV, Rede Brasil, TV Câmara, TVE RS, TV Cultura) + 2 YouTube (SBT, RBC).",
        "- **EzeBRdev/tv-aberta-legal**: 82 portais oficiais (páginas WebTV/YouTube) — **não são streams diretos**.",
        "",
        "### Estritas / Curadas (Portugal)",
        "- **LITUATUI/M3UPT**: 45 canais TV + 81 rádios selecionados (RTP, SIC, TVI, CNN Portugal, ARTV, Euronews PT, RTP Memória/Açores/Madeira/África/Mundo, Porto Canal, Canal 11, Kuriakos, TV Maná, Canção Nova, etc.).",
        "- **Free-TV/IPTV**: 15 canais PT (RTP1/2/3, SIC, TVI, RTP Açores/Madeira/Memória/Mundo/África, Porto Canal, ADtv, CNN Portugal, Euronews PT, RTP África).",
        "",
        "### Comunitárias / Mistas (filtradas)",
        "- helenfernanda/gratis, SamuelSantos-R/cattv-playlist, barretospti/iptv-unified-br, 0uand/iptv-mundial, nexonic-technologies/nexonic-iptv, iptv-org/iptv.",
        "- Filtros aplicados: blocklist TV paga, hosts suspeitos, idioma estrangeiro, canais Portugal, credenciais, adulto, remoções manuais.",
        "",
        "### Multilíngue (recortes PT)",
        "- iptv-org/languages/por.m3u (430 → recortes BR/PALOP), nexonic-technologies/nexonic-iptv/languages/pt.m3u (157 → recortes PT/PALOP).",
        "",
        "## ⚠️ Avisos Importantes",
        "",
        "- **EzeBRdev = Portais/YouTube**: não são streams M3U diretos; abrem no navegador/app YouTube.",
        "- **Free-TV YouTube**: SBT e RBC existem apenas como links YouTube.",
        "- **Listas mistas**: canais comunitários/regionais podem ser retransmissões não oficiais; curadoria remove marcas pagas/hosts conhecidos, mas **não garante autorização nem disponibilidade contínua**.",
        "- **Legado**: `joaoguidugli/FTA-IPTV-Brasil` (2021, arquivado) e `jrgmayo/m3u_Links` (Pluto TV 2022, URLs antigas `stitcher-ipv4.pluto.tv` dão 403; `jmp2.uk` funciona).",
        "- **Legalidade**: listas excluem canais de TV paga, VOD, adulto e credenciais conhecidos. Fontes mistas filtradas; fontes estritas declaradas como abertas/legais pelos autores. Responsabilidade de uso é do usuário.",
        "- **Atributos M3U**: `tvg-id`, `tvg-name`, `tvg-logo`, `group-title` (PT-BR), `tvg-language`, `tvg-country`, `fonte`, `grupo-original`, `tipo` (`stream` ou `portal`).",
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
        "- M3UPT / thomraider12: MIT",
        "- iptv-org: Unlicense",
        "- bitinfinitus: sem licença",
        "",
        "---",
        f"Gerado em {DATA_COLETA} pelo pipeline `scripts/atualizar_listas.py`.",
    ]
    (ROOT / "README.md").write_text("\n".join(lines), encoding="utf-8")
    print("  README.md gerado")


def generate_catalogo(sources: dict, listas: dict):
    """Gera CATALOGO.md detalhado"""
    lines = [
        "# Catálogo de Fontes e Canais",
        f"**Data:** {DATA_COLETA}",
        "",
        "## Fontes Incluídas",
        "",
    ]
    for k, ps in sorted(sources.items()):
        if ps.kept:
            repo = REPOS.get(ps.nome, {})
            lines.append(f"### {k} ({ps.tipo}, {ps.pais})")
            lines.append(f"- **Repositório**: {ps.nome} ({repo.get('url','')})")
            lines.append(f"- **Estrelas**: {repo.get('estrelas','?')} | **Licença**: {repo.get('licenca','?')}")
            lines.append(f"- **Commit**: {repo.get('commit','?')} ({repo.get('data_commit','?')})")
            lines.append(f"- **Entradas**: {len(ps.entries)} → mantidas: {len(ps.kept)} | rejeitadas: {len(ps.rejected)}")
            if ps.rejected:
                reasons = Counter(r.split(":")[0] for _, r in ps.rejected)
                lines.append(f"- **Motivos rejeição**: {dict(reasons)}")
            # Lista alguns canais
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
        by_cat = Counter(categorize_br(r["name"], r["attrs"].get("grupo-original", ""), r["url"]) for r in rows)
        lines.append(f"- **Por categoria**: {dict(by_cat)}")
        lines.append("")
    
    (ROOT / "CATALOGO.md").write_text("\n".join(lines), encoding="utf-8")
    print("  CATALOGO.md gerado")


def generate_fontes_nao_incluidas():
    """Gera FONTES-NAO-INCLUIDAS.md"""
    lines = [
        "# Fontes Avaliadas e Não Incluídas",
        f"**Data:** {DATA_COLETA}",
        "",
        "Repositórios GitHub avaliados durante a coleta e **excluídos** das listas finais, com motivos.",
        "",
        "| Repositório | Estrelas | Motivo |",
        "|-------------|----------|--------|",
    ]
    for f in FONTES_EXCLUIDAS:
        lines.append(f"| [{f['repo']}]({f['url']}) | {f.get('estrelas','?')} | {f['motivo']} |")
    
    lines += [
        "",
        "---",
        "",
        "## Critérios de Exclusão",
        "",
        "- **Sem playlist M3U própria** (apenas README com links).",
        "- **Credenciais Xtream / M3U com login/senha** embutidos.",
        "- **Canais de TV paga / retransmissão não autorizada** (Globo, SporTV, Premiere, Telecine, HBO, Disney, etc.).",
        "- **Conteúdo VOD / filmes / séries** sem licenciamento (fora do escopo de canais lineares).",
        "- **Sem curadoria de origem / legalidade** (listas colaborativas sem verificação).",
        "- **Projetos abandonados/antigos** sem manutenção (exceto legado documentado).",
        "- **Foco em EPG apenas** (não é playlist).",
        "",
        "## Legado (mantido separadamente em `fontes/brasil/legado/`)",
        "",
        "- `joaoguidugli/FTA-IPTV-Brasil` (MIT, arquivado 2021) — 101 canais FTA.",
        "- `jrgmayo/m3u_Links/BRASIL_PLUTO.m3u` (2022) — 58 canais Pluto TV (URLs `stitcher-ipv4.pluto.tv` dão 403; `jmp2.uk` funciona).",
    ]
    (ROOT / "FONTES-NAO-INCLUIDAS.md").write_text("\n".join(lines), encoding="utf-8")
    print("  FONTES-NAO-INCLUIDAS.md gerado")


def generate_ferramentas():
    """Gera catálogo de ferramentas em ferramentas/"""
    # CATALOGO-FERRAMENTAS.md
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
    
    # catalogo-ferramentas.json
    ferr_json = {
        "data_coleta": DATA_COLETA,
        "ferramentas": FERRAMENTAS,
        "epg_recursos": EPG_RECURSOS
    }
    (FERR_DIR / "catalogo-ferramentas.json").write_text(
        json.dumps(ferr_json, ensure_ascii=False, indent=2), encoding="utf-8")
    
    # EPG-E-RECURSOS.md
    lines = [
        "# EPG e Recursos Adicionais",
        f"**Data:** {DATA_COLETA}",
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
        "## Como usar EPG com as listas",
        "",
        "1. Gere o XMLTV com `iptv-org/epg` ou `iptv-com/epg` apontando para os `tvg-id` das listas.",
        "2. No player (TiviMate, IPTV Smarters, etc.), configure a URL do XMLTV junto com a M3U.",
        "3. Para `iptv-org/epg`: `npm run grab --- --sites=br,pt --channels=...` (filtre pelos ids das nossas listas).",
        "",
        "## Sites de programação brasileiros/portugueses conhecidos",
        "- RTP (rtp.pt), SIC (sic.pt), TVI (tvi.pt), Canal Gov, TV Brasil, TV Cultura, TV Senado, TV Câmara,",
        "- Pluto TV Brasil (guias FAST), Guia TV (guia.tv.br), Zap (zap.com.br),",
        "- Canais legislativos (camara.leg.br, senado.leg.br, almg.gov.br, etc.).",
    ]
    (FERR_DIR / "EPG-E-RECURSOS.md").write_text("\n".join(lines), encoding="utf-8")
    
    # gerenciar_listas.py (CLI simples)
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
    f = LISTAS_DIR / args[0] if args else LISTAS_DIR / "Brasil-PT-BR-Ampliada.m3u"
    es = parse_m3u_file(f)
    print(f"Validando {f.name} ({len(es)} entradas)...")
    # Verifica duplicatas por URL
    seen = {}
    for e in es:
        k = url_dedup_key(e.url)
        if k in seen:
            print(f"  DUP URL: {e.name} == {seen[k].name}")
        seen[k] = e
    # Verifica atributos obrigatórios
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
    print("=== Pipeline Listas IPTV Brasil ===")
    print(f"Diretório: {ROOT}")
    
    # 1. Processa todas as fontes
    sources = process_all_sources()
    
    # 2. Grava recortes por fonte
    print("\n--- Gravando fontes/ ---")
    write_fontes(sources)
    
    # 3. Constrói listas prontas
    print("\n--- Construindo listas-prontas/ ---")
    listas = {}
    
    listas["Brasil-PT-BR-Oficial-Publico"] = build_lista_oficial_br(sources)
    write_m3u(LISTAS_DIR / "Brasil-PT-BR-Oficial-Publico.m3u", listas["Brasil-PT-BR-Oficial-Publico"])
    print(f"  Oficial: {len(listas['Brasil-PT-BR-Oficial-Publico'])}")
    
    listas["Brasil-PT-BR-Portais-Oficiais"] = build_lista_portais_br(sources)
    write_m3u(LISTAS_DIR / "Brasil-PT-BR-Portais-Oficiais.m3u", listas["Brasil-PT-BR-Portais-Oficiais"])
    print(f"  Portais: {len(listas['Brasil-PT-BR-Portais-Oficiais'])}")
    
    listas["Brasil-PT-BR-Ampliada"] = build_lista_ampliada_br(sources)
    write_m3u(LISTAS_DIR / "Brasil-PT-BR-Ampliada.m3u", listas["Brasil-PT-BR-Ampliada"])
    print(f"  Ampliada: {len(listas['Brasil-PT-BR-Ampliada'])}")
    
    listas["Portugal-PT-PT"] = build_lista_portugal(sources)
    write_m3u(LISTAS_DIR / "Portugal-PT-PT.m3u", listas["Portugal-PT-PT"])
    print(f"  Portugal: {len(listas['Portugal-PT-PT'])}")
    
    listas["Outros-Paises-PT-PALOP"] = build_lista_palop(sources)
    write_m3u(LISTAS_DIR / "Outros-Paises-PT-PALOP.m3u", listas["Outros-Paises-PT-PALOP"])
    print(f"  PALOP: {len(listas['Outros-Paises-PT-PALOP'])}")
    
    listas["Radios-PT-BR-e-PT"] = build_lista_radios(sources)
    write_m3u(LISTAS_DIR / "Radios-PT-BR-e-PT.m3u", listas["Radios-PT-BR-e-PT"])
    print(f"  Rádios: {len(listas['Radios-PT-BR-e-PT'])}")
    
    # 4. Listas por categoria (baseado na Ampliada BR)
    print("\n--- Listas por categoria ---")
    write_categorized_lists(listas["Brasil-PT-BR-Ampliada"], "Brasil-PT-BR-Ampliada")
    
    # 5. Documentação
    print("\n--- Gerando documentação ---")
    generate_relatorio(sources, listas)
    generate_readme(listas)
    generate_catalogo(sources, listas)
    generate_fontes_nao_incluidas()
    generate_ferramentas()
    
    # 6. Dados auxiliares
    print("\n--- Dados auxiliares ---")
    manifesto = {
        "data_coleta": DATA_COLETA,
        "fontes_processadas": {k: {"tipo": v.tipo, "pais": v.pais,
                                    "originais": len(v.entries), "mantidas": len(v.kept),
                                    "rejeitadas": len(v.rejected)} for k, v in sources.items()},
        "listas_geradas": {k: len(v) for k, v in listas.items()},
    }
    (DADOS_DIR / "manifesto.json").write_text(json.dumps(manifesto, ensure_ascii=False, indent=2), encoding="utf-8")
    print("  dados/manifesto.json")
    
    print("\n=== CONCLUÍDO ===")
    print(f"Listas em: {LISTAS_DIR}")
    print(f"Fontes em: {FONTES_DIR}")
    print(f"Ferramentas em: {FERR_DIR}")

if __name__ == "__main__":
    main()