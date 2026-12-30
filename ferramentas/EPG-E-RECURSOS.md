# EPG e Recursos Adicionais
**Data:** 2026-12-30

## Projetos de EPG (XMLTV)

### iptv-org/epg
- **URL**: https://github.com/iptv-org/epg | ★3649 | Unlicense
- **Descrição**: Gerador/coletor de EPG XMLTV multi-país (Unlicense).

### iptv-com/epg
- **URL**: https://github.com/iptv-com/epg | ★10 | Unlicense
- **Descrição**: Projeto brasileiro de EPG/listas curadas para canais abertos, regionais e legislativos.

### Gabriel-A-Gama/GamaTV-EPG
- **URL**: https://github.com/Gabriel-A-Gama/GamaTV-EPG | ★1 | Verificar no repositório
- **Descrição**: Script Python para consolidar, limpar e otimizar grades de programação (EPG).

### f0nZ/epg-tv-portuguesa
- **URL**: https://github.com/f0nZ/epg-tv-portuguesa | ★37 | Sem licença declarada no cache
- **Descrição**: Guia de TV portuguesa para IPTV; parado desde 2021.

## Como usar EPG com as listas

1. Gere o XMLTV com `iptv-org/epg` ou `iptv-com/epg` apontando para os `tvg-id` das listas.
2. No player (TiviMate, IPTV Smarters, etc.), configure a URL do XMLTV junto com a M3U.
3. Para `iptv-org/epg`: `npm run grab --- --sites=br --channels=...` (filtre pelos ids das nossas listas).

## Sites de programação brasileiros conhecidos
- RTP (rtp.pt), Canal Gov, TV Brasil, TV Cultura, TV Senado, TV Câmara,
- Pluto TV Brasil (guias FAST), Guia TV (guia.tv.br), Zap (zap.com.br),
- Canais legislativos (camara.leg.br, senado.leg.br, almg.gov.br, etc.).