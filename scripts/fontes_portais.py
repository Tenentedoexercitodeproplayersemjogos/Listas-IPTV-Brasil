#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Metadados dos portais/diretórios incorporados ao projeto.

Cada portal tem um snapshot em `dados/portais/<id>.json` com as entradas
normalizadas (TV, rádio ou link). Este arquivo só descreve os portais e a
ordem de exibição; a geração das listas fica em `scripts/atualizar_portais.py`.
"""
from __future__ import annotations

# tipo="oficial": portal/emissora que distribui seus próprios sinais.
# tipo="agregador": diretório/agregador de streams públicos (recebe filtro de marcas pagas).
PORTAIS = [
    {
        "id": "ketv",
        "nome": "KETV",
        "site": "https://www.ketv.com.br/",
        "url_fonte": "https://www.ketv.com.br/",
        "tipo": "agregador",
        "descricao": "Portal KETV com canais de TV ao vivo (abertos, esportes, filmes, gospel, desenhos, música e notícias).",
    },
    {
        "id": "soultv",
        "nome": "SoulTV",
        "site": "https://www.soultv.com.br/",
        "url_fonte": "https://www.soultv.com.br/",
        "tipo": "agregador",
        "descricao": "Plataforma SoulTV com canais FAST e lineares.",
    },
    {
        "id": "vidks",
        "nome": "VidKS TV",
        "site": "https://www.vidks.net/",
        "url_fonte": "https://www.vidks.net/",
        "tipo": "agregador",
        "descricao": "Portal VidKS TV. Os canais listados na página inicial entram como link do player oficial e o stream oficial da Band News (AMAGI) está incluído (o site estava com bloqueio Cloudflare no momento da coleta).",
    },
    {
        "id": "clubecanais",
        "nome": "Clube Canais",
        "site": "https://clubecanais.com.br/",
        "url_fonte": "https://clubecanais.com.br/",
        "tipo": "agregador",
        "descricao": "Diretório Clube Canais com canais brasileiros de TV.",
    },
    {
        "id": "olhosnatv",
        "nome": "Olhos na TV",
        "site": "https://www.olhosnatv.com.br/",
        "url_fonte": "https://www.olhosnatv.com.br/",
        "tipo": "agregador",
        "descricao": "Agregador Olhos na TV (feeds públicos do Blogger) com canais e streams HLS.",
    },
    {
        "id": "cxtv",
        "nome": "CXTv",
        "site": "https://www.cxtv.com.br/tv/paises/tvs-brasil",
        "url_fonte": "https://www.cxtv.com.br/tv/paises/tvs-brasil",
        "tipo": "agregador",
        "descricao": "Diretório CXTv — canais de TV do Brasil; entradas sem stream direto disponível ficam como link da página do canal.",
    },
    {
        "id": "runtime",
        "nome": "Runtime",
        "site": "https://runtime.tv/",
        "url_fonte": "https://runtime.tv/",
        "tipo": "oficial",
        "descricao": "Plataforma Runtime (canais FAST oficiais; URLs OTTera/AMAGI com parâmetros de IP removidos).",
    },
    {
        "id": "cultura",
        "nome": "TV Cultura",
        "site": "https://cultura.uol.com.br/aovivo/",
        "url_fonte": "https://cultura.uol.com.br/aovivo/",
        "tipo": "oficial",
        "descricao": "TV Cultura, Cultura Fast e rádios Cultura FM/Brasil (streams oficiais UOL).",
    },
    {
        "id": "tvgarden",
        "nome": "TV Garden",
        "site": "https://tvgarden.world/",
        "url_fonte": "https://tvgarden.world/",
        "tipo": "agregador",
        "descricao": "Portal TV Garden (diretório de TV e rádio por país/categoria), filtrando o Brasil.",
    },
    {
        "id": "sbt",
        "nome": "SBT",
        "site": "https://www.sbt.com.br/ao-vivo",
        "url_fonte": "https://www.sbt.com.br/ao-vivo",
        "tipo": "oficial",
        "descricao": "SBT ao vivo pelo player oficial (link).",
    },
    {
        "id": "redecentral",
        "nome": "Rede Central TV",
        "site": "https://redecentraltv.com.br/",
        "url_fonte": "https://redecentraltv.com.br/",
        "tipo": "agregador",
        "descricao": "Portal Rede Central TV com canais HLS e Dailymotion.",
    },
    {
        "id": "minasplay",
        "nome": "MinasPlay",
        "site": "https://minasplay.com/aovivo",
        "url_fonte": "https://minasplay.com/aovivo",
        "tipo": "oficial",
        "descricao": "MinasPlay — Rede Minas e Rádio Inconfidência pelos players oficiais (links).",
    },
    {
        "id": "redesuper",
        "nome": "Rede Super",
        "site": "https://www.redesuper.com.br/",
        "url_fonte": "https://www.redesuper.com.br/",
        "tipo": "oficial",
        "descricao": "Rede Super (TV e Rádio Super 100.5 FM) — streams oficiais.",
    },
    {
        "id": "dw",
        "nome": "DW",
        "site": "https://www.dw.com/pt-br/live-tv/channel-english",
        "url_fonte": "https://www.dw.com/pt-br/live-tv/channel-english",
        "tipo": "oficial",
        "descricao": "Deutsche Welle ao vivo (stream oficial em inglês).",
    },
    {
        "id": "france24",
        "nome": "France 24",
        "site": "https://www.france24.com/en/live",
        "url_fonte": "https://www.france24.com/en/live",
        "tipo": "oficial",
        "descricao": "France 24 ao vivo em vários idiomas (streams oficiais).",
    },
    {
        "id": "wowtv",
        "nome": "WowTV",
        "site": "https://wowtv.com.br/",
        "url_fonte": "https://wowtv.com.br/",
        "tipo": "agregador",
        "descricao": "Portal WowTV com canais FAST e WebTV.",
    },
    {
        "id": "mytuner",
        "nome": "myTuner Radio",
        "site": "https://mytuner-radio.com/pt/radio/pais/brazil-estacoes",
        "url_fonte": "https://mytuner-radio.com/pt/radio/pais/brazil-estacoes",
        "tipo": "agregador",
        "descricao": "Diretório myTuner Radio — top 900 estações brasileiras listadas (899 com stream direto decodificado); o diretório completo tem mais de 7.000 estações.",
    },
    {
        "id": "streema",
        "nome": "Streema",
        "site": "https://pt.streema.com/radios/country/Brazil-22",
        "url_fonte": "https://pt.streema.com/radios/country/Brazil-22",
        "tipo": "agregador",
        "descricao": "Diretório Streema — top 600 estações brasileiras listadas (580 com stream direto decodificado; o site limitou as páginas seguintes durante a coleta); o diretório completo tem mais de 14.000 estações.",
    },
    {
        "id": "lgchannels",
        "nome": "LG Channels",
        "site": "https://lgchannels.com/#/channelList",
        "url_fonte": "https://lgchannels.com/#/channelList",
        "tipo": "oficial",
        "descricao": "LG Channels — portal com canais FAST (a lineup Brasil não expõe URLs de stream na API pública web).",
    },
    {
        "id": "a12",
        "nome": "A12 / TV Aparecida",
        "site": "https://a12.com/tv/tv-ao-vivo/",
        "url_fonte": "https://a12.com/tv/tv-ao-vivo/",
        "tipo": "oficial",
        "descricao": "A12/TV Aparecida ao vivo (links oficiais e embed do YouTube).",
    },
    {
        "id": "cancaonova",
        "nome": "Canção Nova",
        "site": "https://tv.cancaonova.com/",
        "url_fonte": "https://tv.cancaonova.com/",
        "tipo": "oficial",
        "descricao": "TV Canção Nova ao vivo (portal oficial).",
    },
    {
        "id": "redevida",
        "nome": "Rede Vida",
        "site": "https://redevida.com.br/",
        "url_fonte": "https://redevida.com.br/",
        "tipo": "oficial",
        "descricao": "TV Rede Vida (player oficial Dailymotion) e Rádio Rede Vida (stream de áudio).",
    },
]

PORTAIS_POR_ID = {p["id"]: p for p in PORTAIS}
