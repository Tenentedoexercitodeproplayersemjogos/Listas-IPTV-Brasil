#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Metadados das listas internacionais (outras línguas), separadas das listas Brasil.

Classificação: idioma -> país/região -> tipo de fonte (público/oficial ou comunitário).
O EPG do projeto continua apenas para o Brasil.
"""
from __future__ import annotations

# Línguas cobertas: (código iptv-org, slug, nome em PT, nome em EN, código nexonic)
LINGUAS = [
    ("por", "portugues", "Português", "Portuguese", "pt"),
    ("spa", "espanhol", "Espanhol", "Spanish", "es"),
    ("eng", "ingles", "Inglês", "English", "en"),
    ("fra", "frances", "Francês", "French", "fr"),
    ("deu", "alemao", "Alemão", "German", "de"),
    ("ita", "italiano", "Italiano", "Italian", "it"),
    ("nld", "holandes", "Holandês", "Dutch", "nl"),
    ("jpn", "japones", "Japonês", "Japanese", "ja"),
    ("kor", "coreano", "Coreano", "Korean", "ko"),
    ("ara", "arabe", "Árabe", "Arabic", "ar"),
    ("hin", "hindi", "Hindi", "Hindi", "hi"),
    ("rus", "russo", "Russo", "Russian", "ru"),
    ("zho", "chines", "Chinês", "Chinese", "zh"),
    ("tur", "turco", "Turco", "Turkish", "tr"),
    ("pol", "polones", "Polonês", "Polish", "pl"),
    ("ukr", "ucraniano", "Ucraniano", "Ukrainian", "uk"),
    ("vie", "vietnamita", "Vietnamita", "Vietnamese", "vi"),
    ("tha", "tailandes", "Tailandês", "Thai", "th"),
    ("ind", "indonesio", "Indonésio", "Indonesian", "id"),
    ("ben", "bengali", "Bengali", "Bengali", "bn"),
]

LINGUAS_POR_CODIGO = {
    item[0]: {
        "codigo": item[0],
        "slug": item[1],
        "nome": item[2],
        "en": item[3],
        "nexonic": item[4],
    }
    for item in LINGUAS
}

# Free-TV/IPTV: playlists por país usadas como fonte pública/oficial.
# (arquivo no repo Free-TV, código do país, código do idioma)
FREE_TV = [
    ("argentina", "AR", "spa"),
    ("australia", "AU", "eng"),
    ("austria", "AT", "deu"),
    ("chile", "CL", "spa"),
    ("china", "CN", "zho"),
    ("costa_rica", "CR", "spa"),
    ("dominican_republic", "DO", "spa"),
    ("egypt", "EG", "ara"),
    ("france", "FR", "fra"),
    ("germany", "DE", "deu"),
    ("hong_kong", "HK", "zho"),
    ("indonesia", "ID", "ind"),
    ("iraq", "IQ", "ara"),
    ("ireland", "IE", "eng"),
    ("italy", "IT", "ita"),
    ("japan", "JP", "jpn"),
    ("kenya", "KE", "eng"),
    ("korea", "KR", "kor"),
    ("lebanon", "LB", "ara"),
    ("macau", "MO", "zho"),
    ("mexico", "MX", "spa"),
    ("monaco", "MC", "fra"),
    ("netherlands", "NL", "nld"),
    ("nigeria", "NG", "eng"),
    ("north_korea", "KP", "kor"),
    ("paraguay", "PY", "spa"),
    ("peru", "PE", "spa"),
    ("poland", "PL", "pol"),
    ("portugal", "PT", "por"),
    ("qatar", "QA", "ara"),
    ("russia", "RU", "rus"),
    ("san_marino", "SM", "ita"),
    ("saudi_arabia", "SA", "ara"),
    ("spain", "ES", "spa"),
    ("taiwan", "TW", "zho"),
    ("trinidad", "TT", "eng"),
    ("turkey", "TR", "tur"),
    ("uk", "UK", "eng"),
    ("ukraine", "UA", "ukr"),
    ("united_arab_emirates", "AE", "ara"),
    ("usa", "US", "eng"),
    ("venezuela", "VE", "spa"),
]

# M3UPT (lista legal de Portugal): países/regiões de língua portuguesa.
M3UPT_PAISES = {"PT", "AO", "MZ", "CV", "GW", "ST", "TL"}

# Nomes de países/regiões em PT-BR (fallback: código).
PAISES_PT = {
    "AE": "Emirados Árabes Unidos", "AF": "Afeganistão", "AG": "Antígua e Barbuda",
    "AL": "Albânia", "AM": "Armênia", "AO": "Angola", "AR": "Argentina", "AT": "Áustria",
    "AU": "Austrália", "AW": "Aruba", "AZ": "Azerbaijão", "BA": "Bósnia e Herzegovina",
    "BB": "Barbados", "BD": "Bangladesh", "BE": "Bélgica", "BF": "Burkina Faso",
    "BG": "Bulgária", "BH": "Bahrein", "BI": "Burundi", "BJ": "Benin", "BN": "Brunei",
    "BO": "Bolívia", "BQ": "Bonaire", "BR": "Brasil", "BS": "Bahamas", "BY": "Bielorrússia",
    "BZ": "Belize", "CA": "Canadá", "CD": "República Democrática do Congo",
    "CG": "República do Congo", "CH": "Suíça", "CI": "Costa do Marfim", "CL": "Chile",
    "CM": "Camarões", "CN": "China", "CO": "Colômbia", "CR": "Costa Rica", "CU": "Cuba",
    "CV": "Cabo Verde", "CW": "Curaçao", "CY": "Chipre", "CZ": "República Tcheca",
    "DE": "Alemanha", "DJ": "Djibuti", "DK": "Dinamarca", "DO": "República Dominicana",
    "DZ": "Argélia", "EC": "Equador", "EE": "Estônia", "EG": "Egito", "EH": "Saara Ocidental",
    "ER": "Eritreia", "ES": "Espanha", "ET": "Etiópia", "FI": "Finlândia", "FR": "França",
    "GA": "Gabão", "GB": "Reino Unido", "GE": "Geórgia", "GF": "Guiana Francesa",
    "GH": "Gana", "GM": "Gâmbia", "GN": "Guiné", "GP": "Guadalupe", "GQ": "Guiné Equatorial",
    "GR": "Grécia", "GT": "Guatemala", "GU": "Guam", "GW": "Guiné-Bissau", "GY": "Guiana",
    "HK": "Hong Kong", "HN": "Honduras", "HR": "Croácia", "HT": "Haiti", "HU": "Hungria",
    "ID": "Indonésia", "IE": "Irlanda", "IL": "Israel", "IN": "Índia", "IQ": "Iraque",
    "IR": "Irã", "IS": "Islândia", "IT": "Itália", "JM": "Jamaica", "JO": "Jordânia",
    "JP": "Japão", "KE": "Quênia", "KG": "Quirguistão", "KH": "Camboja", "KN": "São Cristóvão e Névis",
    "KP": "Coreia do Norte", "KR": "Coreia do Sul", "KW": "Kuwait", "KZ": "Cazaquistão",
    "LA": "Laos", "LB": "Líbano", "LC": "Santa Lúcia", "LK": "Sri Lanka", "LR": "Libéria",
    "LS": "Lesoto", "LT": "Lituânia", "LU": "Luxemburgo", "LV": "Letônia", "LY": "Líbia",
    "MA": "Marrocos", "MC": "Mônaco", "MD": "Moldávia", "ME": "Montenegro", "MG": "Madagascar",
    "MK": "Macedônia do Norte", "ML": "Mali", "MM": "Mianmar", "MN": "Mongólia", "MO": "Macau",
    "MQ": "Martinica", "MR": "Mauritânia", "MT": "Malta", "MU": "Maurício", "MV": "Maldivas",
    "MW": "Malaui", "MX": "México", "MY": "Malásia", "MZ": "Moçambique", "NA": "Namíbia",
    "NC": "Nova Caledônia", "NE": "Níger", "NG": "Nigéria", "NI": "Nicarágua", "NL": "Países Baixos",
    "NO": "Noruega", "NP": "Nepal", "NZ": "Nova Zelândia", "OM": "Omã", "PA": "Panamá",
    "PE": "Peru", "PG": "Papua-Nova Guiné", "PH": "Filipinas", "PK": "Paquistão",
    "PL": "Polônia", "PR": "Porto Rico", "PS": "Palestina", "PT": "Portugal", "PY": "Paraguai",
    "QA": "Catar", "RO": "Romênia", "RS": "Sérvia", "RU": "Rússia", "RW": "Ruanda",
    "SA": "Arábia Saudita", "SD": "Sudão", "SE": "Suécia", "SG": "Singapura", "SI": "Eslovênia",
    "SK": "Eslováquia", "SL": "Serra Leoa", "SM": "San Marino", "SN": "Senegal", "SO": "Somália",
    "SR": "Suriname", "ST": "São Tomé e Príncipe", "SV": "El Salvador", "SX": "Sint Maarten",
    "SY": "Síria", "SZ": "Essuatíni", "TD": "Chade", "TG": "Togo", "TH": "Tailândia",
    "TJ": "Tajiquistão", "TL": "Timor-Leste", "TM": "Turcomenistão", "TN": "Tunísia",
    "TR": "Turquia", "TT": "Trinidad e Tobago", "TW": "Taiwan", "TZ": "Tanzânia",
    "UA": "Ucrânia", "UG": "Uganda", "UK": "Reino Unido", "US": "Estados Unidos",
    "UY": "Uruguai", "UZ": "Uzbequistão", "VA": "Vaticano", "VC": "São Vicente e Granadinas",
    "VE": "Venezuela", "VG": "Ilhas Virgens Britânicas", "VN": "Vietnã", "WS": "Samoa",
    "YE": "Iêmen", "ZA": "África do Sul", "ZM": "Zâmbia", "ZW": "Zimbábue",
}


def nome_pais(codigo: str) -> str:
    c = (codigo or "").upper()
    if c == "GB":
        c = "UK"
    return PAISES_PT.get(c, c or "Internacional")


def bandeira(codigo: str) -> str:
    c = (codigo or "").upper()
    if c == "UK":
        c = "GB"
    if len(c) != 2 or not c.isalpha():
        return "🌐"
    return chr(0x1F1E6 + ord(c[0]) - 65) + chr(0x1F1E6 + ord(c[1]) - 65)


def slug_idioma(codigo: str) -> str:
    return LINGUAS_POR_CODIGO[codigo]["slug"]
