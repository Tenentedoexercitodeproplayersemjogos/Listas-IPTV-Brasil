# Listas IPTV - Brasil (foco PT-BR) + Outras línguas + Portais

**Última atualização:** 2026-12-31

Coleção organizada de listas M3U com canais em **português do Brasil (PT-BR)**, 
separadas por origem e com listas prontas para uso direto. O foco é o Brasil; 
há também uma seção de **portais e diretórios** (TV, rádios e links) e uma área 
separada com listas de **outras línguas**, organizadas por idioma e país.

<!-- LISTAS:INICIO -->
## 🔗 Links prontos para copiar

Copie o link da lista e cole no campo **M3U URL / Playlist URL** do seu player. Os links abaixo são a versão **padrão (sem EPG no cabeçalho)** — assim você usa o guia que preferir, sem ficar preso ao guia do projeto.

🌐 **Página com todos os links, botões de copiar e a opção “Com EPG embutido”:** https://tenentedoexercitodeproplayersemjogos.github.io/Listas-IPTV-Brasil/

### Brasil — Canais Públicos/Oficiais (32 canais)

```text
https://raw.githubusercontent.com/Tenentedoexercitodeproplayersemjogos/Listas-IPTV-Brasil/main/listas-prontas/Brasil-PT-BR-Oficial-Publico.m3u
```

### Brasil — Portais Oficiais (84 canais)

```text
https://raw.githubusercontent.com/Tenentedoexercitodeproplayersemjogos/Listas-IPTV-Brasil/main/listas-prontas/Brasil-PT-BR-Portais-Oficiais.m3u
```

### Brasil — Lista Completa (366 canais)

```text
https://raw.githubusercontent.com/Tenentedoexercitodeproplayersemjogos/Listas-IPTV-Brasil/main/listas-prontas/Brasil-PT-BR-Completa.m3u
```

### Rádios PT-BR (5 canais)

```text
https://raw.githubusercontent.com/Tenentedoexercitodeproplayersemjogos/Listas-IPTV-Brasil/main/listas-prontas/Radios-PT-BR.m3u
```

### Por categoria (13 listas)

As versões por categoria (também sem EPG no cabeçalho) e as versões com EPG embutido estão na página acima e no índice JSON:

```text
https://tenentedoexercitodeproplayersemjogos.github.io/Listas-IPTV-Brasil/listas.json
```

<!-- LISTAS:FIM -->

<!-- INTERNACIONAL:INICIO -->
## 🌎 Outras línguas e países

Área separada das listas Brasil, organizada por **idioma → país/região** e classificada por **tipo de fonte** (Público/Oficial ou Comunitário filtrado). O EPG do projeto continua apenas para o Brasil.

- **257 listas** em **20 idiomas** (8919 canais no total)
- Estrutura: `listas-prontas/internacional/<idioma>/<idioma>-<pais>.m3u`
- **Baixar tudo (.zip):** https://tenentedoexercitodeproplayersemjogos.github.io/Listas-IPTV-Brasil/downloads/internacional-completo.zip (listas por país + M3U por idioma + M3U único + LEIA-ME)
- **M3U único com todas as línguas:** https://raw.githubusercontent.com/Tenentedoexercitodeproplayersemjogos/Listas-IPTV-Brasil/main/listas-prontas/internacional/todas-as-linguas.m3u
- Por idioma: `listas-prontas/internacional/<idioma>/<idioma>-todas.m3u`
- Classificação no M3U: `group-title` (idioma · país), `idioma`, `pais`, `tipo` (`publico` = Público/Oficial; `comunitario` = Comunitário filtrado) e `fonte`
- Fontes: **Free-TV/IPTV** e **M3UPT** (públicas/oficiais) + **nexonic-iptv** e **iptv-org/iptv** (comunitárias filtradas); gerado por `scripts/atualizar_internacional.py`
- Todos os links: página na seção “Outras línguas e países” → https://tenentedoexercitodeproplayersemjogos.github.io/Listas-IPTV-Brasil/#internacional
- Índice JSON: https://tenentedoexercitodeproplayersemjogos.github.io/Listas-IPTV-Brasil/listas.json (campo `listas_internacionais`)
<!-- INTERNACIONAL:FIM -->

<!-- PORTAIS:INICIO -->
## 🧩 Portais e diretórios (TV, rádios e links)

Seção separada com os canais e links coletados de **22 portais/diretórios** (TV ao vivo, rádios, filmes e séries, notícias, esportes, infantil, documentários, música, religião, cultura, variedades, TV aberta/local e links oficiais). As entradas sem stream direto entram como link oficial da página/player (`tipo=portal`).

- **22 portais**, 4634 entradas (1718 TV, 2155 rádios, 761 links), 3274 únicas no M3U geral
- Estrutura por portal: `listas-prontas/portais/<portal>/<portal>-completa.m3u` (+ `-tv`, `-radios`, `-links` quando existem)
- Por categoria (13 listas): `listas-prontas/portais/por-categoria/portais-*.m3u`
- **Baixar tudo (.zip):** https://tenentedoexercitodeproplayersemjogos.github.io/Listas-IPTV-Brasil/downloads/portais-completo.zip (listas por portal + categorias + M3U único + LEIA-ME)
- **M3U único com todos os portais:** https://raw.githubusercontent.com/Tenentedoexercitodeproplayersemjogos/Listas-IPTV-Brasil/main/listas-prontas/portais/todos-os-portais.m3u
- Classificação no M3U: `group-title` (categoria), `portal`, `fonte=portal-<id>`, `grupo-original`, `tipo` (`tv`, `radio` ou `portal`)
- Listas com `#EXTM3U` puro (sem EPG embutido); filtros de conteúdo adulto, credenciais, hosts bloqueados e marcas pagas em agregadores
- Portais: KETV (282), SoulTV (77), VidKS TV (35), Clube Canais (71), Olhos na TV (784), CXTv (708), Runtime (10), TV Cultura (4), TV Garden (906), SBT (1), Rede Central TV (80), MinasPlay (2), Rede Super (2), DW (1), France 24 (5), WowTV (264), myTuner Radio (865), Streema (531), LG Channels (1), A12 / TV Aparecida (2), Canção Nova (1), Rede Vida (2)
- Gerado por `scripts/atualizar_portais.py` a partir dos snapshots `dados/portais/*.json`; índice em `dados/portais.json` e em `listas.json` (campo `listas_portais`)
- Todos os links: página na seção “Portais e diretórios” → https://tenentedoexercitodeproplayersemjogos.github.io/Listas-IPTV-Brasil/#portais
<!-- PORTAIS:FIM -->

## Estrutura

```
Listas-IPTV-Brasil/
├── fontes/
│   ├── brasil/           # Recortes por projeto (estritas, mistas, portais)
│   └── brasil/legado/    # Projetos antigos/arquivados
├── listas-prontas/
│   ├── Brasil-PT-BR-Oficial-Publico.m3u        # 32 canais públicos/oficiais (streams diretos)
│   ├── Brasil-PT-BR-Portais-Oficiais.m3u       # 84 portais/YouTube oficiais (EzeBRdev + Free-TV)
│   ├── Brasil-PT-BR-Completa.m3u               # Lista completa: TV (Oficial + comunitárias/regionais filtradas) + rádios (366 entradas)
│   ├── Radios-PT-BR.m3u                        # Apenas rádios PT-BR (5 entradas)
│   ├── por-categoria/                          # Lista Completa por gênero (Filmes, Esportes, Notícias, Rádios, etc.) — padrão sem EPG
│   ├── com-epg/                                # Versões opcionais das listas de TV com o EPG do projeto embutido no cabeçalho
│   ├── portais/                                # Seção de 22 portais/diretórios: <portal>/<portal>-completa.m3u, por-categoria/ e todos-os-portais.m3u (sem EPG)
│   └── internacional/                          # Área separada de outras línguas: <idioma>/<idioma>-<pais>.m3u (sem EPG)
├── scripts/              # Pipeline das listas (atualizar_listas_br.py, atualizar_internacional.py, atualizar_portais.py) e do EPG (gerar_epg_br.py)
├── epg/                  # EPG gerado no deploy (não versionado): brasil.xml(.gz) e cobertura.json
├── ferramentas/          # Catálogo de ferramentas de gestão/validação (NÃO players)
├── dados/                # Cache, manifestos, snapshots (dados/portais/*.json) e índices
├── README.md             # Este arquivo
├── CATALOGO.md           # Catálogo detalhado de fontes e canais
├── FONTES-NAO-INCLUIDAS.md  # Fontes avaliadas e excluídas com motivos
└── RELATORIO-DAS-LISTAS.md # Relatório técnico da geração
```

## Listas Prontas - Resumo

- **Brasil-PT-BR-Oficial-Publico.m3u**: 32 entradas
- **Brasil-PT-BR-Portais-Oficiais.m3u**: 84 entradas
- **Brasil-PT-BR-Completa.m3u**: 366 entradas
- **Radios-PT-BR.m3u**: 5 entradas

A **Lista Completa** reúne os canais de TV da Oficial, os comunitários/regionais filtrados e as rádios; as listas por categoria saem dela. Os **Portais Oficiais** ficam separados porque são páginas/YouTube, não streams diretos.

A seção **Portais e diretórios** (`listas-prontas/portais/`) reúne os canais e links coletados de 22 portais/diretórios (KETV, SoulTV, VidKS TV, Clube Canais, Olhos na TV, CXTv, Runtime, TV Cultura, TV Garden, SBT, Rede Central TV, MinasPlay, Rede Super, DW, France 24, WowTV, myTuner Radio, Streema, LG Channels, A12/TV Aparecida, Canção Nova e Rede Vida), com listas por portal, 13 listas por categoria, M3U único (`todos-os-portais.m3u`) e ZIP próprio. As entradas sem stream direto entram como link oficial (`tipo=portal`).

> **EPG:** os links padrão vêm **sem EPG no cabeçalho** para você usar o guia que preferir (assim o player não fica preso ao guia do projeto). As versões com o EPG do projeto embutido ficam em `listas-prontas/com-epg/` e também aparecem como “Com EPG embutido” na página. As listas de portais e as internacionais também usam `#EXTM3U` puro (sem EPG).

## 📺 EPG (Guia de Programação)

O projeto gera um EPG XMLTV próprio, atualizado automaticamente (e localmente com `python3 scripts/gerar_epg_br.py`).

**XMLTV completo (cole no seu player):**

```text
https://tenentedoexercitodeproplayersemjogos.github.io/Listas-IPTV-Brasil/epg/brasil.xml
```

**XMLTV compactado (gzip):**

```text
https://tenentedoexercitodeproplayersemjogos.github.io/Listas-IPTV-Brasil/epg/brasil.xml.gz
```

**Cobertura (canais com/sem grade):**

```text
https://tenentedoexercitodeproplayersemjogos.github.io/Listas-IPTV-Brasil/epg/cobertura.json
```

- **Fontes e detalhes técnicos:** `ferramentas/EPG-E-RECURSOS.md`
- **Padrão sem EPG no cabeçalho:** todas as listas em `listas-prontas/` e `listas-prontas/por-categoria/` vêm com `#EXTM3U` simples, para você usar o guia que preferir.
- **Com o EPG do projeto embutido (opcional):** `listas-prontas/com-epg/` traz as mesmas listas de TV com `url-tvg` e `x-tvg-url` no cabeçalho apontando para o XMLTV.

As versões em `listas-prontas/com-epg/` trazem `url-tvg` e `x-tvg-url` no cabeçalho `#EXTM3U` apontando para o XMLTV, e os `<channel id>` do EPG são exatamente os `tvg-id` das listas. Só são usadas fontes públicas, gratuitas e legais (EBC/TV Brasil, Rede Século 21, TV UFOP, mi.tv, Pluto TV BR, Samsung TV Plus BR e Plex), filtradas pelos canais já presentes nas listas. Canais sem grade pública ficam de fora e aparecem em `cobertura.json`; entradas com o mesmo `tvg-id` compartilham a mesma grade.

## ⏰ Atualização

As listas e o EPG são atualizados automaticamente **todos os dias às 23:59 e às 06:00** (horário de Brasília). As listas de portais são regeneradas a cada execução por `scripts/atualizar_portais.py` a partir dos snapshots versionados em `dados/portais/*.json` (coleta de rede opcional e separada).

## Fontes Principais

### Estritas / Curadas
- **Curadoria própria (streams oficiais verificados)**: TVE Bahia (IRDEB), TVE RS (Procergs), TCM 10 HD (Mossoró/RN), SIC TV (Rondônia), Canal Rural, Canal do Boi e AgroCanal (SBA/Equipea), além do stream oficial da AgroBrasil TV. TVE Bahia e TVE RS entram na Oficial e na Lista Completa; a AgroBrasil TV também aparece na Oficial (substituindo a URL fora do ar vinda da Free-TV), e os demais canais regionais/agro entram apenas na Lista Completa.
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

### Portais e diretórios (22 fontes)
- **Agregadores/diretórios**: KETV, SoulTV, VidKS TV, Clube Canais, Olhos na TV, CXTv, TV Garden, Rede Central TV, WowTV, myTuner Radio e Streema.
- **Oficiais/emissores**: Runtime, TV Cultura, SBT, MinasPlay, Rede Super, DW, France 24, LG Channels, A12/TV Aparecida, Canção Nova e Rede Vida.
- **Saídas**: `listas-prontas/portais/<portal>/<portal>-completa.m3u` (+ `-tv`, `-radios`, `-links`), 13 listas em `listas-prontas/portais/por-categoria/portais-*.m3u`, `todos-os-portais.m3u` e `downloads/portais-completo.zip`.
- **Filtros**: conteúdo adulto, credenciais, hosts bloqueados e marcas pagas em agregadores; parâmetros de IP removidos das URLs Runtime/AMAGI/OTTera.
- **Limites conhecidos**: LG Channels entra só como link do portal (a lineup Brasil não expõe URL de stream); VidKS tem bloqueio Cloudflare (links do player); CXTv teve parte das páginas com 403 (links); Streema limitou a coleta às 600 primeiras estações e myTuner às 900 primeiras (topo do diretório).

## ⚠️ Avisos Importantes

- **EPG padrão:** as listas padrão vêm sem EPG no cabeçalho para não prender o guia do player; para usar o EPG do projeto automaticamente, pegue a versão “Com EPG embutido” em `listas-prontas/com-epg/`; para o seu próprio guia, use a lista padrão e configure o XMLTV no app.
- **EzeBRdev = Portais/YouTube**: não são streams M3U diretos; abrem no navegador/app YouTube.
- **Free-TV YouTube**: SBT e RBC existem apenas como links YouTube.
- **Curadoria própria**: os canais TVE Bahia, TVE RS, TCM 10 HD, SIC TV, Canal Rural, Canal do Boi, AgroCanal e AgroBrasil TV usam URLs oficiais das emissoras/plataformas (IRDEB, Procergs, TCM, Parecis/Stream, Cloudecast/Canal Rural, Equipea/SBA, live.agrobrasiltv.com.br), conferidas em 31/12/2026. Disponibilidade pode mudar sem aviso.
- **AgroBrasil TV exige Referer**: o stream oficial só responde com `Referer: https://live.agrobrasiltv.com.br/ao-vivo.html`; a lista traz `#EXTVLCOPT:http-referrer=...` antes da URL. Funciona em VLC, Kodi, OTT Navigator e players que respeitam `#EXTVLCOPT`; em apps que ignoram essa diretiva, use o link oficial `https://live.agrobrasiltv.com.br/ao-vivo.html` (ou o YouTube oficial).
- **Listas mistas**: canais comunitários/regionais podem ser retransmissões não oficiais; curadoria remove marcas pagas/hosts conhecidos, mas **não garante autorização nem disponibilidade contínua**.
- **Legalidade**: listas excluem canais de TV paga, VOD, adulto e credenciais conhecidos. Fontes mistas filtradas; fontes estritas declaradas como abertas/legais pelos autores; curadoria própria usa os streams oficiais divulgados pelas emissoras. Responsabilidade de uso é do usuário.
- **Atributos M3U**: `tvg-id`, `tvg-name`, `tvg-logo`, `group-title` (PT-BR), `tvg-language`, `tvg-country`, `fonte`, `grupo-original`, `tipo` (`stream`, `portal` ou `radio`). Nas listas de portais: `portal`, `fonte=portal-<id>`, `grupo-original` e `tipo` (`tv`, `radio` ou `portal`).
- **Portais e links**: entradas `tipo=portal` (e parte de VidKS/CXTv/LG/SBT/MinasPlay/A12/Canção Nova/Rede Vida) são páginas/players oficiais, não streams diretos; abrem no navegador. Streams de agregadores podem mudar ou sair do ar sem aviso.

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