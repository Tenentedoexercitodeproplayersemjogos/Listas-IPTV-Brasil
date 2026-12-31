# Fontes Avaliadas e Não Incluídas
**Data:** 2026-12-31

Fontes (repositórios, listas e EPGs) avaliadas durante a coleta e **excluídas** das listas finais, com motivos.

| Fonte | Estrelas | Motivo |
|-------------|----------|--------|
| [Ramys/Iptv-Brasil-2027](https://github.com/Ramys/Iptv-Brasil-2027) | 1585 | Playlists gigantes (Canais*.m3u8 com dezenas de milhares de entradas, ~76 MB) com credenciais Xtream embutidas, canais pagos (A&E, Globo etc.) e VOD; conteúdo pirata/retransmissão não autorizada. |
| [LITUATUI/M3UPT](https://github.com/LITUATUI/M3UPT) | 710 | Lista legal de Portugal (m3upt.com/iptv) focada em canais portugueses/PALOP; das 16 entradas brasileiras identificadas, todas já estavam cobertas ou bloqueadas pela política (ex.: CNN Brasil é marca paga; Rádio Comercial Brasil é rádio portuguesa). |
| [HerbertHe/iptv-sources](https://github.com/HerbertHe/iptv-sources) | 9127 | Agregador/mirror de fontes globais (epg.pw, iptv-org, projetos chineses) sem playlist própria focada no Brasil; fora do escopo Brazil-only. |
| [romaxa55/world_ip_tv](https://github.com/romaxa55/world_ip_tv) | 184 | Lista global agregada (13,4 mil canais); o grupo Brazil mistura canais pagos, hosts bloqueados e feeds estrangeiros. Dos 29 candidatos novos, nenhum se confirmou legal/aberto. |
| [matthuisman/i.mjh.nz](https://github.com/matthuisman/i.mjh.nz) | 502 | Apenas EPG XMLTV (Pluto TV, Plex, Samsung TV Plus, Singtel), não é playlist. Endpoints verificados em 31/12/2026; Samsung all.xml e Stirr all.xml retornam 404 (usar br.xml / all.xml.gz). |
| [Bevy.be (EPG Brasil)](https://www.bevy.be/bevyfiles/brazil.xml) | ? | Apenas EPG XMLTV brasileiro, não é playlist; URL retorna 404 em 31/12/2026. |
| [iptv-com/epg](https://github.com/iptv-com/epg) | 10 | Apenas EPG (em desenvolvimento); guides/brazil.xml ainda não foi publicado (404 em 31/12/2026) e o repositório contém só EPG1.xml de exemplo. |
| [Maurovsky/IPTV_BR](https://github.com/Maurovsky/IPTV_BR) | 15 | Listas com credenciais Xtream e canais da Globo (TV paga/retransmissão não autorizada). |
| [xKzin/IPTV-Brazuka](https://github.com/xKzin/IPTV-Brazuka) | 95 | Lista de canais pagos/piratas e VOD; sem declaração de legalidade. |
| [pedrofracassi/lista-iptv](https://github.com/pedrofracassi/lista-iptv) | 42 | Lista antiga com canais pagos/retransmissões sem comprovação de origem; não passou no critério de legalidade. |
| [rogerioronin/Canais-BR](https://github.com/rogerioronin/Canais-BR) | 10 | Canais de TV paga/retransmissão; estrutura sem curadoria de origem. |
| [Lu-a-png/Lista-IPTV](https://github.com/Lu-a-png/Lista-IPTV) | 8 | Lista gratuita sem licença/curadoria clara; não foi possível separar com segurança conteúdo pago em lote. |
| [Rcrodrigues1301/IPTV-Brasil-m3u](https://github.com/Rcrodrigues1301/IPTV-Brasil-m3u) | 7 | Sem licença e sem critérios de origem/legalidade; mistura canais pagos. |
| [arlessonlista/filmeseseries.m3u](https://github.com/arlessonlista/filmeseseries.m3u) | 6 | Foco em filmes/séries (VOD) sem licenciamento; fora do escopo de canais lineares. |
| [walacesssantos-TCX/iptv-brasil](https://github.com/walacesssantos-TCX/iptv-brasil) | 6 | Lista mista sem proveniência; canais pagos/retransmissões. |
| [wiillmk/IPTV_BRASIL_M3U](https://github.com/wiillmk/IPTV_BRASIL_M3U) | 1 | Rede colaborativa sem curadoria de direitos; conteúdo pago/VOD. |
| [galsfw/epg-brasil](https://github.com/galsfw/epg-brasil) | 1 | Apenas EPG/grade de programação, não é playlist. |
| [pertenet/listasSSIPTV](https://github.com/pertenet/listasSSIPTV) | 2 | Listas para SSIPTV com canais pagos/retransmissões, sem licença. |
| [jrgmayo/m3u_Links](https://github.com/jrgmayo/m3u_Links) | 2 | Coletânea antiga (2022) de listas de vários países, majoritariamente sem critério de legalidade. Apenas BRASIL_PLUTO.m3u foi preservado em fontes/brasil/legado/. |
| [miguelps/iptv](https://github.com/miguelps/iptv) | 0 | Lista antiga (2020) sem curadoria nem documentação de origem. |
| [locnvbetasoft/iptv-playlist](https://github.com/locnvbetasoft/iptv-playlist) | None | Repositório contém apenas README com links para o iptv-org; não há playlist própria. |
| [BrazucasPlays (repositório encontrado em buscas)](https://github.com/BrazucasPlays) | None | Sem playlist pública verificável no momento da coleta; descartado. |
| [miki0887 (repositório encontrado em buscas)](https://github.com/miki0887) | None | Sem playlist pública verificável no momento da coleta; descartado. |
| [natan212 (repositório encontrado em buscas)](https://github.com/natan212) | None | Sem playlist pública verificável no momento da coleta; descartado. |
| [ssgerson (repositório encontrado em buscas)](https://github.com/ssgerson) | None | Sem playlist pública verificável no momento da coleta; descartado. |

---

## Critérios de Exclusão

- **Sem playlist M3U própria** (apenas README com links).
- **Credenciais Xtream / M3U com login/senha** embutidos.
- **Canais de TV paga / retransmissão não autorizada** (Globo, SporTV, Premiere, Telecine, HBO, Disney, etc.).
- **Conteúdo VOD / filmes / séries** sem licenciamento (fora do escopo de canais lineares).
- **Sem curadoria de origem / legalidade** (listas colaborativas sem verificação).
- **Projetos abandonados/antigos** sem manutenção (exceto legado documentado).
- **Foco em EPG apenas** (não é playlist).

## Legado (mantido separadamente em `fontes/brasil/legado/`)

- `joaoguidugli/FTA-IPTV-Brasil` (MIT, arquivado 2021) — 101 canais FTA.
- `jrgmayo/m3u_Links/BRASIL_PLUTO.m3u` (2022) — 58 canais Pluto TV (URLs `stitcher-ipv4.pluto.tv` dão 403; `jmp2.uk` funciona).

<!-- PORTAIS:INICIO -->
## Portais e Diretórios — observações e limitações

- **LG Channels**: a lineup Brasil tem 226 canais em 11 categorias, mas a API pública web não expõe `mediaStaticUrl`; o portal entra como link oficial (`tipo=portal`).
- **VidKS TV**: o site apresentou bloqueio Cloudflare (403/limite) durante a coleta; os canais listados na página inicial entram como link do player oficial e o stream oficial da Band News (AMAGI) foi incluído como TV (backup nxplay descartado).
- **CXTv**: das 724 páginas de canal listadas, 103 responderam 200 e 621 responderam 403 durante a coleta; canais com stream direto entram como TV e os demais como link da página do canal.
- **Streema**: coletadas as 600 primeiras estações brasileiras (20 páginas); o site limitou as páginas seguintes. O diretório completo tem 14.816 estações do Brasil.
- **myTuner Radio**: coletadas as 900 primeiras estações (15 páginas de 60) das 7.059 do diretório Brasil; o restante continua disponível no portal.
- **Runtime**: URLs OTTera/AMAGI tiveram parâmetros de IP/dispositivo removidos.
- **Links de portais**: SBT, MinasPlay, A12/TV Aparecida, Canção Nova, Rede Vida, LG Channels e parte de VidKS/CXTv entram como link oficial/player, não como stream direto.
- **Disponibilidade**: streams de agregadores podem mudar ou sair do ar sem aviso; a curadoria remove marcas pagas em agregadores, conteúdo adulto, credenciais e hosts bloqueados conhecidos.
<!-- PORTAIS:FIM -->
