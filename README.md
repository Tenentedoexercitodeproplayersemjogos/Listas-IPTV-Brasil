# Listas IPTV - Brasil (PT-BR apenas)

**Última atualização:** 2026-12-31

Coleção organizada de listas M3U com canais em **português do Brasil (PT-BR)**, 
separadas por origem e com listas prontas para uso direto.

<!-- LISTAS:INICIO -->
## 🔗 Links públicos (M3U)

🌐 **Página com todos os links (clone, copie, use):** https://tenentedoexercitodeproplayersemjogos.github.io/Listas-IPTV-Brasil/

| Lista | Canais | Link direto (raw) |
|---|---:|---|
| Brasil — Canais Públicos/Oficiais | 32 | [abrir](https://raw.githubusercontent.com/Tenentedoexercitodeproplayersemjogos/Listas-IPTV-Brasil/main/listas-prontas/Brasil-PT-BR-Oficial-Publico.m3u) |
| Brasil — Portais Oficiais | 84 | [abrir](https://raw.githubusercontent.com/Tenentedoexercitodeproplayersemjogos/Listas-IPTV-Brasil/main/listas-prontas/Brasil-PT-BR-Portais-Oficiais.m3u) |
| Brasil — Lista Ampliada | 362 | [abrir](https://raw.githubusercontent.com/Tenentedoexercitodeproplayersemjogos/Listas-IPTV-Brasil/main/listas-prontas/Brasil-PT-BR-Ampliada.m3u) |
| Rádios PT-BR | 5 | [abrir](https://raw.githubusercontent.com/Tenentedoexercitodeproplayersemjogos/Listas-IPTV-Brasil/main/listas-prontas/Radios-PT-BR.m3u) |

- **Por categoria** (12 listas): veja na [página](https://tenentedoexercitodeproplayersemjogos.github.io/Listas-IPTV-Brasil/) ou em [`listas.json`](listas.json).
- **Índice JSON:** https://raw.githubusercontent.com/Tenentedoexercitodeproplayersemjogos/Listas-IPTV-Brasil/main/listas.json

<!-- LISTAS:FIM -->

## Estrutura

```
Listas-IPTV-Brasil/
├── fontes/
│   ├── brasil/           # Recortes por projeto (estritas, mistas, portais)
│   └── brasil/legado/    # Projetos antigos/arquivados
├── listas-prontas/
│   ├── Brasil-PT-BR-Oficial-Publico.m3u        # 32 canais públicos/oficiais (streams diretos)
│   ├── Brasil-PT-BR-Portais-Oficiais.m3u       # 84 portais/YouTube oficiais (EzeBRdev + Free-TV)
│   ├── Brasil-PT-BR-Ampliada.m3u               # Oficial + comunitárias/regionais filtradas (362 streams)
│   ├── Radios-PT-BR.m3u                        # Rádios PT-BR
│   ├── por-categoria/                          # Listas por gênero (Filmes, Esportes, Notícias, etc.)
│   └── sem-epg/                                # Cópias das listas de TV sem EPG no cabeçalho (para usar EPG próprio)
├── scripts/              # Pipeline das listas e gerador do EPG (gerar_epg_br.py)
├── epg/                  # EPG gerado no deploy (não versionado): brasil.xml(.gz) e cobertura.json
├── ferramentas/          # Catálogo de ferramentas de gestão/validação (NÃO players)
├── dados/                # Cache, manifestos, relatórios
├── README.md             # Este arquivo
├── CATALOGO.md           # Catálogo detalhado de fontes e canais
├── FONTES-NAO-INCLUIDAS.md  # Fontes avaliadas e excluídas com motivos
└── RELATORIO-DAS-LISTAS.md # Relatório técnico da geração
```

## Listas Prontas - Resumo

- **Brasil-PT-BR-Oficial-Publico.m3u**: 32 entradas
- **Brasil-PT-BR-Portais-Oficiais.m3u**: 84 entradas
- **Brasil-PT-BR-Ampliada.m3u**: 362 entradas
- **Radios-PT-BR.m3u**: 5 entradas

## 📺 EPG (Guia de Programação)

O projeto gera um EPG XMLTV próprio no deploy do GitHub Pages (e localmente com `python3 scripts/gerar_epg_br.py`):

- **XMLTV completo:** https://tenentedoexercitodeproplayersemjogos.github.io/Listas-IPTV-Brasil/epg/brasil.xml
- **XMLTV compactado (gzip):** https://tenentedoexercitodeproplayersemjogos.github.io/Listas-IPTV-Brasil/epg/brasil.xml.gz
- **Cobertura (canais com/sem grade):** https://tenentedoexercitodeproplayersemjogos.github.io/Listas-IPTV-Brasil/epg/cobertura.json
- **Fontes e detalhes técnicos:** `ferramentas/EPG-E-RECURSOS.md`
- **Sem EPG no cabeçalho (para usar o seu próprio guia):** `listas-prontas/sem-epg/`

As listas de TV já trazem `url-tvg` e `x-tvg-url` no cabeçalho `#EXTM3U` apontando para o XMLTV, e os `<channel id>` do EPG são exatamente os `tvg-id` das listas. Só são usadas fontes públicas, gratuitas e legais (EBC/TV Brasil, Rede Século 21, TV UFOP, mi.tv, Pluto TV BR, Samsung TV Plus BR e Plex), filtradas pelos canais já presentes nas listas. Canais sem grade pública ficam de fora e aparecem em `cobertura.json`; entradas com o mesmo `tvg-id` compartilham a mesma grade.

## 🔄 Atualização automática

O workflow `.github/workflows/pages.yml` roda no GitHub Actions todos os dias, pelo horário de Brasília (UTC-3):

- **23:59** (`cron: 59 2 * * *` em UTC): baixa as fontes externas, reconstrói as listas IPTV, gera o EPG e republica o site.
- **06:00** (`cron: 0 9 * * *` em UTC): repete a rotina completa.

A cada push no `main` o site é republicado e o EPG é regerado (sem baixar fontes) e também é possível disparar manualmente em **Actions → Atualizar listas e EPG e publicar site → Run workflow**. Se uma fonte falhar, o cache anterior é mantido; se o EPG falhar, o último EPG publicado é reaproveitado.

## Fontes Principais

### Estritas / Curadas
- **Curadoria própria (streams oficiais verificados)**: TVE Bahia (IRDEB), TVE RS (Procergs), TCM 10 HD (Mossoró/RN), SIC TV (Rondônia), Canal Rural, Canal do Boi e AgroCanal (SBA/Equipea), além do stream oficial da AgroBrasil TV. TVE Bahia e TVE RS entram na Oficial e na Ampliada; a AgroBrasil TV também aparece na Oficial (substituindo a URL fora do ar vinda da Free-TV), e os demais canais regionais/agro entram apenas na Ampliada.
- **bitinfinitus/public-domain-catalog**: 10 canais públicos (TV Brasil, Canal Gov, TV Cultura, TV Senado, TV Câmara, TV Justiça, Canal Educação, Futura, TVE RS — original rotulado como TVE Bahia/IRDEB — e TV Cultura Pará).
- **iptv-com/iptv**: 16 canais comunitários/regionais (Canal Sete, Canal UOL, Chroma TV, Cinturão Verde, Conexão TV, Fala Litoral, Fonte TV, MBC Brasil TV, Nova Era TV, TV Clube, TV Comunitária, TV Mais Maricá, TV Passo Fundo, TV Terceiro Anjo, TV Viçosa, Unisul TV).
- **Free-TV/IPTV**: 8 streams diretos BR usados (COM Brasil, Futura, Record News, ISTV, Rede Brasil, TV Câmara, TVE RS, TV Cultura; a AgroBrasil TV da fonte é substituída pelo stream oficial da curadoria) + 2 YouTube (SBT, RBC).
- **EzeBRdev/tv-aberta-legal**: 82 portais oficiais (páginas WebTV/YouTube) — **não são streams diretos**.

### Comunitárias / Mistas (filtradas)
- helenfernanda/gratis, SamuelSantos-R/cattv-playlist, barretospti/iptv-unified-br, 0uand/iptv-mundial, nexonic-technologies/nexonic-iptv, iptv-org/iptv.
- Filtros aplicados: blocklist TV paga, hosts suspeitos, idioma estrangeiro, canais Portugal, credenciais, adulto, remoções manuais.

### Legado
- `joaoguidugli/FTA-IPTV-Brasil` (2021, arquivado) — 101 canais FTA.
- `jrgmayo/m3u_Links/BRASIL_PLUTO.m3u` (2022) — 58 canais Pluto TV (URLs `stitcher-ipv4.pluto.tv` dão 403; `jmp2.uk` funciona).

## ⚠️ Avisos Importantes

- **EzeBRdev = Portais/YouTube**: não são streams M3U diretos; abrem no navegador/app YouTube.
- **Free-TV YouTube**: SBT e RBC existem apenas como links YouTube.
- **Curadoria própria**: os canais TVE Bahia, TVE RS, TCM 10 HD, SIC TV, Canal Rural, Canal do Boi, AgroCanal e AgroBrasil TV usam URLs oficiais das emissoras/plataformas (IRDEB, Procergs, TCM, Parecis/Stream, Cloudecast/Canal Rural, Equipea/SBA, live.agrobrasiltv.com.br), conferidas em 31/12/2026. Disponibilidade pode mudar sem aviso.
- **AgroBrasil TV exige Referer**: o stream oficial só responde com `Referer: https://live.agrobrasiltv.com.br/ao-vivo.html`; a lista traz `#EXTVLCOPT:http-referrer=...` antes da URL. Funciona em VLC, Kodi, OTT Navigator e players que respeitam `#EXTVLCOPT`; em apps que ignoram essa diretiva, use o link oficial `https://live.agrobrasiltv.com.br/ao-vivo.html` (ou o YouTube oficial).
- **Listas mistas**: canais comunitários/regionais podem ser retransmissões não oficiais; curadoria remove marcas pagas/hosts conhecidos, mas **não garante autorização nem disponibilidade contínua**.
- **Legalidade**: listas excluem canais de TV paga, VOD, adulto e credenciais conhecidos. Fontes mistas filtradas; fontes estritas declaradas como abertas/legais pelos autores; curadoria própria usa os streams oficiais divulgados pelas emissoras. Responsabilidade de uso é do usuário.
- **Atributos M3U**: `tvg-id`, `tvg-name`, `tvg-logo`, `group-title` (PT-BR), `tvg-language`, `tvg-country`, `fonte`, `grupo-original`, `tipo` (`stream` ou `portal`).

## Ferramentas de Apoio

Ver `ferramentas/CATALOGO-FERRAMENTAS.md` para ferramentas de validação, edição, proxy e EPG (não são players/apps de IPTV).

## Licenças das Fontes

- helenfernanda: CC0-1.0
- Free-TV: sem licença declarada
- EzeBRdev: MIT (código) / NOASSERTION
- 0uand: NOASSERTION
- barretospti / SamuelSantos: sem licença
- iptv-com: Unlicense
- nexonic: MIT
- iptv-org: Unlicense
- bitinfinitus: sem licença
- curadoria própria: dados do próprio projeto (Listas-IPTV-Brasil)

---
Gerado em 2026-12-31 pelo pipeline `scripts/atualizar_listas_br.py`.