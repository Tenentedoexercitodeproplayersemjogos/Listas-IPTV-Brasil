# EPG e Recursos Adicionais
**Data:** 2027-01-01

## EPG próprio do projeto (pronto para usar)

- **XMLTV completo:** https://tenentedoexercitodeproplayersemjogos.github.io/Listas-IPTV-Brasil/epg/brasil.xml
- **XMLTV compactado (gzip):** https://tenentedoexercitodeproplayersemjogos.github.io/Listas-IPTV-Brasil/epg/brasil.xml.gz
- **Cobertura e canais sem grade:** https://tenentedoexercitodeproplayersemjogos.github.io/Listas-IPTV-Brasil/epg/cobertura.json
- **Gerador:** `scripts/gerar_epg_br.py` (Python padrão, sem dependências externas), executado no workflow do GitHub Pages e regenerado a cada push e periodicamente.
- **Uso nas listas:** a Lista Completa (`listas-prontas/Brasil-PT-BR-Completa.m3u`) já vem com `url-tvg` e `x-tvg-url` no cabeçalho apontando para o XMLTV; as demais listas padrão ficam sem EPG e as versões com EPG ficam em `listas-prontas/com-epg/`. Os `<channel id>` do XMLTV são exatamente os `tvg-id` das listas.
- **Fontes combinadas (por prioridade):** EBC/TV Brasil (site oficial), Rede Século 21 (API oficial), TV UFOP (XMLTV oficial), mi.tv (guia público filtrado), Vivo Play (API pública de programação), Claro TV (guia oficial) e i.mjh.nz (Pluto TV BR, Samsung TV Plus BR e Plex, filtrados).
- **Política:** somente canais presentes nas listas; sem TV paga, sem canais estrangeiros e sem fontes de procedência duvidosa. Canais sem grade pública ficam fora do XML e são listados em `cobertura.json`; nomes normalizados e aliases manuais remapeiam os IDs das fontes para os nossos `tvg-id`.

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

1. O caminho recomendado é usar o EPG próprio já pronto: `https://tenentedoexercitodeproplayersemjogos.github.io/Listas-IPTV-Brasil/epg/brasil.xml`. A Lista Completa já vem com o EPG embutido no cabeçalho (`url-tvg`/`x-tvg-url`); nas demais listas, use a versão em `listas-prontas/com-epg/` para embutir o guia ou configure a URL do XMLTV manualmente no app.
2. Se o player (TiviMate, IPTV Smarters, OTT Navigator etc.) pedir a URL do XMLTV manualmente, cole a mesma URL acima ou a versão gzip.
3. Para regenerar localmente: `python3 scripts/gerar_epg_br.py` (requer apenas Python 3 e acesso à internet).
4. Para gerar do zero com `iptv-org/epg`: `npm run grab --- --sites=br --channels=...` (filtre pelos ids das nossas listas) ou use um dos endpoints verificados acima (ex.: PlutoTV/br.xml, SamsungTVPlus/br.xml).
5. O `iptv-com/epg` ainda não publicou o guia `guides/brazil.xml` (404 em 31/12/2026); acompanhe o repositório antes de configurar.

## Sites de programação brasileiros conhecidos
- Canal Gov, TV Brasil, TV Cultura, TV Senado, TV Câmara,
- Pluto TV Brasil (guias FAST), Guia TV (guia.tv.br), Zap (zap.com.br),
- Canais legislativos (camara.leg.br, senado.leg.br, almg.gov.br, etc.).