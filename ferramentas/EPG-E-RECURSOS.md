# EPG e Recursos Adicionais
**Data:** 2026-12-31

## Projetos de EPG (XMLTV)

### iptv-org/epg
- **URL**: https://github.com/iptv-org/epg | ★3649 | Unlicense
- **Descrição**: Gerador/coletor de EPG XMLTV multi-país (Unlicense).

### iptv-com/epg
- **URL**: https://github.com/iptv-com/epg | ★10 | Unlicense
- **Descrição**: Projeto brasileiro de EPG (Unlicense), porém o guia guides/brazil.xml ainda não está publicado (404 em 31/12/2026); o repositório contém apenas EPG1.xml de exemplo.

### matthuisman/i.mjh.nz
- **URL**: https://github.com/matthuisman/i.mjh.nz | ★502 | Sem licença declarada
- **Descrição**: Mirror do i.mjh.nz com EPG XMLTV para Pluto TV, Plex, Samsung TV Plus, Singtel e outros; tem endpoints por país (ex.: PlutoTV/br.xml, SamsungTVPlus/br.xml).

### Gabriel-A-Gama/GamaTV-EPG
- **URL**: https://github.com/Gabriel-A-Gama/GamaTV-EPG | ★1 | Verificar no repositório
- **Descrição**: Script Python para consolidar, limpar e otimizar grades de programação (EPG).

### f0nZ/epg-tv-portuguesa
- **URL**: https://github.com/f0nZ/epg-tv-portuguesa | ★37 | Sem licença declarada no cache
- **Descrição**: Guia de TV portuguesa para IPTV; parado desde 2021.

## Endpoints XMLTV verificados (31/12/2026)

| Fonte | URL | Status | Observação |
|---|---|---|---|
| Pluto TV (todos os países) | https://raw.githubusercontent.com/matthuisman/i.mjh.nz/master/PlutoTV/all.xml | HTTP 200 | Arquivo grande (~67 MB). |
| Pluto TV Brasil | https://raw.githubusercontent.com/matthuisman/i.mjh.nz/master/PlutoTV/br.xml | HTTP 200 | ~4 MB; recomendado para canais Pluto TV Brasil. |
| Plex (todos os países) | https://raw.githubusercontent.com/matthuisman/i.mjh.nz/master/Plex/all.xml | HTTP 200 | ~24 MB; não há Plex/br.xml. |
| Samsung TV Plus Brasil | https://raw.githubusercontent.com/matthuisman/i.mjh.nz/master/SamsungTVPlus/br.xml | HTTP 200 | ~6 MB; all.xml retorna 404 (usar all.xml.gz). |
| Samsung TV Plus (todos, gzip) | https://raw.githubusercontent.com/matthuisman/i.mjh.nz/master/SamsungTVPlus/all.xml.gz | HTTP 200 | ~25 MB compactado. |
| Singtel | https://raw.githubusercontent.com/matthuisman/i.mjh.nz/master/Singtel/epg.xml | HTTP 200 | ~9,4 MB. |
| Stirr | https://raw.githubusercontent.com/matthuisman/i.mjh.nz/master/Stirr/all.xml | HTTP 404 | Diretório removido do mirror. |
| iptv-com/epg Brasil | https://raw.githubusercontent.com/iptv-com/epg/main/guides/brazil.xml | HTTP 404 | Guia ainda não publicado pelo projeto. |
| Bevy.be Brasil | https://www.bevy.be/bevyfiles/brazil.xml | HTTP 404 | Endpoint não disponível em 31/12/2026. |

> Estes endpoints são guias XMLTV (não são playlists). Vários são multi-país; use apenas os ids correspondentes aos canais da sua lista.

## Como usar EPG com as listas

1. Gere o XMLTV com `iptv-org/epg` apontando para os `tvg-id` das listas, ou use um dos endpoints verificados acima (ex.: PlutoTV/br.xml, SamsungTVPlus/br.xml).
2. No player (TiviMate, IPTV Smarters, etc.), configure a URL do XMLTV junto com a M3U.
3. Para `iptv-org/epg`: `npm run grab --- --sites=br --channels=...` (filtre pelos ids das nossas listas).
4. O `iptv-com/epg` ainda não publicou o guia `guides/brazil.xml` (404 em 31/12/2026); acompanhe o repositório antes de configurar.

## Sites de programação brasileiros conhecidos
- Canal Gov, TV Brasil, TV Cultura, TV Senado, TV Câmara,
- Pluto TV Brasil (guias FAST), Guia TV (guia.tv.br), Zap (zap.com.br),
- Canais legislativos (camara.leg.br, senado.leg.br, almg.gov.br, etc.).