#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Regras de filtragem: blocklist de TV paga, hosts suspeitos, idioma e credenciais."""
from __future__ import annotations

import re
import unicodedata

from m3u_core import Entry, clean_channel_name, norm_text, url_host


def strip_acc(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "")
    return "".join(c for c in s if not unicodedata.combining(c)).lower()


def _rx(patterns):
    alt = "|".join(patterns)
    return re.compile(r"(?<![a-z0-9])(?:" + alt + r")(?![a-z0-9])", re.I)


# Marcas de TV paga / retransmissão paga (aplicadas SOMENTE a fontes mistas)
PAID_PATTERNS = [
    r"globo", r"globoplay", r"globonews", r"globosat", r"globomovies",
    r"gnt", r"multishow", r"spor ?tv", r"premiere", r"telecine", r"megapix",
    r"canal brasil", r"canal viva", r"viva", r"modo viagem", r"bem sim", r"ge fast", r"gloob",
    r"combate", r"canal off", r"bis", r"usebis",
    r"tv bahia", r"tv anhanguera", r"tv tem", r"tv integracao", r"tv morena", r"tv verdes mares",
    r"tv liberdade", r"tv cabo branco", r"tv paraiba", r"tv sergipe", r"tv amazonas", r"tv tapajos",
    r"tv mirante", r"tv grande rio", r"tv petrolina", r"tv asa branca", r"tv subae", r"tv santa cruz",
    r"tv sudoeste", r"tv oeste", r"tv centro america", r"tv rio sul", r"tv costa verde", r"tv vanguarda",
    r"tv diario", r"tv fronteira", r"tv prudente", r"tv progresso", r"eptv", r"intertv", r"nsc tv",
    r"rbs tv", r"globo minas", r"globo rj", r"globo sp", r"globo brasilia", r"globo nordeste",
    r"globo ceara", r"globo goias", r"globo parana",
    r"band sports", r"bandnews", r"band news",
    r"espn", r"fox sports", r"fox", r"fox life", r"fox premium", r"fox movies", r"fox series",
    r"fox comedy", r"fox action", r"fx",
    r"star channel", r"star movies", r"star series", r"star life", r"star comedy", r"star action",
    r"star hits", r"star fun", r"star\+", r"disney", r"tnt", r"tbs", r"tcm", r"turner",
    r"warner", r"space", r"cartoon network", r"cartoonito", r"adult swim", r"boomerang",
    r"tooncast", r"nickelodeon", r"nick jr", r"nickonline", r"comedy central", r"paramount",
    r"mtv", r"bet", r"vh1", r"studio universal", r"universal", r"syfy", r"usa", r"amc",
    r"walking dead by amc", r"axn", r"sony", r"sundance", r"mgm", r"hbo", r"cinemax",
    r"discovery", r"animal planet", r"tlc", r"food network", r"hgtv", r"travel", r"home garden",
    r"investigation discovery", r"history", r"h2", r"a&e", r"lifetime", r"lmn", r"e!",
    r"bravo", r"woohoo", r"film ?& ?arts", r"eurochannel", r"prime box brazil", r"music box brazil",
    r"curta!", r"fashion tv", r"dreamworks", r"jimjam", r"tvcine", r"canal q", r"hollywood",
    r"odisseia", r"tvseries", r"tv series",
    r"sport ?tv", r"benfica tv", r"eurosport", r"eleven sports", r"dazn",
    r"cnn brasil", r"cnn portugal", r"sic noticias", r"sic mulher", r"sic radical", r"sic caras",
    r"tvi ficcao", r"tvi reality", r"tvi internacional", r"sic internacional",
    r"jovem pan news",
]
PAID_RE = _rx(PAID_PATTERNS)

# Exceções explícitas: canais abertos/FAST legítimos que contêm palavras da blocklist.
# Os padrões são comparados com o nome sem acentos (_clean), por isso não usam acentos.
PAID_EXCEPTIONS = [
    r"pluto tv record news",
    r"space today",
    r"tv max",
    # TCM Canal 10 / TCM 10 HD é emissora regional aberta (Mossoró/RN), não o canal pago TCM/Turner.
    r"tcm\s+(?:canal\s+)?10(?:\s+(?:hd|fhd|sd))?",
    # PUC TV (Bahia, Goiás etc.) é emissora universitária/aberta.
    r"puc tv [a-z]+(?:\s+(?:hd|fhd|sd))?",
    # Viva Web TV / Viva e Eduque / TV Terra Viva são canais locais gratuitos, não o Canal Viva pago.
    r"viva web tv(?:\s+ao vivo)?(?:\s+(?:hd|fhd|sd))?",
    r"viva e eduque(?:\s+(?:hd|fhd|sd))?",
    r"(?:tv )?terra viva(?:\s+(?:hd|fhd|sd)|\s*\([^)]*\))?",
    # Classique TV Séries é canal local gratuito (não confundir com "tv series" da blocklist).
    r"classique tv series?(?:\s+\d+)?(?:\s+ao vivo)?(?:\s+(?:hd|fhd|sd))?",
    # TV Diário (Sertão, Macapá, Santa Maria, do Brasil) são emissoras locais/afiliadas gratuitas.
    r"tv diario (?:do sertao|do brasil|de macapa|macapa|de santa maria|santa maria)(?:\s+(?:hd|fhd|sd))?",
    # TV Sudoeste (Rede TV PR) é retransmissora local aberta.
    r"tv sudoeste\s*\(\s*rede ?tv!?\s*pr\s*\)(?:\s+(?:hd|fhd|sd))?",
]
PAID_EXCEPTION_RE = _rx(PAID_EXCEPTIONS)

# Nomes que denunciam conteúdo em inglês/outro idioma ou canais pagos em listas mistas
FOREIGN_BR_PATTERNS = [
    r"cbs news", r"failarmy", r"smithsonian", r"the pet collective", r"tastemade", r"homeful",
    r"world poker tour", r"blue bloods", r"csi:? miami", r"ncis", r"numbers", r"z nation",
    r"rookie blue", r"macgyver", r"diff.?rent strokes", r"kenan", r"icarly",
    r"star trek", r"jornada nas estrelas", r"south park", r"avatar", r"kfood",
    r"jimjam", r"wedotv", r"babyfirst", r"nuevo tiempo",
    r"eurosport", r"fifa\+", r"red bull tv", r"sbn tv", r"reino infantil",
    r"trace urban", r"fuel tv", r"rakuten", r"5-minute-crafts", r"ufc", r"premiere",
    r"ebs", r"akaku", r"cgtn", r"al jazeera", r"france 24", r"dw\b", r"nhk", r"arirang",
    r"cnn international", r"bbc news", r"sky news", r"africanews", r"trt world", r"bloomberg",
    r"cna international", r"ntd news", r"telesur", r"hispantv", r"press tv", r"\brt\b",
]
FOREIGN_RE = _rx(FOREIGN_BR_PATTERNS)

# Canais de Portugal que não devem entrar em lista brasileira
PT_NAME_RE = re.compile(r"\b(?:rtp|sic|tvi|cmtv|sport tv|benfica tv|artv|portugal)\b", re.I)
# Exceções brasileiras que usam siglas parecidas com canais de Portugal (SIC TV é emissora de Rondônia).
PT_NAME_EXCEPTIONS = [
    r"sic tv(?:\s+(?:hd|fhd|sd))?",
]
PT_NAME_EXCEPTION_RE = _rx(PT_NAME_EXCEPTIONS)

# Remoções manuais em fontes mistas BR (metadados errados, credenciais etc.)
BR_MANUAL_BLOCK = [
    r"assim e portugal",
    r"phoenix tv",
    r"tv escola",
    r"oportunidades tv",
]
BR_MANUAL_RE = _rx(BR_MANUAL_BLOCK)

# Hosts/IPs reconhecidos de TV paga/restream — bloqueados APENAS em fontes mistas.
# Fontes estritas (bitinfinitus, iptv-com, Free-TV) preservam seus próprios endereços.
BLOCKED_HOSTS = {
    "185.228.163.146", "50.7.120.34", "188.115.15.121", "151.80.18.177", "zntx.dyndns.org",
    "79.127.238.228", "45.185.15.154", "46.151.196.223", "195.178.110.110",
    "170.83.16.50", "186.219.52.187", "45.177.114.114", "45.177.114.115", "170.84.165.204",
    "143.14.134.107", "181.78.197.59", "190.83.2.182", "45.235.0.78", "170.82.202.31",
    "187.102.210.46", "15.204.246.24", "45.184.109.10", "38.250.174.39", "45.166.93.156",
    "cdn-5.nxplay.com.br", "cdn-6.nxplay.com.br", "media.cdntvms.com.br", "media2.cdntvms.com.br",
    "cdn-sp2.satlabscloud.com.br", "cdn-1.netplaygo.com.br",
    "vuvuu-geil-m3u8.yaskar661.work",
}

ADULT_RE = re.compile(
    r"(?<![a-z])(porn|xxx|adulto|adult|erotic|erotico|playboy|sexy|sexo|18\+|hentai|onlyfans|brazzers|hot ?girls?)(?![a-z])",
    re.I,
)

CRED_RE = re.compile(
    r"(?:^|[/?&])(?:live|movie|series)/[^/]+/[^/]+/\d+(?:\.\w+)?(?:$|[?&])|"
    r"(?:get\.php\?.*username=|username=[^&]+.*password=|user=[^&]+.*pass=)",
    re.I,
)

# Frequência FM no nome (mesmo critério do app Saimo TV para reconhecer rádio).
RADIO_FM_RE = re.compile(
    r"(?<![0-9a-z])[0-9]{2,3}[.,][0-9] ?(?:fm|mhz)(?![0-9a-z])|"
    r"(?<![0-9a-z])fm ?[0-9]{2,3}[.,][0-9](?![0-9a-z])",
    re.I,
)


def _clean(e: Entry) -> str:
    return strip_acc(clean_channel_name(e.name))


def is_radio(e: Entry) -> bool:
    """Identifica entradas de rádio (tipo=radio ou grupo de rádios)."""
    if (e.get("tipo") or "").strip().lower() == "radio":
        return True
    return "radio" in strip_acc(e.get("group-title"))


def paid_hit(e: Entry) -> str | None:
    # Rádios ficam fora do filtro de marcas pagas (BandNews FM, Jovem Pan News, Rádio Globo etc.).
    if is_radio(e):
        return None
    name = _clean(e)
    if PAID_EXCEPTION_RE.search(name):
        return None
    m = PAID_RE.search(name)
    return m.group(0) if m else None


def foreign_hit(e: Entry) -> str | None:
    if PAID_EXCEPTION_RE.search(_clean(e)):
        return None
    m = FOREIGN_RE.search(_clean(e))
    return m.group(0) if m else None


def pt_name_hit(e: Entry) -> str | None:
    name = _clean(e)
    if PT_NAME_EXCEPTION_RE.fullmatch(name):
        return None
    m = PT_NAME_RE.search(name)
    return m.group(0) if m else None


def pt_id_hit(e: Entry) -> str | None:
    tid = (e.get("tvg-id") or "").strip().lower()
    if re.search(r"\.pt(?:@|$)", tid):
        return tid
    return None


def br_manual_hit(e: Entry) -> str | None:
    m = BR_MANUAL_RE.search(_clean(e))
    return m.group(0) if m else None


def host_blocked(e: Entry) -> str | None:
    h = url_host(e.url)
    if h in BLOCKED_HOSTS:
        return h
    if h.endswith(".nxplay.com.br"):
        return h
    return None


def adult_hit(e: Entry) -> str | None:
    key = _clean(e) + " " + strip_acc(e.get("group-title"))
    m = ADULT_RE.search(key)
    return m.group(0) if m else None


def cred_hit(e: Entry) -> str | None:
    m = CRED_RE.search(e.url or "")
    return m.group(0) if m else None


def br_mixed_reason(e: Entry) -> str | None:
    """Motivo de exclusão de uma entrada de fonte mista brasileira, ou None se aceita."""
    for fn, label in (
        (cred_hit, "credenciais"),
        (adult_hit, "adulto"),
        (host_blocked, "host-bloqueado"),
        (br_manual_hit, "remocao-manual"),
        (pt_name_hit, "canal-portugal"),
        (pt_id_hit, "id-portugal"),
        (paid_hit, "marca-paga"),
        (foreign_hit, "idioma/estrangeiro"),
    ):
        hit = fn(e)
        if hit:
            return f"{label}: {hit}"
    return None
