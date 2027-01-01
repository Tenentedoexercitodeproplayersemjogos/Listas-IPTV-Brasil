#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Gera o EPG XMLTV brasileiro (epg/brasil.xml e .gz) para as listas do projeto.

Fontes públicas usadas (com prioridade por canal):
  1. EBC / TV Brasil (site oficial)
  2. Rede Século 21 (API oficial)
  3. TV UFOP (XMLTV oficial)
  4. mi.tv (guia de programação, via endpoints públicos usados pelo iptv-org/epg)
  5. Vivo Play (API pública de programação da operadora)
  6. Claro TV (programação do guia oficial)
  7. i.mjh.nz: Pluto TV BR, Samsung TV Plus BR e Plex (XMLTV)

O XMLTV final usa como <channel id="..."> exatamente o tvg-id das listas,
para casar com o campo tvg-id do M3U. Canal sem grade pública fica de fora
do XML (e aparece em epg/cobertura.json).
"""
from __future__ import annotations

import gzip
import html
import json
import re
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from io import BytesIO
from pathlib import Path
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape

sys.path.insert(0, str(Path(__file__).parent))

from m3u_core import (
    OWNER, REPO, PAGES_URL, EPG_URL, EPG_COBERTURA_URL,
    clean_channel_name, norm_text, parse_m3u_file,
)

ROOT = Path(__file__).resolve().parent.parent
LISTA = ROOT / "listas-prontas" / "Brasil-PT-BR-Completa.m3u"
SAIDA_DIR = ROOT / "epg"
SAIDA_XML = SAIDA_DIR / "brasil.xml"
SAIDA_GZ = SAIDA_DIR / "brasil.xml.gz"
SAIDA_COBERTURA = SAIDA_DIR / "cobertura.json"

# Brasil não usa horário de verão desde 2019.
TZ_BR = timezone(timedelta(hours=-3))
TZ_UTC = timezone.utc

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/137.0.0.0 Safari/537.36"
)

JANELA_PASSADO = timedelta(hours=8)
JANELA_FUTURO = timedelta(days=4)
# Evita publicar um EPG quebrado se quase todas as fontes falharem no dia.
MIN_CANAIS_EPG = 50

FONTES_XMLTV = [
    ("pluto", "https://raw.githubusercontent.com/matthuisman/i.mjh.nz/master/PlutoTV/br.xml.gz"),
    ("samsung", "https://raw.githubusercontent.com/matthuisman/i.mjh.nz/master/SamsungTVPlus/br.xml.gz"),
    ("plex", "https://raw.githubusercontent.com/matthuisman/i.mjh.nz/master/Plex/all.xml.gz"),
]

# Prioridade de escolha quando mais de uma fonte cobre o mesmo canal.
PRIORIDADE_FONTES = ["ebc", "seculo21", "tvufop", "mi.tv", "vivo", "claro", "pluto", "samsung", "plex"]

# Aliases manuais para IDs de canal do mi.tv (o nome/site_id lá é diferente).
ALIASES_MI = {
    "CulturaFast.br": "br#cultura",          # TV Cultura (SP)
    "TVJustica.br": "br#tv-justica-1",       # TV Justiça (o outro id está sem grade)
    "tve-rs": "br#tve-1",                    # TVE RS
    "tve-rs-tv-brasil-rs": "br#tve-1",       # TVE RS (entrada rotulada como TV Brasil RS)
    "CanalFutura.br": "br#futura",           # Canal Futura
    "NovoTempo.br": "br#tv-novo-tempo",      # TV Novo Tempo
    "RITTV.br": "br#rit",                    # RIT
    # Redes principais / feeds nacionais
    "band": "br#band",                       # Band (SP / rede)
    "band-ao-vivo": "br#band",
    "tv-guanandi-band-ms": "br#band",        # afiliada Band MS (grade nacional)
    "TVCulturaNacional.br": "br#cultura",    # TV Cultura (rede nacional)
    "sbt": "br#sbt",
    "sbt-ao-vivo": "br#sbt",
    "SBTInterior.br": "br#sbt-s-o-paulo",    # SBT Interior SP
    "sbt-interior-sp": "br#sbt-s-o-paulo",
    "sbt-sp": "br#sbt-s-o-paulo",
    "sbt-tv-difusora-ma": "br#tv-difusora-s-o-luis",
    "tv-guajara-sbt-pa": "br#sbt-para",
    "tv-cidade-verde": "br#tv-cidade-verde-hd",
    "tv-cidade-verde-sbt-pi": "br#tv-cidade-verde-hd",
    "tv-meio-norte": "br#meio-norte",
    "tv-brasil-ao-vivo": "br#tv-brasil",
    # Afiliadas / regionais com grade pública no mi.tv
    "record-mt": "br#record-cuiaba-hd",
    "tv-amplitude-juara-record-mt": "br#record-cuiaba-hd",
    "tv-amplitude-juina-record-mt": "br#record-cuiaba-hd",
    "TVConquista.br": "br#record",           # TV Conquista (afiliada Record MT)
    "tv-conquista-afiliada-rede-record": "br#record",
    "tv-tropical-record-rn": "br#record",    # TV Tropical (Record RN) sem grade local
    "tv-tropical-rede-record-rn": "br#record",
    "RedeTVParana.br": "br#rede-tv",
    "tv-pampa": "br#tv-pampa-hd",
    "tv-pampa-rede-tv-rs": "br#tv-pampa-hd",
    "tv-pantanal-ms": "br#tv-pantanal",
    "tv-pantanal-redetv-mt": "br#tv-pantanal",
    "rede-gospel-brasil": "br#rede-gospel",
    "tv-rede-gospel-ao-vivo": "br#rede-gospel",
    "tv-gazeta-ao-vivo": "br#rede-gazeta",   # TV Gazeta SP (site "Rede Gazeta" no mi.tv)
    "tv-a-critica-ao-vivo": "br#tv-a-critica",
    "rede-minas-ao-vivo": "br#rede-minas",
    "TVALMG.br": "br#tv-assembleia-de-minas-gerais",
    "tv-taroba-londrina": "br#tv-taroba-londrina-hd",
    # Nomes diferentes no mi.tv (grade conferida no endpoint público)
    "CanalFDR.br": "br#tv-o-povo-hd",        # Canal FDR (antiga TV O Povo)
    "cine-brasil": "br#cinebrasil-tv",       # Cine Brasil TV
    "cinebrasil-tv": "br#cinebrasil-tv",     # CineBrasil TV
    "tv-feliz": "br#tv-feliz-hd",            # TV Feliz
    "imperial-tv": "br#tv-imperial",         # TV Imperial (afiliada Record CE)
    "rede-gazeta-brasil": "br#rede-gazeta",  # Rede Gazeta
}

# Canais sem grade no mi.tv cobertos por outras APIs públicas.
VIVO_CANAIS = {
    "TVEvangelizar.br": "LCH7185",           # TV Evangelizar
    "TVEvangelizar.br@SD": "LCH7185",
    "CanaldoCriador.br@SD": "LCH6285",       # Canal do Criador
    "rbtv": "LCH7184",                       # RBTV
    "6932decb96b4427d18426909": "LCH7223",   # Caras TV
    "nsports-fast": "LCH6995",               # NSports
}

CLARO_CANAIS = {
    "TVPaiEterno.br@SD": "1_2285",           # TV Pai Eterno
    "tv-pai-eterno-go-brasil": "1_2285",
}

# Aliases manuais para canais das fontes XMLTV (pluto/samsung/plex), por id
# do canal na fonte ou pelo nome de exibição quando não há ambiguidade.
ALIASES_XMLTV_IDS = {
    "pluto": {
        "681ba2ad93d3d19bcab47433": ["NatureTime.ca@BR"],  # NatureTime (mesmo stream Pluto)
    },
    "samsung": {
        "BR18000024H": ["VEJAPlusTV.br"],                # Veja+
        "BR300018TC": ["desimpedidos-ao-vivo"],          # Desimpedidos
        "BRBD11000026U": ["runtime-acao-ao-vivo"],       # Runtime Ação
        "BRBD1700016P8": ["filmelier-tv-ao-vivo"],       # Filmelier TV
        "BRBC2200001A2": ["masterchef-brazil"],          # MasterChef Brasil
        "BRBC2200013NO": ["grjngo-faroeste-24-hs"],      # Grjngo - Filmes de Faroeste
        "BRBA38001065E": ["ubisoft-tv"],                 # Ubisoft TV Brasil
        "BR1500002LS": [                                 # Mr. Bean (live action)
            "mr-bean-live-action-ao-vivo",
            "mr-bean-ao-vivo",
            "mr-bean-2",
        ],
        "BR3800001SY": ["nsports-fast"],                 # NSports
    },
}

ALIASES_XMLTV_NOMES = {
    "plex": {
        "grjngo western movies": ["grjngo"],             # Grjngo (feed Plex EU)
    },
}

VIVO_URL = (
    "https://contentapi-br.cdn.telefonica.com/25/default/pt-BR/schedules"
    "?ca_deviceTypes=null%7C401&ca_channelmaps=779%7Cnull"
    "&fields=Pid,Title,Description,ChannelName,ChannelNumber,CallLetter,Start,End,"
    "LiveChannelPid,LiveProgramPid,images.videoFrame,images.banner"
    "&includeRelations=Genre&orderBy=START_TIME%3Aa&filteravailability=false"
    "&starttime={inicio}&endtime={fim}&livechannelpids={pid}&offset=0&limit=1000"
)

CLARO_URL = (
    "https://programacao.claro.com.br/gatekeeper/exibicao/select"
    "?q=id_revel:({site_id})+AND+id_cidade:{cidade}&rows=100000&wt=json&start=0"
    "&sort=id_cidade+asc,dh_inicio+asc"
    "&fl=dh_fim+dh_inicio+st_titulo+titulo+genero+id_programa+id_canal+id_cidade"
    "&fq=dh_fim:[{janela}]"
)

MI_CHANNELS_URL = (
    "https://raw.githubusercontent.com/iptv-org/epg/master/sites/mi.tv/mi.tv_br.channels.xml"
)


@dataclass
class Canal:
    tvg_id: str
    nome: str
    nomes: list[str] = field(default_factory=list)
    ordem: int = 0
    entradas: int = 0


Programa = dict


@dataclass
class Contexto:
    canais: list[Canal]
    por_tvg: dict[str, Canal]
    por_nome: dict[str, set[str]]
    agora: datetime
    inicio: datetime
    fim: datetime
    stores: dict[str, dict[str, list[Programa]]] = field(
        default_factory=lambda: defaultdict(lambda: defaultdict(list))
    )


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------

def baixar(url: str, timeout: int = 45, tentativas: int = 2) -> bytes:
    ultimo = None
    for i in range(tentativas):
        try:
            req = Request(
                url,
                headers={
                    "User-Agent": UA,
                    "Accept": "*/*",
                    "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.7",
                },
            )
            with urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except Exception as exc:  # noqa: BLE001 - queremos seguir para a próxima fonte
            ultimo = exc
            if i + 1 < tentativas:
                time.sleep(1.5)
    raise RuntimeError(f"falha ao baixar {url}: {ultimo}")


def limpar_texto(valor: object) -> str:
    texto = html.unescape(str(valor or ""))
    texto = re.sub(r"<[^>]+>", " ", texto)
    # Remove caracteres de controle inválidos em XML 1.0.
    texto = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", " ", texto)
    texto = re.sub(r"\s+", " ", texto).strip()
    return texto


def parse_data_xmltv(valor: str) -> datetime | None:
    valor = (valor or "").strip()
    m = re.match(r"^(\d{14})(?:\s*([+-])(\d{2})(\d{2}))?$", valor)
    if not m:
        return None
    try:
        base = datetime.strptime(m.group(1), "%Y%m%d%H%M%S")
    except ValueError:
        return None
    if m.group(2):
        sinal = 1 if m.group(2) == "+" else -1
        fuso = timezone(sinal * timedelta(hours=int(m.group(3)), minutes=int(m.group(4))))
    else:
        fuso = TZ_UTC
    return base.replace(tzinfo=fuso).astimezone(TZ_UTC)


def formatar_data_xmltv(dt: datetime) -> str:
    return dt.astimezone(TZ_UTC).strftime("%Y%m%d%H%M%S +0000")


def normalizar_titulo(valor: object, limite: int = 300) -> str:
    texto = limpar_texto(valor)
    if len(texto) > limite:
        texto = texto[: limite - 1].rstrip() + "…"
    return texto


def base_id(valor: str) -> str:
    return norm_text((valor or "").split("@", 1)[0])


def adicionar_programa(
    ctx: Contexto,
    fonte: str,
    tvg_id: str,
    inicio: datetime | None,
    fim: datetime | None,
    titulo: object,
    descricao: object = "",
    categoria: object = "",
) -> bool:
    if not inicio or not fim:
        return False
    if inicio.tzinfo is None:
        inicio = inicio.replace(tzinfo=TZ_UTC)
    if fim.tzinfo is None:
        fim = fim.replace(tzinfo=TZ_UTC)
    inicio = inicio.astimezone(TZ_UTC)
    fim = fim.astimezone(TZ_UTC)
    if fim <= inicio or fim - inicio > timedelta(hours=24):
        return False
    if fim <= ctx.inicio or inicio >= ctx.fim:
        return False
    titulo_limpo = normalizar_titulo(titulo)
    if not titulo_limpo:
        return False
    descricao_limpa = normalizar_titulo(descricao, 360) if descricao else ""
    categoria_limpa = normalizar_titulo(categoria, 80) if categoria else ""
    ctx.stores[fonte][tvg_id].append({
        "start": inicio,
        "stop": fim,
        "title": titulo_limpo,
        "desc": descricao_limpa,
        "category": categoria_limpa,
    })
    return True


# ---------------------------------------------------------------------------
# Canais da lista
# ---------------------------------------------------------------------------

def carregar_canais() -> tuple[list[Canal], dict[str, Canal], dict[str, set[str]], int]:
    entries = parse_m3u_file(LISTA)
    por_tvg: dict[str, Canal] = {}
    ordem: list[str] = []
    total_entradas = 0
    for e in entries:
        # O EPG é só de TV: rádios ficam de fora da cobertura.
        if e.get("tipo") == "radio":
            continue
        total_entradas += 1
        tvg_id = (e.get("tvg-id") or "").strip()
        if not tvg_id:
            continue
        nome_limpo = clean_channel_name(e.name) or (e.get("tvg-name") or tvg_id)
        candidatos = [e.name, nome_limpo, e.get("tvg-name") or ""]
        if tvg_id not in por_tvg:
            por_tvg[tvg_id] = Canal(tvg_id=tvg_id, nome=nome_limpo, ordem=len(ordem))
            ordem.append(tvg_id)
        canal = por_tvg[tvg_id]
        canal.entradas += 1
        for nome in candidatos:
            nome = (nome or "").strip()
            if nome and nome not in canal.nomes:
                canal.nomes.append(nome)

    canais = [por_tvg[t] for t in ordem]
    por_nome: dict[str, set[str]] = defaultdict(set)
    for canal in canais:
        for nome in canal.nomes:
            for variante in (norm_text(nome), norm_text(clean_channel_name(nome))):
                if variante:
                    por_nome[variante].add(canal.tvg_id)
    return canais, por_tvg, por_nome, total_entradas


def ids_por_nome(por_nome: dict[str, set[str]], nome: str) -> set[str]:
    ids: set[str] = set()
    for variante in (norm_text(nome), norm_text(clean_channel_name(nome))):
        if variante:
            ids.update(por_nome.get(variante, ()))
    return ids


# ---------------------------------------------------------------------------
# Fontes XMLTV (i.mjh.nz e TV UFOP)
# ---------------------------------------------------------------------------

def processar_xmltv(
    ctx: Contexto,
    fonte: str,
    dados: bytes,
    mapa_ids: dict[str, set[str]] | None = None,
    aliases_nome: dict[str, set[str]] | None = None,
) -> dict:
    mapa: dict[str, set[str]] = defaultdict(set)
    for origem, destinos in (mapa_ids or {}).items():
        mapa[origem].update(destinos)
    stats = {"canais_fonte": 0, "canais_casados": 0, "programas": 0}
    vistos = set()
    try:
        for _evento, elem in ET.iterparse(BytesIO(dados), events=("end",)):
            tag = elem.tag.rsplit("}", 1)[-1]
            if tag == "channel":
                stats["canais_fonte"] += 1
                cid = elem.attrib.get("id", "")
                if cid:
                    destinos = set(mapa.get(cid, set()))
                    for filho in elem:
                        if filho.tag.rsplit("}", 1)[-1] == "display-name" and filho.text:
                            destinos.update(ids_por_nome(ctx.por_nome, filho.text))
                            if aliases_nome:
                                destinos.update(aliases_nome.get(norm_text(filho.text), ()))
                    if destinos:
                        mapa[cid].update(destinos)
                        vistos.add(cid)
                elem.clear()
            elif tag == "programme":
                cid = elem.attrib.get("channel", "")
                destinos = mapa.get(cid)
                if destinos:
                    inicio = parse_data_xmltv(elem.attrib.get("start", ""))
                    fim = parse_data_xmltv(elem.attrib.get("stop", ""))
                    if inicio and fim:
                        titulo = ""
                        descricao = ""
                        categoria = ""
                        for filho in elem:
                            subtag = filho.tag.rsplit("}", 1)[-1]
                            if subtag == "title" and not titulo:
                                titulo = "".join(filho.itertext())
                            elif subtag == "desc" and not descricao:
                                descricao = "".join(filho.itertext())
                            elif subtag == "category" and not categoria:
                                categoria = "".join(filho.itertext())
                        for tvg_id in destinos:
                            if adicionar_programa(ctx, fonte, tvg_id, inicio, fim, titulo, descricao, categoria):
                                stats["programas"] += 1
                elem.clear()
            elif tag == "tv":
                elem.clear()
    except ET.ParseError as exc:
        raise RuntimeError(f"XMLTV inválido: {exc}") from exc
    stats["canais_casados"] = len(vistos)
    return stats


def fonte_xmltv_remota(
    ctx: Contexto,
    fonte: str,
    url: str,
    mapa_ids: dict[str, set[str]] | None = None,
    aliases_nome: dict[str, set[str]] | None = None,
) -> dict:
    dados = baixar(url, timeout=90)
    if dados[:2] == b"\x1f\x8b":
        dados = gzip.decompress(dados)
    return processar_xmltv(ctx, fonte, dados, mapa_ids, aliases_nome)


def fonte_tvufop(ctx: Contexto) -> dict:
    if "TVUFOP.br" not in ctx.por_tvg:
        return {"canais_fonte": 0, "canais_casados": 0, "programas": 0}
    dados = baixar("https://app.tvufop.com.br/epg/epg_tvufop_web.xml", timeout=60)
    return processar_xmltv(ctx, "tvufop", dados, {"TVUFOP.br@HD": {"TVUFOP.br"}, "TVUFOP.br": {"TVUFOP.br"}})


# ---------------------------------------------------------------------------
# Fonte oficial: EBC / TV Brasil
# ---------------------------------------------------------------------------

_EBC_ROW_RE = re.compile(
    r'<div class="[^"]*\bhorario\b[^"]*">\s*<span[^>]*>(.*?)</span>\s*</div>\s*'
    r'<div class="[^"]*\bnomeprograma\b[^"]*">\s*(?:<a[^>]*>(.*?)</a>)?',
    re.S | re.I,
)
_HORA_RE = re.compile(r"^(\d{1,2}):(\d{2})$")


def _parse_ebc_pagina(data_pagina: date, texto: str, ctx: Contexto) -> int:
    linhas: list[tuple[str, str]] = []
    for m in _EBC_ROW_RE.finditer(texto):
        hora = limpar_texto(m.group(1))
        if not _HORA_RE.match(hora):
            continue
        titulo = limpar_texto(m.group(2) or "")
        linhas.append((hora, titulo))
    if not linhas:
        return 0

    dia = data_pagina
    anterior_inicio: datetime | None = None
    programas_pagina: list[Programa] = []
    for hora, titulo in linhas:
        m = _HORA_RE.match(hora)
        assert m
        inicio = datetime(dia.year, dia.month, dia.day, int(m.group(1)), int(m.group(2)), tzinfo=TZ_BR)
        if anterior_inicio and inicio < anterior_inicio:
            dia += timedelta(days=1)
            inicio = datetime(dia.year, dia.month, dia.day, int(m.group(1)), int(m.group(2)), tzinfo=TZ_BR)
        anterior_inicio = inicio
        if programas_pagina and programas_pagina[-1]["stop"] is None:
            programas_pagina[-1]["stop"] = inicio
        if titulo:
            programas_pagina.append({
                "start": inicio.astimezone(TZ_UTC),
                "stop": None,
                "title": titulo,
            })

    adicionados = 0
    for p in programas_pagina:
        if p["stop"] is None:
            p["stop"] = p["start"] + timedelta(minutes=30)
        if adicionar_programa(ctx, "ebc", "TVBrasil.br", p["start"], p["stop"], p["title"]):
            adicionados += 1
    return adicionados


def fonte_ebc(ctx: Contexto) -> dict:
    stats = {"canais_fonte": 1, "canais_casados": 0, "programas": 0}
    if "TVBrasil.br" not in ctx.por_tvg:
        return stats
    hoje = datetime.now(TZ_BR).date()
    for delta in (-1, 0, 1, 2):
        dia = hoje + timedelta(days=delta)
        url = f"https://tvbrasil.ebc.com.br/programacao/{dia:%Y%m%d}/2"
        try:
            texto = baixar(url, timeout=30).decode("utf-8", "replace")
        except Exception as exc:  # noqa: BLE001
            print(f"  AVISO EBC {dia}: {exc}", file=sys.stderr)
            continue
        qtd = _parse_ebc_pagina(dia, texto, ctx)
        if qtd:
            stats["canais_casados"] = 1
            stats["programas"] += qtd
    return stats


# ---------------------------------------------------------------------------
# Fonte oficial: Rede Século 21
# ---------------------------------------------------------------------------

def _parse_hora_local(data_str: str, hora_str: str) -> datetime | None:
    m = re.match(r"^(\d{1,2}):(\d{2})$", (hora_str or "").strip())
    if not m:
        return None
    try:
        base = datetime.strptime(data_str, "%Y-%m-%d").replace(tzinfo=TZ_BR)
    except ValueError:
        return None
    return base + timedelta(hours=int(m.group(1)), minutes=int(m.group(2)))


def fonte_seculo21(ctx: Contexto) -> dict:
    stats = {"canais_fonte": 1, "canais_casados": 0, "programas": 0}
    if "RedeSeculo21.br" not in ctx.por_tvg:
        return stats
    hoje = datetime.now(TZ_BR).date()
    for delta in (-1, 0, 1, 2):
        dia = hoje + timedelta(days=delta)
        url = f"https://os.asj.org.br/api/public/programs/schedule/{dia:%Y-%m-%d}"
        try:
            dados = json.loads(baixar(url, timeout=30).decode("utf-8", "replace"))
        except Exception as exc:  # noqa: BLE001
            print(f"  AVISO Rede Século 21 {dia}: {exc}", file=sys.stderr)
            continue
        for item in (dados.get("data") or {}).get("programs") or []:
            prog = item.get("program") or {}
            data_item = item.get("date") or dia.isoformat()
            inicio = _parse_hora_local(data_item, item.get("start", ""))
            fim = _parse_hora_local(data_item, item.get("end", ""))
            if not inicio or not fim:
                continue
            if fim <= inicio:
                fim += timedelta(days=1)
            if adicionar_programa(
                ctx, "seculo21", "RedeSeculo21.br",
                inicio, fim, prog.get("title", ""), prog.get("description", ""), prog.get("category", ""),
            ):
                stats["canais_casados"] = 1
                stats["programas"] += 1
    return stats


# ---------------------------------------------------------------------------
# Fonte mi.tv
# ---------------------------------------------------------------------------

def _carregar_canais_mi() -> list[dict]:
    dados = baixar(MI_CHANNELS_URL, timeout=30)
    root = ET.fromstring(dados)
    canais = []
    for elem in root.findall("channel"):
        canais.append({
            "site_id": elem.attrib.get("site_id", ""),
            "xmltv_id": elem.attrib.get("xmltv_id", ""),
            "nome": (elem.text or "").strip(),
        })
    return canais


def montar_mapa_mi(ctx: Contexto, config_mi: list[dict]) -> dict[str, str]:
    """Retorna tvg_id -> site_id do mi.tv."""
    br = [item for item in config_mi if item["site_id"].startswith("br#")]

    # Preferência 1: xmltv_id do iptv-org compatível com o nosso tvg-id,
    # mesmo quando o nome de exibição do mi.tv é diferente.
    base_para_tvg: dict[str, list[str]] = defaultdict(list)
    for tvg_id in ctx.por_tvg:
        base_para_tvg[base_id(tvg_id)].append(tvg_id)
    mapa: dict[str, str] = {}
    for item in br:
        xmltv_id = item.get("xmltv_id") or ""
        if not xmltv_id:
            continue
        for tvg_id in base_para_tvg.get(base_id(xmltv_id), []):
            mapa.setdefault(tvg_id, item["site_id"])

    candidatos_por_tvg: dict[str, list[dict]] = defaultdict(list)
    for item in br:
        for tvg_id in ids_por_nome(ctx.por_nome, item["nome"]):
            candidatos_por_tvg[tvg_id].append(item)

    for tvg_id, candidatos in candidatos_por_tvg.items():
        if tvg_id in mapa:
            continue
        base_tvg = base_id(tvg_id)
        # Preferência 2: xmltv_id compatível entre os candidatos por nome.
        escolhido = None
        for c in candidatos:
            if c["xmltv_id"] and base_id(c["xmltv_id"]) == base_tvg:
                escolhido = c
                break
        # Preferência 3: candidato com xmltv_id preenchido.
        if escolhido is None:
            for c in candidatos:
                if c["xmltv_id"]:
                    escolhido = c
                    break
        # Preferência 4: primeiro candidato.
        if escolhido is None:
            escolhido = candidatos[0]
        if escolhido:
            mapa[tvg_id] = escolhido["site_id"]

    # Aliases manuais têm prioridade.
    for tvg_id, site_id in ALIASES_MI.items():
        if tvg_id in ctx.por_tvg:
            mapa[tvg_id] = site_id
    return mapa


def _clean_mi(valor: str) -> str:
    return limpar_texto(valor)


def _parse_mi_pagina(texto: str, dia: date) -> list[Programa]:
    itens = re.findall(r"<li[^>]*>(.*?)</li>", texto, flags=re.S)
    programas: list[Programa] = []
    offset_dias = 0
    anterior_inicio: datetime | None = None
    for bloco in itens:
        mt = re.search(r'<span class="time">\s*([^<]+?)\s*</span>', bloco)
        mh = re.search(r"<h2[^>]*>(.*?)</h2>", bloco, flags=re.S)
        if not mt or not mh:
            continue
        m = _HORA_RE.match(html.unescape(mt.group(1)).strip())
        if not m:
            continue
        titulo = _clean_mi(mh.group(1))
        if not titulo:
            continue
        # Os horários do mi.tv já estão no horário de Brasília (o site exibe em BRT).
        inicio = datetime(dia.year, dia.month, dia.day, int(m.group(1)), int(m.group(2)), tzinfo=TZ_BR)
        inicio += timedelta(days=offset_dias)
        if anterior_inicio and inicio < anterior_inicio:
            offset_dias += 1
            inicio += timedelta(days=1)
        anterior_inicio = inicio

        mcat = re.search(r'<span class="sub-title">(.*?)</span>', bloco, flags=re.S)
        mdesc = re.search(r'<p class="synopsis">(.*?)</p>', bloco, flags=re.S)
        categoria = _clean_mi(mcat.group(1)) if mcat else ""
        descricao = _clean_mi(mdesc.group(1)) if mdesc else ""
        if programas:
            programas[-1]["stop"] = inicio
        programas.append({
            "start": inicio,
            "stop": inicio + timedelta(hours=1),
            "title": titulo,
            "desc": descricao,
            "category": categoria,
        })
    return programas


def fonte_mi_tv(ctx: Contexto) -> dict:
    stats = {"canais_fonte": 0, "canais_casados": 0, "programas": 0}
    try:
        config_mi = _carregar_canais_mi()
    except Exception as exc:  # noqa: BLE001
        print(f"  AVISO mi.tv: não foi possível carregar a lista de canais: {exc}", file=sys.stderr)
        return stats
    mapa = montar_mapa_mi(ctx, config_mi)
    if not mapa:
        return stats
    stats["canais_fonte"] = len(mapa)
    hoje = datetime.now(TZ_BR).date()
    tarefas = []
    for tvg_id, site_id in sorted(mapa.items()):
        pais, slug = site_id.split("#", 1)
        for delta in (-1, 0, 1, 2):
            dia = hoje + timedelta(days=delta)
            url = f"https://mi.tv/{pais}/async/channel/{slug}/{dia:%Y-%m-%d}/0"
            tarefas.append((tvg_id, dia, url))

    resultados: dict[str, list[Programa]] = defaultdict(list)
    falhas = 0

    def buscar(tarefa):
        tvg_id, dia, url = tarefa
        texto = baixar(url, timeout=25).decode("utf-8", "replace")
        return tvg_id, _parse_mi_pagina(texto, dia)

    with ThreadPoolExecutor(max_workers=6) as pool:
        futuros = [pool.submit(buscar, t) for t in tarefas]
        for fut in as_completed(futuros):
            try:
                tvg_id, programas = fut.result()
            except Exception:  # noqa: BLE001
                falhas += 1
                continue
            resultados[tvg_id].extend(programas)

    for tvg_id, programas in resultados.items():
        # Junta os dias, remove duplicatas pelo horário de início e conserta sobreposições.
        por_inicio: dict[datetime, Programa] = {}
        for p in programas:
            chave = p["start"]
            atual = por_inicio.get(chave)
            if atual is None or (len(p.get("desc", "")) + len(p.get("category", ""))) > (
                len(atual.get("desc", "")) + len(atual.get("category", ""))
            ):
                por_inicio[chave] = p
        ordenados = sorted(por_inicio.values(), key=lambda p: p["start"])
        for i, p in enumerate(ordenados):
            if i + 1 < len(ordenados) and p["stop"] > ordenados[i + 1]["start"]:
                p["stop"] = ordenados[i + 1]["start"]
            if p["stop"] <= p["start"]:
                p["stop"] = p["start"] + timedelta(minutes=30)
        adicionou = False
        for p in ordenados:
            if adicionar_programa(
                ctx, "mi.tv", tvg_id, p["start"], p["stop"], p["title"], p.get("desc", ""), p.get("category", "")
            ):
                stats["programas"] += 1
                adicionou = True
        if adicionou:
            stats["canais_casados"] += 1
    if falhas:
        print(f"  AVISO mi.tv: {falhas} requisição(ões) falharam", file=sys.stderr)
    return stats


# ---------------------------------------------------------------------------
# Fonte Vivo Play
# ---------------------------------------------------------------------------

def fonte_vivo(ctx: Contexto) -> dict:
    """Usa a API pública de programação da Vivo Play para canais sem grade no mi.tv."""
    stats = {"canais_fonte": 0, "canais_casados": 0, "programas": 0}
    por_pid: dict[str, list[str]] = defaultdict(list)
    for tvg_id, pid in VIVO_CANAIS.items():
        if tvg_id in ctx.por_tvg:
            por_pid[pid].append(tvg_id)
    stats["canais_fonte"] = len(por_pid)
    if not por_pid:
        return stats

    # A API limita a janela por requisição; usa blocos de 2 dias com sobreposição.
    janelas: list[tuple[int, int]] = []
    cursor = ctx.inicio
    while cursor < ctx.fim:
        limite = min(cursor + timedelta(days=2), ctx.fim)
        janelas.append((int(cursor.timestamp()), int(limite.timestamp())))
        cursor = limite

    for pid, tvg_ids in por_pid.items():
        adicionou_canal = False
        for inicio_ts, fim_ts in janelas:
            url = VIVO_URL.format(inicio=inicio_ts, fim=fim_ts, pid=pid)
            try:
                dados = json.loads(baixar(url, timeout=40).decode("utf-8", "replace"))
            except Exception as exc:  # noqa: BLE001
                print(f"  AVISO Vivo {pid}: {exc}", file=sys.stderr)
                continue
            for item in dados.get("Content") or []:
                try:
                    inicio = datetime.fromtimestamp(int(item.get("Start")), tz=TZ_UTC)
                    fim = datetime.fromtimestamp(int(item.get("End")), tz=TZ_UTC)
                except (TypeError, ValueError, OSError):
                    continue
                for tvg_id in tvg_ids:
                    if adicionar_programa(
                        ctx, "vivo", tvg_id, inicio, fim,
                        item.get("Title", ""), item.get("Description", ""),
                    ):
                        stats["programas"] += 1
                        adicionou_canal = True
        if adicionou_canal:
            stats["canais_casados"] += 1
    return stats


# ---------------------------------------------------------------------------
# Fonte Claro TV
# ---------------------------------------------------------------------------

def _parse_claro_data(valor: str) -> datetime | None:
    """O guia da Claro informa o horário local de Brasília com sufixo Z."""
    texto = (valor or "").strip()
    for formato in ("%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%dT%H:%M:%S.%fZ", "%Y-%m-%dT%H:%MZ"):
        try:
            return datetime.strptime(texto, formato).replace(tzinfo=TZ_BR).astimezone(TZ_UTC)
        except ValueError:
            continue
    return None


def fonte_claro(ctx: Contexto) -> dict:
    """Usa o guia público da Claro TV para canais sem grade nas demais fontes."""
    stats = {"canais_fonte": 0, "canais_casados": 0, "programas": 0}
    alvos: dict[str, list[str]] = defaultdict(list)
    for tvg_id, site_id in CLARO_CANAIS.items():
        if tvg_id in ctx.por_tvg:
            alvos[site_id].append(tvg_id)
    stats["canais_fonte"] = len(alvos)
    if not alvos:
        return stats

    margem = timedelta(days=1)
    janela_inicio = (ctx.inicio - margem).astimezone(TZ_BR).strftime("%Y-%m-%dT%H:%M:%SZ")
    janela_fim = (ctx.fim + margem).astimezone(TZ_BR).strftime("%Y-%m-%dT%H:%M:%SZ")
    janela = f"{janela_inicio}+TO+{janela_fim}"

    for site_id, tvg_ids in alvos.items():
        cidade = site_id.split("_", 1)[0]
        url = CLARO_URL.format(site_id=site_id, cidade=cidade, janela=janela)
        try:
            dados = json.loads(baixar(url, timeout=40).decode("utf-8", "replace"))
        except Exception as exc:  # noqa: BLE001
            print(f"  AVISO Claro {site_id}: {exc}", file=sys.stderr)
            continue
        adicionou_canal = False
        for item in (dados.get("response") or {}).get("docs") or []:
            inicio = _parse_claro_data(item.get("dh_inicio", ""))
            fim = _parse_claro_data(item.get("dh_fim", ""))
            if not inicio or not fim:
                continue
            for tvg_id in tvg_ids:
                if adicionar_programa(
                    ctx, "claro", tvg_id, inicio, fim,
                    item.get("titulo", ""), categoria=item.get("genero", ""),
                ):
                    stats["programas"] += 1
                    adicionou_canal = True
        if adicionou_canal:
            stats["canais_casados"] += 1
    return stats


# ---------------------------------------------------------------------------
# Escolha, deduplicação e saída
# ---------------------------------------------------------------------------

def _fonte_utilizavel(fonte: str, canal: Canal, programas: list[Programa]) -> bool:
    titulos = {norm_text(p["title"]) for p in programas if p.get("title")}
    if not titulos:
        return False
    if fonte in ("pluto", "samsung", "plex"):
        inicios = {p["start"] for p in programas}
        # Um único programa (ou dois horários) é grade de preenchimento.
        if len(inicios) <= 1:
            return False
        if len(titulos) == 1:
            unico = next(iter(titulos))
            nomes_canal = {norm_text(n) for n in canal.nomes} | {norm_text(canal.tvg_id)}
            # Canal 24h de uma série só: o título igual ao canal é legítimo quando
            # há vários episódios/horários diferentes na grade.
            if len(inicios) <= 2 and (unico in nomes_canal or unico in {"pluto tv", "samsung tv plus"}):
                return False
    return True


def _deduplicar(programas: list[Programa]) -> list[Programa]:
    por_inicio: dict[datetime, Programa] = {}
    for p in programas:
        atual = por_inicio.get(p["start"])
        if atual is None:
            por_inicio[p["start"]] = p
        else:
            pontuacao = (len(p.get("desc", "")), p["stop"] - p["start"])
            pontuacao_atual = (len(atual.get("desc", "")), atual["stop"] - atual["start"])
            if pontuacao > pontuacao_atual:
                por_inicio[p["start"]] = p
    ordenados = sorted(por_inicio.values(), key=lambda p: p["start"])
    for i, p in enumerate(ordenados):
        if p["stop"] <= p["start"]:
            p["stop"] = p["start"] + timedelta(minutes=30)
        if i + 1 < len(ordenados) and p["stop"] > ordenados[i + 1]["start"]:
            p["stop"] = ordenados[i + 1]["start"]
    return [p for p in ordenados if p["stop"] > p["start"]]


def escolher_programas(ctx: Contexto) -> tuple[dict[str, tuple[str, list[Programa]]], list[str]]:
    escolhidos: dict[str, tuple[str, list[Programa]]] = {}
    fontes_por_canal: dict[str, str] = {}
    ignorados: list[str] = []
    for canal in ctx.canais:
        for fonte in PRIORIDADE_FONTES:
            programas = ctx.stores.get(fonte, {}).get(canal.tvg_id, [])
            if not programas:
                continue
            limpos = _deduplicar(programas)
            if not limpos:
                continue
            if not _fonte_utilizavel(fonte, canal, limpos):
                ignorados.append(f"{canal.nome} [{fonte}]")
                continue
            escolhidos[canal.tvg_id] = (fonte, limpos)
            fontes_por_canal[fonte] = fontes_por_canal.get(fonte, 0) + 1
            break
    return escolhidos, ignorados


def _esc_attr(valor: str) -> str:
    return escape(valor, {'"': "&quot;"})


def escrever_saidas(
    ctx: Contexto,
    escolhidos: dict[str, tuple[str, list[Programa]]],
    total_entradas: int,
) -> dict:
    SAIDA_DIR.mkdir(parents=True, exist_ok=True)
    linhas = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<!DOCTYPE tv SYSTEM "xmltv.dtd">',
        (
            f'<tv generator-info-name="Listas-IPTV-Brasil" '
            f'generator-info-url="https://github.com/{OWNER}/{REPO}">'
        ),
    ]
    for canal in ctx.canais:
        if canal.tvg_id not in escolhidos:
            continue
        linhas.append(f'  <channel id="{_esc_attr(canal.tvg_id)}">')
        for nome in canal.nomes[:3]:
            linhas.append(f'    <display-name lang="pt">{escape(nome)}</display-name>')
        linhas.append("  </channel>")

    total_programas = 0
    for canal in ctx.canais:
        if canal.tvg_id not in escolhidos:
            continue
        _fonte, programas = escolhidos[canal.tvg_id]
        for p in programas:
            total_programas += 1
            linhas.append(
                f'  <programme start="{formatar_data_xmltv(p["start"])}" '
                f'stop="{formatar_data_xmltv(p["stop"])}" channel="{_esc_attr(canal.tvg_id)}">'
            )
            linhas.append(f'    <title lang="pt">{escape(p["title"])}</title>')
            if p.get("desc"):
                linhas.append(f'    <desc lang="pt">{escape(p["desc"])}</desc>')
            if p.get("category"):
                linhas.append(f'    <category lang="pt">{escape(p["category"])}</category>')
            linhas.append("  </programme>")
    linhas.append("</tv>")
    xml_texto = "\n".join(linhas) + "\n"
    SAIDA_XML.write_text(xml_texto, encoding="utf-8")
    with gzip.open(SAIDA_GZ, "wb", compresslevel=9) as gz:
        gz.write(xml_texto.encode("utf-8"))

    contagem_fontes = Counter(fonte for fonte, _ in escolhidos.values())
    canais_sem_epg = [c.nome for c in ctx.canais if c.tvg_id not in escolhidos]
    entradas_com_epg = sum(c.entradas for c in ctx.canais if c.tvg_id in escolhidos)
    cobertura = {
        "gerado_em": ctx.agora.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "janela_inicio": ctx.inicio.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "janela_fim": ctx.fim.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "arquivo": "epg/brasil.xml",
        "url_publica": EPG_URL,
        "url_gzip": PAGES_URL + "epg/brasil.xml.gz",
        "url_cobertura": EPG_COBERTURA_URL,
        "total_entradas_lista": total_entradas,
        "entradas_com_epg": entradas_com_epg,
        "total_canais_lista": len(ctx.canais),
        "canais_com_epg": len(escolhidos),
        "canais_sem_epg": len(ctx.canais) - len(escolhidos),
        "total_programas": total_programas,
        "fontes": dict(sorted(contagem_fontes.items(), key=lambda kv: (-kv[1], kv[0]))),
        "canais": [
            {
                "tvg_id": canal.tvg_id,
                "nome": canal.nome,
                "fonte": escolhidos[canal.tvg_id][0],
                "programas": len(escolhidos[canal.tvg_id][1]),
            }
            for canal in ctx.canais
            if canal.tvg_id in escolhidos
        ],
        "canais_sem_epg_lista": canais_sem_epg,
    }
    SAIDA_COBERTURA.write_text(json.dumps(cobertura, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return cobertura


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> int:
    print("=== Gerando EPG XMLTV Brasil ===")
    canais, por_tvg, por_nome, total_entradas = carregar_canais()
    agora = datetime.now(TZ_UTC)
    ctx = Contexto(
        canais=canais,
        por_tvg=por_tvg,
        por_nome=por_nome,
        agora=agora,
        inicio=agora - JANELA_PASSADO,
        fim=agora + JANELA_FUTURO,
    )
    print(f"  Entradas de TV na Lista Completa: {total_entradas} ({len(canais)} tvg-ids únicos; rádios fora do EPG)")

    fontes = [
        ("ebc", lambda: fonte_ebc(ctx)),
        ("seculo21", lambda: fonte_seculo21(ctx)),
        ("tvufop", lambda: fonte_tvufop(ctx)),
        ("mi.tv", lambda: fonte_mi_tv(ctx)),
        ("vivo", lambda: fonte_vivo(ctx)),
        ("claro", lambda: fonte_claro(ctx)),
    ]
    for nome, fn in fontes:
        try:
            st = fn()
            print(
                f"  {nome:8s}: fonte={st['canais_fonte']:3d} casados={st['canais_casados']:3d} "
                f"programas={st['programas']:5d}"
            )
        except Exception as exc:  # noqa: BLE001
            print(f"  AVISO fonte {nome} falhou: {exc}", file=sys.stderr)

    for fonte, url in FONTES_XMLTV:
        try:
            st = fonte_xmltv_remota(
                ctx, fonte, url,
                ALIASES_XMLTV_IDS.get(fonte),
                ALIASES_XMLTV_NOMES.get(fonte),
            )
            print(
                f"  {fonte:8s}: fonte={st['canais_fonte']:4d} casados={st['canais_casados']:3d} "
                f"programas={st['programas']:5d}"
            )
        except Exception as exc:  # noqa: BLE001
            print(f"  AVISO fonte {fonte} falhou: {exc}", file=sys.stderr)

    escolhidos, ignorados = escolher_programas(ctx)
    if len(escolhidos) < MIN_CANAIS_EPG:
        print(
            f"ERRO: apenas {len(escolhidos)} canais com EPG (mínimo {MIN_CANAIS_EPG}); "
            "mantendo o último EPG publicado.",
            file=sys.stderr,
        )
        return 1
    if ignorados:
        print(f"  Grades ignoradas (placeholder): {', '.join(ignorados[:8])}"
              + (f" (+{len(ignorados) - 8})" if len(ignorados) > 8 else ""))
    cobertura = escrever_saidas(ctx, escolhidos, total_entradas)
    print(
        f"  EPG: {cobertura['canais_com_epg']}/{cobertura['total_canais_lista']} tvg-ids "
        f"({cobertura['entradas_com_epg']}/{cobertura['total_entradas_lista']} entradas de TV), "
        f"{cobertura['total_programas']} programas"
    )
    print(f"  Fontes: {cobertura['fontes']}")
    print(
        f"  Arquivos: {SAIDA_XML.relative_to(ROOT)} ({SAIDA_XML.stat().st_size} bytes), "
        f"{SAIDA_GZ.relative_to(ROOT)} ({SAIDA_GZ.stat().st_size} bytes), "
        f"{SAIDA_COBERTURA.relative_to(ROOT)}"
    )
    print(f"  URL pública: {EPG_URL}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
