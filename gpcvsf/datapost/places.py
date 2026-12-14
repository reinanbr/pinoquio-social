"""Curated places: cities (with time zones), comparison presets, satellite
spots and rivers. Coordinates are approximate city centres — plenty for a
0.25° weather model."""
from __future__ import annotations

from dataclasses import dataclass

from .util import fold


@dataclass(frozen=True)
class City:
    name: str
    country: str
    lat: float
    lon: float
    tz: str | None = None

    @property
    def label(self) -> str:
        return f"{self.name}, {self.country}"


# -- ISO-3166 alpha-2 -> English short name (used to anglicise reverse-geocodes) --
_COUNTRIES = (
    "AD:Andorra|AE:UAE|AF:Afghanistan|AG:Antigua and Barbuda|AL:Albania|AM:Armenia|AO:Angola|AQ:Antarctica|"
    "AR:Argentina|AT:Austria|AU:Australia|AZ:Azerbaijan|BA:Bosnia and Herzegovina|BB:Barbados|BD:Bangladesh|"
    "BE:Belgium|BF:Burkina Faso|BG:Bulgaria|BH:Bahrain|BI:Burundi|BJ:Benin|BN:Brunei|BO:Bolivia|BR:Brazil|"
    "BS:Bahamas|BT:Bhutan|BW:Botswana|BY:Belarus|BZ:Belize|CA:Canada|CD:DR Congo|CF:Central African Republic|"
    "CG:Congo|CH:Switzerland|CI:Côte d'Ivoire|CL:Chile|CM:Cameroon|CN:China|CO:Colombia|CR:Costa Rica|CU:Cuba|"
    "CV:Cape Verde|CY:Cyprus|CZ:Czechia|DE:Germany|DJ:Djibouti|DK:Denmark|DO:Dominican Republic|DZ:Algeria|"
    "EC:Ecuador|EE:Estonia|EG:Egypt|EH:Western Sahara|ER:Eritrea|ES:Spain|ET:Ethiopia|FI:Finland|FJ:Fiji|"
    "FK:Falkland Islands|FR:France|GA:Gabon|GB:UK|GE:Georgia|GF:French Guiana|GH:Ghana|GL:Greenland|GM:Gambia|"
    "GN:Guinea|GQ:Equatorial Guinea|GR:Greece|GT:Guatemala|GW:Guinea-Bissau|GY:Guyana|HN:Honduras|HR:Croatia|"
    "HT:Haiti|HU:Hungary|ID:Indonesia|IE:Ireland|IL:Israel|IN:India|IQ:Iraq|IR:Iran|IS:Iceland|IT:Italy|"
    "JM:Jamaica|JO:Jordan|JP:Japan|KE:Kenya|KG:Kyrgyzstan|KH:Cambodia|KP:North Korea|KR:South Korea|KW:Kuwait|"
    "KZ:Kazakhstan|LA:Laos|LB:Lebanon|LK:Sri Lanka|LR:Liberia|LS:Lesotho|LT:Lithuania|LU:Luxembourg|LV:Latvia|"
    "LY:Libya|MA:Morocco|MD:Moldova|ME:Montenegro|MG:Madagascar|MK:North Macedonia|ML:Mali|MM:Myanmar|"
    "MN:Mongolia|MR:Mauritania|MT:Malta|MU:Mauritius|MV:Maldives|MW:Malawi|MX:Mexico|MY:Malaysia|MZ:Mozambique|"
    "NA:Namibia|NC:New Caledonia|NE:Niger|NG:Nigeria|NI:Nicaragua|NL:Netherlands|NO:Norway|NP:Nepal|"
    "NZ:New Zealand|OM:Oman|PA:Panama|PE:Peru|PG:Papua New Guinea|PH:Philippines|PK:Pakistan|PL:Poland|"
    "PR:Puerto Rico|PS:Palestine|PT:Portugal|PY:Paraguay|QA:Qatar|RO:Romania|RS:Serbia|RU:Russia|RW:Rwanda|"
    "SA:Saudi Arabia|SB:Solomon Islands|SD:Sudan|SE:Sweden|SG:Singapore|SI:Slovenia|SJ:Svalbard|SK:Slovakia|"
    "SL:Sierra Leone|SN:Senegal|SO:Somalia|SR:Suriname|SS:South Sudan|SV:El Salvador|SY:Syria|SZ:Eswatini|"
    "TD:Chad|TF:French Southern Lands|TG:Togo|TH:Thailand|TJ:Tajikistan|TL:Timor-Leste|TM:Turkmenistan|"
    "TN:Tunisia|TR:Türkiye|TT:Trinidad and Tobago|TW:Taiwan|TZ:Tanzania|UA:Ukraine|UG:Uganda|US:USA|UY:Uruguay|"
    "UZ:Uzbekistan|VE:Venezuela|VN:Vietnam|VU:Vanuatu|YE:Yemen|ZA:South Africa|ZM:Zambia|ZW:Zimbabwe"
)
COUNTRY_EN = dict(p.split(":", 1) for p in _COUNTRIES.split("|"))

# -- ISO-3166 alpha-2 -> nome em português (posts em pt-BR) -------------------------
_PAISES_PT = (
    "AD:Andorra|AE:Emirados Árabes|AF:Afeganistão|AG:Antígua e Barbuda|AL:Albânia|AM:Armênia|AO:Angola|"
    "AQ:Antártida|AR:Argentina|AT:Áustria|AU:Austrália|AZ:Azerbaijão|BA:Bósnia e Herzegovina|BB:Barbados|"
    "BD:Bangladesh|BE:Bélgica|BF:Burkina Faso|BG:Bulgária|BH:Bahrein|BI:Burundi|BJ:Benin|BN:Brunei|BO:Bolívia|"
    "BR:Brasil|BS:Bahamas|BT:Butão|BW:Botsuana|BY:Belarus|BZ:Belize|CA:Canadá|CD:RD Congo|"
    "CF:República Centro-Africana|CG:Congo|CH:Suíça|CI:Costa do Marfim|CL:Chile|CM:Camarões|CN:China|"
    "CO:Colômbia|CR:Costa Rica|CU:Cuba|CV:Cabo Verde|CY:Chipre|CZ:Tchéquia|DE:Alemanha|DJ:Djibuti|"
    "DK:Dinamarca|DO:República Dominicana|DZ:Argélia|EC:Equador|EE:Estônia|EG:Egito|EH:Saara Ocidental|"
    "ER:Eritreia|ES:Espanha|ET:Etiópia|FI:Finlândia|FJ:Fiji|FK:Ilhas Malvinas|FR:França|GA:Gabão|GB:Reino Unido|"
    "GE:Geórgia|GF:Guiana Francesa|GH:Gana|GL:Groenlândia|GM:Gâmbia|GN:Guiné|GQ:Guiné Equatorial|GR:Grécia|"
    "GT:Guatemala|GW:Guiné-Bissau|GY:Guiana|HN:Honduras|HR:Croácia|HT:Haiti|HU:Hungria|ID:Indonésia|"
    "IE:Irlanda|IL:Israel|IN:Índia|IQ:Iraque|IR:Irã|IS:Islândia|IT:Itália|JM:Jamaica|JO:Jordânia|JP:Japão|"
    "KE:Quênia|KG:Quirguistão|KH:Camboja|KP:Coreia do Norte|KR:Coreia do Sul|KW:Kuwait|KZ:Cazaquistão|"
    "LA:Laos|LB:Líbano|LK:Sri Lanka|LR:Libéria|LS:Lesoto|LT:Lituânia|LU:Luxemburgo|LV:Letônia|LY:Líbia|"
    "MA:Marrocos|MD:Moldávia|ME:Montenegro|MG:Madagascar|MK:Macedônia do Norte|ML:Mali|MM:Mianmar|"
    "MN:Mongólia|MR:Mauritânia|MT:Malta|MU:Maurício|MV:Maldivas|MW:Malawi|MX:México|MY:Malásia|"
    "MZ:Moçambique|NA:Namíbia|NC:Nova Caledônia|NE:Níger|NG:Nigéria|NI:Nicarágua|NL:Países Baixos|"
    "NO:Noruega|NP:Nepal|NZ:Nova Zelândia|OM:Omã|PA:Panamá|PE:Peru|PG:Papua-Nova Guiné|PH:Filipinas|"
    "PK:Paquistão|PL:Polônia|PR:Porto Rico|PS:Palestina|PT:Portugal|PY:Paraguai|QA:Catar|RO:Romênia|"
    "RS:Sérvia|RU:Rússia|RW:Ruanda|SA:Arábia Saudita|SB:Ilhas Salomão|SD:Sudão|SE:Suécia|SG:Singapura|"
    "SI:Eslovênia|SJ:Svalbard|SK:Eslováquia|SL:Serra Leoa|SN:Senegal|SO:Somália|SR:Suriname|SS:Sudão do Sul|"
    "SV:El Salvador|SY:Síria|SZ:Essuatíni|TD:Chade|TF:Terras Austrais Francesas|TG:Togo|TH:Tailândia|"
    "TJ:Tajiquistão|TL:Timor-Leste|TM:Turcomenistão|TN:Tunísia|TR:Turquia|TT:Trinidad e Tobago|TW:Taiwan|"
    "TZ:Tanzânia|UA:Ucrânia|UG:Uganda|US:EUA|UY:Uruguai|UZ:Uzbequistão|VE:Venezuela|VN:Vietnã|VU:Vanuatu|"
    "YE:Iêmen|ZA:África do Sul|ZM:Zâmbia|ZW:Zimbábue"
)
COUNTRY_PT = dict(p.split(":", 1) for p in _PAISES_PT.split("|"))
PAIS_PT = {COUNTRY_EN[k]: v for k, v in COUNTRY_PT.items() if k in COUNTRY_EN}   # "Brazil" → "Brasil"

# nome em português de cada cidade (as que não estão aqui têm o mesmo nome nas duas línguas)
NOME_PT = {
    "Kuwait City": "Cidade do Kuwait", "Riyadh": "Riad", "Tehran": "Teerã", "Istanbul": "Istambul",
    "Moscow": "Moscou", "Yakutsk": "Iakutsk", "London": "Londres", "Berlin": "Berlim", "Rome": "Roma",
    "Lisbon": "Lisboa", "Amsterdam": "Amsterdã", "Stockholm": "Estocolmo", "Helsinki": "Helsinque",
    "Athens": "Atenas", "Warsaw": "Varsóvia", "Kyiv": "Kiev", "Reykjavik": "Reykjavík", "Accra": "Acra",
    "Addis Ababa": "Adis Abeba", "Cape Town": "Cidade do Cabo", "Johannesburg": "Joanesburgo",
    "Delhi": "Délhi", "Dhaka": "Daca", "Beijing": "Pequim", "Shanghai": "Xangai", "Tokyo": "Tóquio",
    "Seoul": "Seul", "Singapore": "Singapura", "Jakarta": "Jacarta", "Ulaanbaatar": "Ulan Bator",
    "San Francisco": "São Francisco", "Death Valley": "Vale da Morte", "New York": "Nova York",
    "Mexico City": "Cidade do México", "Montevideo": "Montevidéu",
}

_CITIES = """
Dubai|UAE|25.20|55.27|Asia/Dubai
Abu Dhabi|UAE|24.45|54.38|Asia/Dubai
Kuwait City|Kuwait|29.38|47.99|Asia/Kuwait
Riyadh|Saudi Arabia|24.71|46.68|Asia/Riyadh
Doha|Qatar|25.29|51.53|Asia/Qatar
Tehran|Iran|35.69|51.39|Asia/Tehran
Istanbul|Türkiye|41.01|28.98|Europe/Istanbul
Moscow|Russia|55.76|37.62|Europe/Moscow
Yakutsk|Russia|62.03|129.73|Asia/Yakutsk
Novosibirsk|Russia|55.01|82.93|Asia/Novosibirsk
London|UK|51.51|-0.13|Europe/London
Paris|France|48.86|2.35|Europe/Paris
Berlin|Germany|52.52|13.40|Europe/Berlin
Madrid|Spain|40.42|-3.70|Europe/Madrid
Rome|Italy|41.90|12.50|Europe/Rome
Lisbon|Portugal|38.72|-9.14|Europe/Lisbon
Amsterdam|Netherlands|52.37|4.90|Europe/Amsterdam
Oslo|Norway|59.91|10.75|Europe/Oslo
Stockholm|Sweden|59.33|18.07|Europe/Stockholm
Helsinki|Finland|60.17|24.94|Europe/Helsinki
Athens|Greece|37.98|23.73|Europe/Athens
Warsaw|Poland|52.23|21.01|Europe/Warsaw
Kyiv|Ukraine|50.45|30.52|Europe/Kyiv
Reykjavik|Iceland|64.15|-21.94|Atlantic/Reykjavik
Cairo|Egypt|30.04|31.24|Africa/Cairo
Lagos|Nigeria|6.52|3.38|Africa/Lagos
Accra|Ghana|5.60|-0.19|Africa/Accra
Nairobi|Kenya|-1.29|36.82|Africa/Nairobi
Addis Ababa|Ethiopia|9.03|38.74|Africa/Addis_Ababa
Kinshasa|DR Congo|-4.44|15.27|Africa/Kinshasa
Casablanca|Morocco|33.57|-7.59|Africa/Casablanca
Cape Town|South Africa|-33.92|18.42|Africa/Johannesburg
Johannesburg|South Africa|-26.20|28.05|Africa/Johannesburg
Mumbai|India|19.08|72.88|Asia/Kolkata
Delhi|India|28.61|77.21|Asia/Kolkata
Karachi|Pakistan|24.86|67.01|Asia/Karachi
Dhaka|Bangladesh|23.81|90.41|Asia/Dhaka
Beijing|China|39.90|116.40|Asia/Shanghai
Shanghai|China|31.23|121.47|Asia/Shanghai
Hong Kong|China|22.32|114.17|Asia/Hong_Kong
Tokyo|Japan|35.68|139.69|Asia/Tokyo
Seoul|South Korea|37.57|126.98|Asia/Seoul
Singapore|Singapore|1.35|103.82|Asia/Singapore
Bangkok|Thailand|13.76|100.50|Asia/Bangkok
Jakarta|Indonesia|-6.21|106.85|Asia/Jakarta
Manila|Philippines|14.60|120.98|Asia/Manila
Ulaanbaatar|Mongolia|47.89|106.91|Asia/Ulaanbaatar
Sydney|Australia|-33.87|151.21|Australia/Sydney
Melbourne|Australia|-37.81|144.96|Australia/Melbourne
Perth|Australia|-31.95|115.86|Australia/Perth
Auckland|New Zealand|-36.85|174.76|Pacific/Auckland
Honolulu|USA|21.31|-157.86|Pacific/Honolulu
Anchorage|USA|61.22|-149.90|America/Anchorage
Los Angeles|USA|34.05|-118.24|America/Los_Angeles
San Francisco|USA|37.77|-122.42|America/Los_Angeles
Phoenix|USA|33.45|-112.07|America/Phoenix
Death Valley|USA|36.46|-116.87|America/Los_Angeles
Denver|USA|39.74|-104.99|America/Denver
Chicago|USA|41.88|-87.63|America/Chicago
Houston|USA|29.76|-95.37|America/Chicago
New York|USA|40.71|-74.01|America/New_York
Miami|USA|25.76|-80.19|America/New_York
Toronto|Canada|43.65|-79.38|America/Toronto
Vancouver|Canada|49.28|-123.12|America/Vancouver
Montreal|Canada|45.50|-73.57|America/Toronto
Nuuk|Greenland|64.18|-51.72|America/Nuuk
Mexico City|Mexico|19.43|-99.13|America/Mexico_City
Havana|Cuba|23.11|-82.37|America/Havana
Bogotá|Colombia|4.71|-74.07|America/Bogota
Lima|Peru|-12.05|-77.04|America/Lima
Quito|Ecuador|-0.18|-78.47|America/Guayaquil
Santiago|Chile|-33.45|-70.67|America/Santiago
Buenos Aires|Argentina|-34.60|-58.38|America/Argentina/Buenos_Aires
Ushuaia|Argentina|-54.80|-68.30|America/Argentina/Ushuaia
Montevideo|Uruguay|-34.90|-56.16|America/Montevideo
São Paulo|Brazil|-23.55|-46.63|America/Sao_Paulo
Rio de Janeiro|Brazil|-22.91|-43.17|America/Sao_Paulo
Brasília|Brazil|-15.79|-47.88|America/Sao_Paulo
Salvador|Brazil|-12.97|-38.50|America/Bahia
Fortaleza|Brazil|-3.73|-38.52|America/Fortaleza
Recife|Brazil|-8.05|-34.88|America/Recife
Manaus|Brazil|-3.12|-60.02|America/Manaus
Belém|Brazil|-1.46|-48.49|America/Belem
Porto Alegre|Brazil|-30.03|-51.23|America/Sao_Paulo
Curitiba|Brazil|-25.43|-49.27|America/Sao_Paulo
Belo Horizonte|Brazil|-19.92|-43.94|America/Sao_Paulo
Florianópolis|Brazil|-27.60|-48.55|America/Sao_Paulo
Cuiabá|Brazil|-15.60|-56.10|America/Cuiaba
Natal|Brazil|-5.79|-35.21|America/Fortaleza
João Pessoa|Brazil|-7.12|-34.86|America/Fortaleza
Maceió|Brazil|-9.67|-35.74|America/Maceio
Aracaju|Brazil|-10.91|-37.07|America/Maceio
Teresina|Brazil|-5.09|-42.80|America/Fortaleza
São Luís|Brazil|-2.53|-44.30|America/Fortaleza
Palmas|Brazil|-10.18|-48.33|America/Araguaina
Goiânia|Brazil|-16.69|-49.26|America/Sao_Paulo
Campo Grande|Brazil|-20.47|-54.62|America/Campo_Grande
Vitória|Brazil|-20.32|-40.34|America/Sao_Paulo
Porto Velho|Brazil|-8.76|-63.90|America/Porto_Velho
Rio Branco|Brazil|-9.97|-67.81|America/Rio_Branco
Boa Vista|Brazil|2.82|-60.67|America/Boa_Vista
Macapá|Brazil|0.03|-51.07|America/Belem
Campinas|Brazil|-22.91|-47.06|America/Sao_Paulo
Santos|Brazil|-23.96|-46.33|America/Sao_Paulo
Ribeirão Preto|Brazil|-21.18|-47.81|America/Sao_Paulo
Uberlândia|Brazil|-18.92|-48.28|America/Sao_Paulo
Londrina|Brazil|-23.31|-51.16|America/Sao_Paulo
Joinville|Brazil|-26.30|-48.85|America/Sao_Paulo
Caxias do Sul|Brazil|-29.17|-51.18|America/Sao_Paulo
Foz do Iguaçu|Brazil|-25.55|-54.59|America/Sao_Paulo
São Joaquim|Brazil|-28.29|-49.93|America/Sao_Paulo
Campos do Jordão|Brazil|-22.74|-45.59|America/Sao_Paulo
Feira de Santana|Brazil|-12.27|-38.97|America/Bahia
Juazeiro do Norte|Brazil|-7.21|-39.32|America/Fortaleza
Petrolina|Brazil|-9.39|-40.50|America/Recife
Santarém|Brazil|-2.44|-54.71|America/Santarem
"""

CITIES: list[City] = []
_BY_NAME: dict[str, City] = {}
for _line in _CITIES.strip().splitlines():
    _n, _c, _la, _lo, _tz = _line.split("|")
    _city = City(NOME_PT.get(_n, _n), PAIS_PT.get(_c, _c), float(_la), float(_lo), _tz)
    CITIES.append(_city)
    _BY_NAME[fold(_n)] = _BY_NAME[fold(_city.name)] = _city   # aceita o nome em inglês e em português

PRESETS: dict[str, list[str]] = {
    "world": ["Dubai", "Moscow", "São Paulo", "Tokyo", "New York", "Sydney", "Lagos", "London"],
    "brazil": ["São Paulo", "Rio de Janeiro", "Brasília", "Salvador", "Fortaleza", "Manaus", "Porto Alegre", "Curitiba"],
    "brasil2": ["Belém", "Recife", "Cuiabá", "Belo Horizonte", "Florianópolis", "Manaus", "Fortaleza", "Porto Alegre"],
    "norte": ["Manaus", "Belém", "Porto Velho", "Rio Branco", "Boa Vista", "Macapá", "Palmas", "Santarém"],
    "nordeste": ["Salvador", "Fortaleza", "Recife", "São Luís", "Teresina", "Natal", "João Pessoa", "Maceió"],
    "centro_oeste": ["Brasília", "Goiânia", "Cuiabá", "Campo Grande", "Palmas", "Uberlândia"],
    "sudeste": ["São Paulo", "Rio de Janeiro", "Belo Horizonte", "Vitória", "Campinas", "Santos", "Ribeirão Preto",
                "Campos do Jordão"],
    "sul": ["Porto Alegre", "Curitiba", "Florianópolis", "Joinville", "Londrina", "Caxias do Sul", "Foz do Iguaçu",
            "São Joaquim"],
    "regioes": ["Manaus", "Recife", "Brasília", "São Paulo", "Porto Alegre"],
    "norte_a_sul": ["Boa Vista", "Macapá", "Teresina", "Cuiabá", "Brasília", "São Paulo", "Porto Alegre", "São Joaquim"],
    "brasil_mundo": ["São Paulo", "Rio de Janeiro", "Lisbon", "New York", "Tokyo", "London", "Buenos Aires", "Dubai"],
    "europe": ["London", "Paris", "Berlin", "Madrid", "Rome", "Lisbon", "Oslo", "Athens"],
    "usa": ["New York", "Los Angeles", "Chicago", "Miami", "Phoenix", "Denver", "Anchorage", "Honolulu"],
    "asia": ["Tokyo", "Beijing", "Delhi", "Mumbai", "Singapore", "Bangkok", "Seoul", "Jakarta"],
    "latam": ["Mexico City", "Bogotá", "Lima", "Santiago", "Buenos Aires", "São Paulo", "Havana", "Quito"],
    "africa": ["Cairo", "Lagos", "Nairobi", "Cape Town", "Casablanca", "Addis Ababa", "Kinshasa", "Accra"],
    "extremes": ["Yakutsk", "Kuwait City", "Reykjavik", "Singapore", "Ushuaia", "Death Valley", "Nuuk", "Riyadh"],
    "capitals": ["Washington", "Brasília", "London", "Paris", "Beijing", "Tokyo", "Moscow", "Delhi"],
}
# Washington isn't in the table above; add it so the preset resolves.
CITIES.append(City("Washington", "EUA", 38.90, -77.04, "America/New_York"))
_BY_NAME[fold("Washington")] = CITIES[-1]


def find_city(name: str) -> City | None:
    return _BY_NAME.get(fold(name))


def preset(name: str) -> list[City]:
    return [c for c in (find_city(n) for n in PRESETS[name]) if c]


# -- satellite spots: (name, subtitle, lat, lon, size_deg) ------------------------
SATELLITE_SPOTS = [
    ("Manhattan", "Nova York, EUA", 40.758, -73.978, 0.14),
    ("Palm Jumeirah", "Dubai, Emirados Árabes", 25.115, 55.135, 0.10),
    ("Copacabana", "Rio de Janeiro, Brasil", -22.965, -43.190, 0.12),
    ("Fronteira agrícola de Rondônia", "Amazônia, Brasil", -9.95, -63.05, 0.18),
    ("Veneza", "Itália", 45.437, 12.333, 0.10),
    ("Monte Fuji", "Japão", 35.361, 138.727, 0.18),
    ("Grand Canyon", "Arizona, EUA", 36.098, -112.110, 0.18),
    ("Fazendas de Garden City", "Kansas, EUA", 37.97, -100.87, 0.18),
    ("Lençóis Maranhenses", "Maranhão, Brasil", -2.53, -43.12, 0.18),
    ("Cataratas do Iguaçu", "Argentina / Brasil", -25.690, -54.440, 0.10),
    ("O Nilo no Cairo", "Egito", 30.045, 31.235, 0.16),
    ("Uluru", "Território do Norte, Austrália", -25.345, 131.036, 0.12),
    # Brasil (coordenadas conferidas com a geocodificação reversa da API em 2026-12-08)
    ("Encontro das Águas", "Manaus, Amazonas", -3.135, -59.900, 0.14),
    ("Floresta Amazônica", "Reserva Ducke, Manaus, Amazonas", -2.950, -59.950, 0.16),
    ("Floresta Nacional do Tapajós", "Belterra, Pará", -3.100, -55.000, 0.18),
    ("Novo Progresso", "Amazônia, Pará", -7.050, -55.420, 0.18),
    ("Pantanal", "Poconé, Mato Grosso", -17.360, -56.780, 0.18),
    ("Chapada dos Veadeiros", "Alto Paraíso de Goiás, Goiás", -14.130, -47.630, 0.18),
    ("Serra da Capivara", "Caatinga, Piauí", -8.800, -42.550, 0.18),
    ("Serra dos Órgãos", "Mata Atlântica, Rio de Janeiro", -22.460, -43.030, 0.16),
    ("Cânion do Itaimbezinho", "Cambará do Sul, Rio Grande do Sul", -29.170, -50.080, 0.12),
    ("Ilha do Bananal", "Tocantins", -10.800, -50.100, 0.18),
    ("Jalapão", "Mateiros, Tocantins", -10.550, -46.650, 0.18),
    ("Plano Piloto", "Brasília, Distrito Federal", -15.790, -47.880, 0.16),
    ("Usina de Itaipu", "Foz do Iguaçu, Paraná", -25.408, -54.589, 0.14),
    ("Fernando de Noronha", "Pernambuco", -3.855, -32.425, 0.12),
    ("Porto de Santos", "Santos e Guarujá, São Paulo", -23.960, -46.300, 0.14),
    ("Lavouras do oeste baiano", "Luís Eduardo Magalhães, Bahia", -12.090, -45.800, 0.18),
    ("Delta do Parnaíba", "Piauí e Maranhão", -2.850, -41.800, 0.18),
    ("Rio São Francisco", "Petrolina, Pernambuco", -9.390, -40.500, 0.16),
    ("Baía de Guanabara", "Rio de Janeiro", -22.800, -43.150, 0.20),
]

# Rivers whose /terrain/basin result was checked against published basin areas
# (within ~15%). Others can still be requested; some (Nile, Congo, Amazon,
# São Francisco) snap to a local creek or a partial basin, and some (Niger,
# Ob, Zambezi, Columbia) come back far too large.
RIVERS = ["Rhine", "Danube", "Mississippi River", "Volga", "Yangtze", "Ganges", "Rio Grande", "Dnieper",
          "Murray River", "Orinoco", "Elbe", "Loire", "Seine", "Ebro", "Indus"]
# rios brasileiros cuja bacia a API delimita bem (área conferida com a da ANA em 2026-12-08, ±16%;
# o Tocantins inclui o Araguaia). Uruguai, Mearim e Grande ficaram de fora.
RIOS_BR = ["Rio Tietê", "Rio Paraíba do Sul", "Rio Doce", "Rio Iguaçu", "Rio Parnaíba", "Rio Xingu",
           "Rio Jequitinhonha", "Rio Paranapanema", "Rio Jacuí", "Rio Itajaí-Açu", "Rio Tocantins"]
# nome do rio na tela (a busca na API continua com o nome em inglês)
RIO_PT = {"Rhine": "Reno", "Danube": "Danúbio", "Mississippi River": "Mississippi", "Volga": "Volga",
          "Yangtze": "Yangtzé", "Ganges": "Ganges", "Rio Grande": "Rio Grande (Bravo)", "Dnieper": "Dniepre",
          "Murray River": "Murray", "Orinoco": "Orinoco", "Elbe": "Elba", "Loire": "Loire", "Seine": "Sena",
          "Ebro": "Ebro", "Indus": "Indo"}

# cidades brasileiras, na ordem em que a previsão diária as percorre (alterna regiões)
CIDADES_BR = [
    "São Paulo", "Recife", "Manaus", "Porto Alegre", "Brasília", "Rio de Janeiro", "Fortaleza", "Belém", "Curitiba",
    "Cuiabá", "Salvador", "Belo Horizonte", "São Luís", "Florianópolis", "Goiânia", "Natal", "Porto Velho",
    "Vitória", "Teresina", "Campo Grande", "João Pessoa", "Macapá", "Campinas", "Maceió", "Boa Vista", "Londrina",
    "Aracaju", "Rio Branco", "Santos", "Palmas", "Joinville", "Feira de Santana", "Santarém", "Ribeirão Preto",
    "Juazeiro do Norte", "Caxias do Sul", "Uberlândia", "Petrolina", "Foz do Iguaçu", "São Joaquim",
    "Campos do Jordão",
]
