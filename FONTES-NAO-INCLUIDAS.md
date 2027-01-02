# Fontes Avaliadas e Não Incluídas
**Data:** 2027-01-02

Fontes (repositórios, listas, portais e EPGs) avaliadas durante a coleta e **excluídas** das listas finais, com motivos.

## Repositórios e listas de canais lineares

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

## Fontes VOD avaliadas e não incluídas

Plataformas, portais e acervos de filmes/séries avaliados para as listas VOD e descartados por DRM, geobloqueio, autenticação, termos de uso, links não estáveis ou licenciamento incerto:

| Fonte | Motivo |
|-------|--------|
| [Library of Congress — National Screening Room](https://www.loc.gov/free-to-use/national-screening-room/) | Portal com restrições de download e retorno HTTP 403 nos testes de fluxo; não fornece URLs diretas estáveis com licença explícita para playlist. |
| [Plex Free Movies & TV](https://watch.plex.tv/) | DRM/autenticação e termos de uso; requer cliente Plex, não expõe streams diretos públicos. |
| [Samsung TV Plus](https://www.samsung.com/us/tvs/tv-plus/) | DRM/autenticação e endpoints não documentados; termos de uso não permitem uso como fonte direta. |
| [Rakuten TV (FAST/VOD)](https://rakuten.tv/) | DRM, restrições geográficas e autenticação; termos de uso e catálogo proprietário sem links diretos. |
| [Xumo Play](https://play.xumo.com/) | DRM, geobloqueio e autenticação; endpoints privados e sujeitos a termos de uso. |
| [Sling Freestream](https://www.sling.com/freestream) | DRM, geobloqueio e necessidade de conta; catálogo proprietário sem URLs diretas estáveis. |
| [DistroTV](https://distro.tv/) | DRM/geobloqueio e termos de uso; streams proprietários sem documentação pública para inclusão. |
| [Stremium](https://stremium.com/) | Requer conta/unidade familiar e DRM; termos de uso impedem extração de links diretos. |
| [VIX](https://www.vix.com/) | DRM, geobloqueio, autenticação e termos de uso; catálogo proprietário. |
| [Runtime](https://runtime.tv/) | DRM/geobloqueio e licenciamento restrito; catálogo sem links diretos públicos verificáveis. |
| [YouTube / Dailymotion via yt-dlp](https://github.com/yt-dlp/yt-dlp) | Links assinados expiram rápido, exigem extração por ferramenta de terceiros e esbarram em termos de uso; não são streams diretos estáveis para M3U. |
| [NFB — National Film Board of Canada](https://www.nfb.ca/) | Portal com geobloqueio/DRM e termos de uso próprios; não oferece URLs diretas estáveis com licença explícita. |
| [BFI Player Free](https://player.bfi.org.uk/free) | Portal com geobloqueio/DRM e termos de uso; catálogo disponível apenas no player. |
| [European Film Gateway (EFG)](https://www.europeanfilmgateway.eu/) | Agregador/portal que aponta para acervos de terceiros com direitos variados; sem links diretos estáveis ou licença uniforme. |
| [Open Culture](https://www.openculture.com/freemoviesonline) | Portal/agregador de links de terceiros com licenças variadas; não hospeda nem fornece URLs diretas com licença verificável. |
| [UbuWeb](https://ubu.com/film/) | Proveniência e licenças variadas/incertas; muitos links são externos e não há licença aberta explícita uniforme. |
| [Sesc Digital](https://sesc.digital/) | Portal com geobloqueio/DRM e catálogo licenciado de forma restrita; termos de uso impedem uso como fonte direta. |
| [Itaú Cultural Play](https://www.itauculturalplay.com.br/) | Portal com geobloqueio/DRM e licenciamento incerto para redistribuição como playlist. |
| [BCC — Banco de Conteúdos Culturais](https://bcc.org.br/) | Portal com acervo de direitos variados/incertos e restrições técnicas; sem licença aberta explícita para links diretos. |
| [Internet Archive — opensource_movies (dublagens comunitárias em português)](https://archive.org/details/opensource_movies) | Itens marcados como domínio público de forma duvidosa (dublagens comunitárias sem comprovação de direitos); rejeitados pela lista estrita de licenças explícitas. |
| [Arte.tv](https://www.arte.tv/) | Geobloqueio/DRM, termos de uso e direitos mistos; avaliação opcional não implementada por não atender aos critérios de links diretos estáveis. |
| [Pluto TV Brasil — VOD](https://pluto.tv/) | O VOD da Pluto TV passou a exigir JWT por sessão/dispositivo, vinculado ao IP e com validade de 24 h; as URLs antigas do catálogo (service-stitcher) retornam apenas o clipe de indisponibilidade ("Device No Longer Available"). Links expiráveis/autenticados não são estáveis para M3U estático, então o VOD da Pluto foi removido das listas (os canais lineares Pluto via jmp2.uk continuam na lista Brasil). |

## Descoberta automática de fontes

O script `scripts/descobrir_fontes.py` consulta a API do GitHub por repositórios recentes com playlists M3U/M3U8 e só aprova fontes com:

- licença aberta explícita no GitHub (MIT, Apache-2.0, BSD, GPL/LGPL/AGPL, MPL-2.0, Unlicense, CC0, CC BY/BY-SA, ISC ou Zlib);
- repositório não arquivado, não desativado, não fork, atualizado no último ano e de tamanho razoável;
- ausência de termos de conteúdo pago, Xtream/pirata ou VOD no nome/descrição/tópicos;
- playlist com pelo menos 8 canais legais/diretos após filtros (sem credenciais, adulto, hosts bloqueados, marcas pagas, VOD ou idioma/país fora do escopo), proporção mínima de 35% de entradas mantidas e pelo menos 3 URLs novas em relação ao projeto.

Fontes aprovadas até o momento (1):

| Fonte | Repositório | Licença | Playlist | Mantidas/novas | Data |
|-------|-------------|---------|----------|----------------|------|
| `descoberta-josemtocco-m3u-fast-br` | [josemtocco/m3u-fast-br](https://github.com/josemtocco/m3u-fast-br) | MIT | `playlists/runtime-tv.m3u` | 20/22 mantidas, 20 novas | 2027-01-02 |

Candidatos rejeitados pela descoberta automática (25 registrados):

| Repositório | Estrelas | Licença | Motivo | Data |
|-------------|----------|---------|--------|------|
| [willianwrr1-oss/tv_online-CEL](https://github.com/willianwrr1-oss/tv_online-CEL) | 0 | ? | sem licença aberta explícita no GitHub | 2027-01-02 |
| [wangyooujin/tivinbplus-site](https://github.com/wangyooujin/tivinbplus-site) | 36 | ? | sem licença aberta explícita no GitHub | 2027-01-02 |
| [UncleEddycoolstuffs/IPTV-On-Line](https://github.com/UncleEddycoolstuffs/IPTV-On-Line) | 0 | ? | sem licença aberta explícita no GitHub | 2027-01-02 |
| [thanosmat/canaisthanos](https://github.com/thanosmat/canaisthanos) | 0 | ? | sem licença aberta explícita no GitHub | 2027-01-02 |
| [Tenentedoexercitodeproplayersemjogos/Listas-IPTV-Brasil](https://github.com/Tenentedoexercitodeproplayersemjogos/Listas-IPTV-Brasil) | 0 | ? | repositório do próprio projeto | 2027-01-02 |
| [rlambaia2023-a11y/tvlivre](https://github.com/rlambaia2023-a11y/tvlivre) | 0 | ? | sem licença aberta explícita no GitHub | 2027-01-02 |
| [pcivad/links-bons](https://github.com/pcivad/links-bons) | 0 | ? | sem licença aberta explícita no GitHub | 2027-01-02 |
| [optimatrix0/Matrix-IPTV-rs](https://github.com/optimatrix0/Matrix-IPTV-rs) | 0 | ? | sem licença aberta explícita no GitHub | 2027-01-02 |
| [matheushchaves/iptv](https://github.com/matheushchaves/iptv) | 1 | MIT | nenhum arquivo M3U/M3U8 de canais localizado no repositório | 2027-01-02 |
| [lumentvoficial-creator/biblioteca-lumentv](https://github.com/lumentvoficial-creator/biblioteca-lumentv) | 0 | ? | sem licença aberta explícita no GitHub | 2027-01-02 |
| [Luizfornasier/familiatv](https://github.com/Luizfornasier/familiatv) | 0 | ? | sem licença aberta explícita no GitHub | 2027-01-02 |
| [LucasEngBr/tv-aberta-rj](https://github.com/LucasEngBr/tv-aberta-rj) | 0 | ? | sem licença aberta explícita no GitHub | 2027-01-02 |
| [killersfromsagres/your-daily-oi](https://github.com/killersfromsagres/your-daily-oi) | 0 | ? | sem licença aberta explícita no GitHub | 2027-01-02 |
| [josemtocco/Olhos-na-TV-grok](https://github.com/josemtocco/Olhos-na-TV-grok) | 0 | ? | sem licença aberta explícita no GitHub | 2027-01-02 |
| [josemtocco/IPTV-BR](https://github.com/josemtocco/IPTV-BR) | 0 | ? | sem licença aberta explícita no GitHub | 2027-01-02 |
| [jcobarbosa/webiplayer](https://github.com/jcobarbosa/webiplayer) | 0 | ? | sem licença aberta explícita no GitHub | 2027-01-02 |
| [geraldofieg/meu-player-tv](https://github.com/geraldofieg/meu-player-tv) | 0 | ? | sem licença aberta explícita no GitHub | 2027-01-02 |
| [freak69ize/Tivi-Inc](https://github.com/freak69ize/Tivi-Inc) | 0 | GPL-3.0 | repositório grande demais (146811 KB; máximo 15000 KB) | 2027-01-02 |
| [evertonldesouza/Souza_IPTV](https://github.com/evertonldesouza/Souza_IPTV) | 0 | ? | sem licença aberta explícita no GitHub | 2027-01-02 |
| [Emrodev/IPVIO-Stream](https://github.com/Emrodev/IPVIO-Stream) | 1045 | GPL-3.0 | repositório grande demais (186438 KB; máximo 15000 KB) | 2027-01-02 |
| [EldoFarias/LISTA-ODLE-FREE-TESTE](https://github.com/EldoFarias/LISTA-ODLE-FREE-TESTE) | 0 | ? | sem licença aberta explícita no GitHub | 2027-01-02 |
| [DrivMatch/drivmatch-stream](https://github.com/DrivMatch/drivmatch-stream) | 0 | ? | sem licença aberta explícita no GitHub | 2027-01-02 |
| [CesarOvies/FluiStream](https://github.com/CesarOvies/FluiStream) | 0 | MIT | nome/descrição indica conteúdo pago/VOD ou suspeito ('xtream') | 2027-01-02 |
| [AppcreatorPT/tv-casa](https://github.com/AppcreatorPT/tv-casa) | 0 | ? | sem licença aberta explícita no GitHub | 2027-01-02 |
| [adriel45dev/public-domain-catalog](https://github.com/adriel45dev/public-domain-catalog) | 0 | ? | sem licença aberta explícita no GitHub | 2027-01-02 |


---

## Critérios de Exclusão

- **Sem playlist M3U própria** (apenas README com links).
- **Credenciais Xtream / M3U com login/senha** embutidos.
- **Canais de TV paga / retransmissão não autorizada** (Globo, SporTV, Premiere, Telecine, HBO, Disney, etc.).
- **Conteúdo VOD / filmes / séries** sem licenciamento ou com links expiráveis/DRM (fora do escopo de canais lineares; VOD só entra com fontes públicas/diretas de acervos abertos como EBC, Retina Latina, Internet Archive, Wikimedia Commons e NASA; o VOD da Pluto TV foi excluído por exigir token por sessão/dispositivo).
- **Sem curadoria de origem / legalidade** (listas colaborativas sem verificação).
- **Projetos abandonados/antigos** sem manutenção (exceto legado documentado).
- **Foco em EPG apenas** (não é playlist).
- **Descoberta automática**: sem licença aberta explícita, fork/arquivado, desatualizado, com credenciais/adulto/marcas pagas/VOD/hosts bloqueados, poucos canais legais ou sem links novos.

## Legado (mantido separadamente em `fontes/brasil/legado/`)

- `joaoguidugli/FTA-IPTV-Brasil` (MIT, arquivado 2021) — 101 canais FTA.
- `jrgmayo/m3u_Links/BRASIL_PLUTO.m3u` (2022) — 58 canais Pluto TV (URLs `stitcher-ipv4.pluto.tv` dão 403; `jmp2.uk` funciona).