#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Busca e aplica links alternativos para canais que pararam de funcionar.

Usado pelo monitor de saúde (`scripts/monitorar_listas.py`) quando uma URL
apresenta falha definitiva (HTTP 404/410, DNS inexistente, conexão recusada ou
URL inválida). As alternativas vêm dos catálogos-fonte já baixados para
`dados/cache/` (fontes estritas, mistas filtradas, internacionais e fontes
descobertas automaticamente), sempre passando pelos mesmos filtros de
legalidade/segurança do projeto. O candidato só substitui o link antigo depois
de ser testado e responder como stream válido.

As listas ativas são reescritas mantendo o `#EXTINF` original (nome, tvg-id,
logo, categoria/EPG), trocando apenas a URL e as diretivas (`#EXTVLCOPT` etc.)
do bloco. O histórico fica em `dados/saude_listas.json`.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import m3u_core as m
from filtros import (
    ADULT_RE, BLOCKED_HOSTS, CRED_RE, adult_hit, br_mixed_reason,
    cred_hit, host_blocked, is_radio, paid_hit,
)

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "dados" / "cache"
CACHE_INTL = CACHE / "internacional"
DESCOBERTAS = ROOT / "dados" / "fontes_descobertas.json"

MAX_CANDIDATOS_POR_CANAL = 4
MAX_HISTORICO = 1000

# arquivo de cache BR -> (chave/fonte, modo de filtragem, prioridade)
FONTES_BR = {
    "curadoria-publicos-br.m3u": ("curadoria-publicos-br", "estrita", 0),
    "curadoria-regionais-br.m3u": ("curadoria-regionais-br", "estrita", 1),
    "bitinfinitus-br.m3u8": ("bitinfinitus-br", "estrita", 2),
    "iptv-com-brasil.m3u": ("iptv-com-brasil", "estrita", 3),
    "free-tv-brasil.m3u8": ("free-tv-brasil", "estrita", 4),
    "helenfernanda-iptvlegal.m3u": ("helenfernanda-brasil", "mista", 10),
    "samuelsantos-br.m3u": ("samuelsantos-brasil", "mista", 11),
    "barretospti-brasil-verificados.m3u": ("barretospti-brasil", "mista", 12),
    "0uand-br.m3u": ("0uand-brasil", "mista", 13),
    "nexonic-br.m3u": ("nexonic-brasil", "mista", 14),
    "iptv-org-br.m3u": ("iptv-org-brasil", "mista", 15),
    "portais-web-br.m3u": ("portais-web-br", "mista", 16),
    "legado-joaoguidugli-fta-2021.m3u8": ("legado-joaoguidugli", "mista", 30),
    "legado-jrgmayo-brasil-pluto-2022.m3u": ("legado-jrgmayo-pluto", "mista", 31),
}


def _arquivos_candidatos() -> list[tuple[Path, str, str, str, int]]:
    """Retorna (caminho, grupo, chave, modo, prioridade) em ordem de prioridade."""
    itens: list[tuple[Path, str, str, str, int]] = []
    if CACHE.is_dir():
        for nome, (chave, modo, prio) in FONTES_BR.items():
            caminho = CACHE / nome
            if caminho.is_file():
                itens.append((caminho, "canais-brasil", chave, modo, prio))
    if CACHE_INTL.is_dir():
        for caminho in sorted(CACHE_INTL.glob("*.m3u")):
            nome = caminho.name
            if nome.startswith("free-tv-"):
                itens.append((caminho, "internacional", "free-tv", "intl_publico", 0))
            elif nome == "m3upt.m3u":
                itens.append((caminho, "internacional", "m3upt", "intl_publico", 1))
            elif nome.startswith("nexonic-"):
                itens.append((caminho, "internacional", "nexonic", "intl_mista", 2))
            elif nome.startswith("iptv-org-"):
                itens.append((caminho, "internacional", "iptv-org", "intl_mista", 3))
    # Fontes aceitas pela descoberta automática (sempre tratadas como mistas,
    # pois passam pelos mesmos filtros antes de entrar em qualquer lista).
    if DESCOBERTAS.is_file():
        try:
            dados = json.loads(DESCOBERTAS.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            dados = {}
        for i, fonte in enumerate(dados.get("fontes") or []):
            if not isinstance(fonte, dict) or not fonte.get("cache"):
                continue
            caminho = CACHE / str(fonte["cache"])
            if caminho.is_file():
                itens.append((
                    caminho, "canais-brasil", str(fonte.get("chave") or "descoberta"),
                    "mista", 20 + i,
                ))
    itens.sort(key=lambda x: (x[4], x[0].name))
    return itens


def _pais_entry(e: m.Entry) -> str:
    c = (e.get("tvg-country") or "").strip().upper()
    if re.fullmatch(r"[A-Z]{2}", c):
        return "UK" if c == "GB" else c
    tid = (e.get("tvg-id") or "").strip()
    mm = re.search(r"\.([A-Za-z]{2})(?:@[^@]*)?$", tid)
    if mm:
        c = mm.group(1).upper()
        return "UK" if c == "GB" else c
    return ""


def _pais_ativo(attrs: dict) -> str:
    c = str(attrs.get("tvg-country") or "").strip().upper()
    if re.fullmatch(r"[A-Z]{2}", c):
        return "UK" if c == "GB" else c
    return ""


def _id_base(valor: str) -> str:
    base = (valor or "").strip().lower().split("@", 1)[0]
    return base.strip()


def _chaves_entry(e: m.Entry) -> set[str]:
    chaves = set()
    for nome in (e.name, e.get("tvg-name") or ""):
        ident = m.channel_identity(nome)
        if ident:
            chaves.add(ident)
    return chaves


def _candidato_legal(e: m.Entry, grupo: str, modo: str) -> bool:
    url = (e.url or "").strip()
    if not url or not m.is_http_url(url):
        return False
    if not m.is_direct_stream(url) or m.is_youtube(url):
        return False
    nome = m.clean_channel_name(e.name)
    if not nome:
        return False
    if cred_hit(e) or adult_hit(e):
        return False
    if grupo == "canais-brasil":
        if modo == "estrita":
            return True
        return br_mixed_reason(e) is None
    # Internacional: públicos e comunitários têm filtros distintos.
    if modo == "intl_publico":
        if CRED_RE.search(url) or ADULT_RE.search(nome) or ADULT_RE.search(e.get("group-title", "")):
            return False
        if host_blocked(e):
            return False
        return True
    # misto internacional (nexonic/iptv-org): aplica também marcas pagas.
    if CRED_RE.search(url) or ADULT_RE.search(nome) or ADULT_RE.search(e.get("group-title", "")):
        return False
    if host_blocked(e) or paid_hit(e):
        return False
    import atualizar_internacional as ai  # import tardio evita ciclo em ferramentas isoladas
    return ai.motivo_exclusao_mista(e) is None


def _registrar_falha(
    planos: dict[str, dict],
    info: dict,
    u: str,
) -> None:
    rec = info.get(u) or {}
    attrs = rec.get("attrs") if isinstance(rec.get("attrs"), dict) else {}
    nome = rec.get("nome") or ""
    grupo = rec.get("grupo") if rec.get("grupo") in ("canais-brasil", "internacional") else "canais-brasil"
    chaves = set()
    for valor in (nome, attrs.get("tvg-name")):
        ident = m.channel_identity(str(valor or ""))
        if ident:
            chaves.add(ident)
    planos[u] = {
        "url": u,
        "nome": nome,
        "grupo": grupo,
        "pais": _pais_ativo(attrs),
        "chaves": chaves,
        "info": rec,
        "candidatos": [],
        "vezes": 0,
    }


def _casa_plano(planos: dict[str, dict], candidato: dict, e: m.Entry) -> list[str]:
    """Devolve as URLs de falha compatíveis com esta entrada candidata.

    A correspondência é feita pela identidade do nome do canal (nome limpo,
    sem tags de qualidade/provedor). Não usamos apenas o tvg-id porque várias
    fontes repetem o mesmo id para afiliadas/regionais diferentes (ex.: JTV
    Madura/Kediri, Rede TV SP/PR, SBT Nacional/afiliadas), o que trocaria um
    canal por outro.
    """
    alvos: list[str] = []
    chaves = _chaves_entry(e)
    if not chaves:
        return alvos
    pais_cand = _pais_entry(e)
    for u, plano in planos.items():
        if plano["grupo"] != candidato["grupo"]:
            continue
        if plano["grupo"] == "internacional":
            if plano["pais"] and pais_cand and plano["pais"] != pais_cand:
                continue
            if not plano["pais"] or not pais_cand:
                continue
        if chaves & plano["chaves"]:
            alvos.append(u)
    return alvos


def planejar_candidatos(
    falhas: list[str],
    info_ativas: dict[str, dict],
    urls_bloqueadas: set[str] | None = None,
) -> dict[str, list[dict]]:
    """Monta, para cada URL com falha, até N candidatos alternativos legais.

    `urls_bloqueadas` costuma conter URLs já arquivadas (para não reutilizar um
    link morto) e as próprias URLs que falharam nesta execução.
    """
    planos: dict[str, dict] = {}
    for u in falhas:
        _registrar_falha(planos, info_ativas, u)
    if not planos:
        return {}
    bloqueadas = {
        m.url_dedup_key(u) for u in (urls_bloqueadas or set()) if u
    }
    por_url: dict[str, set[str]] = {u: set() for u in planos}
    for caminho, grupo, chave, modo, prio in _arquivos_candidatos():
        try:
            entradas = m.parse_m3u_file(caminho)
        except Exception:
            continue
        for e in entradas:
            url = (e.url or "").strip()
            if not url:
                continue
            chave_url = m.url_dedup_key(url)
            if chave_url in bloqueadas:
                continue
            base = {"grupo": grupo}
            alvos = _casa_plano(planos, base, e)
            if not alvos:
                continue
            if not _candidato_legal(e, grupo, modo):
                continue
            diretivas = list(e.directives or [])
            for u in alvos:
                if url == u or chave_url == m.url_dedup_key(u):
                    continue
                if chave_url in por_url[u]:
                    continue
                if len(planos[u]["candidatos"]) >= MAX_CANDIDATOS_POR_CANAL:
                    continue
                por_url[u].add(chave_url)
                planos[u]["candidatos"].append({
                    "url": url,
                    "directives": diretivas,
                    "origem": chave,
                    "origem_arquivo": caminho.relative_to(ROOT).as_posix(),
                    "prioridade": prio,
                    "nome": m.clean_channel_name(e.name),
                })
    return {u: p["candidatos"] for u, p in planos.items() if p["candidatos"]}


def itens_de_teste(planos: dict[str, list[dict]]) -> list[tuple[str, list[str] | None]]:
    """Lista única de (url, diretivas) para testar em lote, preservando prioridade."""
    vistos: set[str] = set()
    itens: list[tuple[str, list[str] | None]] = []
    for u in sorted(planos):
        for cand in planos[u]:
            url = cand["url"]
            if url in vistos:
                continue
            vistos.add(url)
            itens.append((url, cand.get("directives") or []))
    return itens


def escolher_substituicoes(
    planos: dict[str, list[dict]],
    resultados: dict[str, tuple[str, str, int]],
) -> dict[str, dict]:
    """Escolhe o primeiro candidato que respondeu OK no teste."""
    escolhas: dict[str, dict] = {}
    for u in sorted(planos):
        for cand in planos[u]:
            res = resultados.get(cand["url"])
            if res and res[0] == "ok":
                escolhas[u] = dict(cand)
                break
    return escolhas


def _ler_blocos(caminho: Path) -> tuple[str, list[list[str]]]:
    texto = m.read_text_smart(caminho)
    linhas = texto.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    header = "#EXTM3U"
    for linha in linhas:
        if linha.strip().startswith("#EXTM3U"):
            header = linha.strip()
            break
    blocos: list[list[str]] = []
    atual: list[str] | None = None
    for bruta in linhas:
        linha = bruta.rstrip()
        s = linha.strip()
        if not s or s.startswith("#EXTM3U"):
            continue
        if s.startswith("#EXTINF"):
            atual = [linha]
        elif atual is not None:
            atual.append(linha)
            if not s.startswith("#"):
                blocos.append(atual)
                atual = None
    return header, blocos


def _url_bloco(bloco: list[str]) -> str:
    for linha in reversed(bloco):
        s = linha.strip()
        if s and not s.startswith("#"):
            return s
    return ""


def _texto_blocos(header: str, blocos: list[list[str]]) -> str:
    linhas = [header]
    for bloco in blocos:
        linhas.extend(bloco)
    return "\n".join(linhas) + "\n"


def _novo_bloco(bloco: list[str], novo: dict) -> list[str]:
    """Mantém o EXTINF original e troca URL/diretivas do bloco."""
    saida: list[str] = []
    url_inserida = False
    for linha in bloco:
        s = linha.strip()
        if not s:
            continue
        if s.startswith(("#EXTVLCOPT", "#KODIPROP", "#EXTHTTP")):
            continue
        if not s.startswith("#") and not url_inserida:
            saida.extend(novo.get("directives") or [])
            saida.append(novo["url"])
            url_inserida = True
            continue
        saida.append(linha)
    if not url_inserida:
        saida.extend(novo.get("directives") or [])
        saida.append(novo["url"])
    return saida


def aplicar_substituicoes(
    escolhas: dict[str, dict],
    info_ativas: dict[str, dict],
    alterados: set[str],
) -> dict[str, dict]:
    """Reescreve todos os arquivos ativos afetados trocando URL/diretivas."""
    if not escolhas:
        return {}
    por_arquivo: dict[str, list[str]] = {}
    for antiga in escolhas:
        rec = info_ativas.get(antiga) or {}
        for rel in rec.get("arquivos") or []:
            por_arquivo.setdefault(rel, []).append(antiga)

    ocorrencias: dict[str, int] = {u: 0 for u in escolhas}
    arquivos_por_url: dict[str, set[str]] = {u: set() for u in escolhas}
    for rel, antigas_no_arquivo in sorted(por_arquivo.items()):
        caminho = ROOT / rel
        if not caminho.is_file():
            continue
        header, blocos = _ler_blocos(caminho)
        mapa = {u: escolhas[u] for u in antigas_no_arquivo}
        urls_antigas = set(mapa)
        # URLs que permanecem no arquivo (não serão removidas/substituídas).
        ocupadas = {
            m.url_dedup_key(_url_bloco(b))
            for b in blocos
            if _url_bloco(b) not in urls_antigas
        }
        novos: list[list[str]] = []
        mudou = False
        for bloco in blocos:
            antiga = _url_bloco(bloco)
            if antiga not in mapa:
                novos.append(bloco)
                continue
            novo = mapa[antiga]
            chave_nova = m.url_dedup_key(novo["url"])
            if chave_nova in ocupadas:
                # Já existe o link novo neste arquivo: remove a entrada antiga
                # para não gerar URL duplicada.
                mudou = True
                ocorrencias[antiga] += 1
                arquivos_por_url[antiga].add(rel)
                continue
            novos.append(_novo_bloco(bloco, novo))
            ocupadas.add(chave_nova)
            mudou = True
            ocorrencias[antiga] += 1
            arquivos_por_url[antiga].add(rel)
        if mudou:
            texto = _texto_blocos(header, novos)
            tmp = caminho.with_name(caminho.name + ".tmp-recuperacao")
            tmp.write_text(texto, encoding="utf-8")
            tmp.replace(caminho)
            alterados.add(rel)

    resultado: dict[str, dict] = {}
    for antiga in escolhas:
        if ocorrencias.get(antiga, 0) <= 0:
            continue
        resultado[antiga] = {
            "arquivos": sorted(arquivos_por_url.get(antiga) or []),
            "ocorrencias": ocorrencias[antiga],
        }
    return resultado


def registrar_historico(estado: dict, registros: list[dict]) -> list[dict]:
    """Acrescenta registros de substituição ao histórico persistido (sem duplicar no dia)."""
    historico = estado.get("substituicoes")
    if not isinstance(historico, list):
        historico = []
    existentes = {
        (r.get("data"), r.get("url_antiga"), r.get("url_nova"))
        for r in historico if isinstance(r, dict)
    }
    novos = []
    for r in registros:
        chave = (r.get("data"), r.get("url_antiga"), r.get("url_nova"))
        if chave in existentes:
            continue
        historico.append(r)
        existentes.add(chave)
        novos.append(r)
    if len(historico) > MAX_HISTORICO:
        historico = historico[-MAX_HISTORICO:]
    estado["substituicoes"] = historico
    return novos
