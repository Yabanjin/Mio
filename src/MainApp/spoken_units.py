"""Local quantity expansion before punctuation cleanup and number spelling.

No service calls. SI prefixes, powers and compound units share one catalogue.
The model instruction remains general; this catalogue is an explicit fallback,
not a claim to recognise every specialised abbreviation ever invented.
"""
import re

UNITS = {}


def add(symbol, fr, en, ja, fr_plural=None, en_plural=None):
    UNITS[symbol] = {
        'French': (fr, fr_plural or fr + 's'),
        'English': (en, en_plural or en + 's'),
        'Japanese': (ja, ja),
    }


for row in (
    ('g', 'gramme', 'gram', 'グラム'),
    ('m', 'mètre', 'meter', 'メートル'),
    ('l', 'litre', 'liter', 'リットル'),
    ('s', 'seconde', 'second', '秒'),
    ('A', 'ampère', 'ampere', 'アンペア'),
    ('V', 'volt', 'volt', 'ボルト'),
    ('W', 'watt', 'watt', 'ワット'),
    ('J', 'joule', 'joule', 'ジュール'),
    ('Pa', 'pascal', 'pascal', 'パスカル'),
    ('Hz', 'hertz', 'hertz', 'ヘルツ', 'hertz', 'hertz'),
    ('N', 'newton', 'newton', 'ニュートン'),
    ('Ω', 'ohm', 'ohm', 'オーム'),
    ('F', 'farad', 'farad', 'ファラド'),
    ('H', 'henry', 'henry', 'ヘンリー', 'henrys', 'henries'),
    ('T', 'tesla', 'tesla', 'テスラ'),
    ('S', 'siemens', 'siemens', 'ジーメンス', 'siemens', 'siemens'),
    ('Wb', 'weber', 'weber', 'ウェーバ'),
    ('C', 'coulomb', 'coulomb', 'クーロン'),
    ('K', 'kelvin', 'kelvin', 'ケルビン'),
    ('mol', 'mole', 'mole', 'モル'),
    ('cd', 'candela', 'candela', 'カンデラ'),
    ('lm', 'lumen', 'lumen', 'ルーメン'),
    ('lx', 'lux', 'lux', 'ルクス', 'lux', 'lux'),
    ('Bq', 'becquerel', 'becquerel', 'ベクレル'),
    ('Gy', 'gray', 'gray', 'グレイ'),
    ('Sv', 'sievert', 'sievert', 'シーベルト'),
    ('kat', 'katal', 'katal', 'カタール'),
):
    add(*row)

PREFIXES = (
    ('Q', 'quetta', 'quetta', 'クエタ'), ('R', 'ronna', 'ronna', 'ロナ'),
    ('Y', 'yotta', 'yotta', 'ヨタ'), ('Z', 'zetta', 'zetta', 'ゼタ'),
    ('E', 'exa', 'exa', 'エクサ'), ('P', 'péta', 'peta', 'ペタ'),
    ('T', 'téra', 'tera', 'テラ'), ('G', 'giga', 'giga', 'ギガ'),
    ('M', 'méga', 'mega', 'メガ'), ('k', 'kilo', 'kilo', 'キロ'),
    ('h', 'hecto', 'hecto', 'ヘクト'), ('da', 'déca', 'deca', 'デカ'),
    ('d', 'déci', 'deci', 'デシ'), ('c', 'centi', 'centi', 'センチ'),
    ('m', 'milli', 'milli', 'ミリ'), ('µ', 'micro', 'micro', 'マイクロ'),
    ('μ', 'micro', 'micro', 'マイクロ'), ('u', 'micro', 'micro', 'マイクロ'),
    ('n', 'nano', 'nano', 'ナノ'), ('p', 'pico', 'pico', 'ピコ'),
    ('f', 'femto', 'femto', 'フェムト'), ('a', 'atto', 'atto', 'アト'),
    ('z', 'zepto', 'zepto', 'ゼプト'), ('y', 'yocto', 'yocto', 'ヨクト'),
    ('r', 'ronto', 'ronto', 'ロント'), ('q', 'quecto', 'quecto', 'クエクト'),
)
for symbol, names in list(UNITS.items()):
    for prefix, fr, en, ja in PREFIXES:
        UNITS[prefix + symbol] = {
            'French': tuple(fr + x for x in names['French']),
            'English': tuple(en + x for x in names['English']),
            'Japanese': tuple(ja + x for x in names['Japanese']),
        }
for symbol, names in list(UNITS.items()):
    if symbol.endswith('l'):
        UNITS[symbol[:-1] + 'L'] = names
for row in (
    ('min', 'minute', 'minute', '分'), ('h', 'heure', 'hour', '時間'),
    ('j', 'jour', 'day', '日'), ('d', 'jour', 'day', '日'),
    ('t', 'tonne', 'tonne', 'トン'), ('ha', 'hectare', 'hectare', 'ヘクタール'),
    ('bar', 'bar', 'bar', 'バール'), ('mbar', 'millibar', 'millibar', 'ミリバール'),
    ('psi', 'livre par pouce carré', 'pound per square inch', '重量ポンド毎平方インチ', 'livres par pouce carré', 'pounds per square inch'),
    ('in', 'pouce', 'inch', 'インチ', 'pouces', 'inches'),
    ('ft', 'pied', 'foot', 'フィート', 'pieds', 'feet'),
    ('yd', 'yard', 'yard', 'ヤード'), ('mi', 'mille', 'mile', 'マイル'),
    ('lb', 'livre', 'pound', 'ポンド'), ('oz', 'once', 'ounce', 'オンス'),
    ('kn', 'nœud', 'knot', 'ノット'),
    ('rpm', 'tour par minute', 'revolution per minute', '回転毎分', 'tours par minute', 'revolutions per minute'),
    ('tr/min', 'tour par minute', 'revolution per minute', '回転毎分', 'tours par minute', 'revolutions per minute'),
    ('°C', 'degré Celsius', 'degree Celsius', '度', 'degrés Celsius', 'degrees Celsius'),
    ('°F', 'degré Fahrenheit', 'degree Fahrenheit', '度', 'degrés Fahrenheit', 'degrees Fahrenheit'),
    ('°', 'degré', 'degree', '度'), ('rad', 'radian', 'radian', 'ラジアン'),
    ('%', 'pour cent', 'percent', 'パーセント', 'pour cent', 'percent'),
    ('‰', 'pour mille', 'per mille', 'パーミル', 'pour mille', 'per mille'),
    ('Wh', 'wattheure', 'watt hour', 'ワット時'), ('kWh', 'kilowattheure', 'kilowatt hour', 'キロワット時'),
    ('Ah', 'ampère heure', 'ampere hour', 'アンペア時', 'ampères heures', 'ampere hours'),
    ('mAh', 'milliampère heure', 'milliampere hour', 'ミリアンペア時', 'milliampères heures', 'milliampere hours'),
    ('bit', 'bit', 'bit', 'ビット'), ('B', 'octet', 'byte', 'バイト'),
    ('o', 'octet', 'byte', 'バイト'), ('Mo', 'mégaoctet', 'megabyte', 'メガバイト'),
    ('Go', 'gigaoctet', 'gigabyte', 'ギガバイト'), ('To', 'téraoctet', 'terabyte', 'テラバイト'),
    ('kB', 'kilooctet', 'kilobyte', 'キロバイト'), ('MB', 'mégaoctet', 'megabyte', 'メガバイト'),
    ('GB', 'gigaoctet', 'gigabyte', 'ギガバイト'), ('TB', 'téraoctet', 'terabyte', 'テラバイト'),
    ('€', 'euro', 'euro', 'ユーロ'), ('$', 'dollar', 'dollar', 'ドル'),
    ('£', 'livre sterling', 'pound sterling', 'ポンド', 'livres sterling', 'pounds sterling'),
    ('¥', 'yen', 'yen', '円', 'yens', 'yen'),
):
    add(*row)

SYMBOL = '(?:' + '|'.join(re.escape(x) for x in sorted(UNITS, key=len, reverse=True)) + ')'
ATOM = SYMBOL + r'(?:[²³]|\^[23])?'
EXPR = ATOM + r'(?:\s*[/·⋅*]\s*' + ATOM + r')*'
WORDS = r'(?:zéro|zero|un|une|deux|trois|quatre|cinq|six|sept|huit|neuf|dix|onze|douze|treize|quatorze|quinze|seize|vingt|trente|quarante|cinquante|soixante|cent|cents|mille|million|millions|milliard|milliards|one|two|three|four|five|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand|million|billion)'
QUANTITY = r'(?:\d+(?:[.,]\d+)?|' + WORDS + r'(?:[ -]+(?:et |and )?' + WORDS + r')*|[〇零一二三四五六七八九十百千万億兆]+)'
MEASURE = re.compile(r'(?<![A-Za-zÀ-ÿ0-9_])(?P<q>' + QUANTITY + r')\s*(?P<u>' + EXPR + r')(?![A-Za-zÀ-ÿ0-9_])')
SCRIPT_WORD = re.compile(r'[A-Za-zÀ-ÿ]+|[\u3040-\u30ff\u3400-\u9fff]+')


def expand_units(text, default_language='French', latin_language=None, japanese_units=None):
    """Expand units before clean_text_for_tts removes their symbols."""
    def language(match):
        left = text[max(0, match.start() - 80):match.start()]
        right = text[match.end():match.end() + 80]
        before, after = list(SCRIPT_WORD.finditer(left)), list(SCRIPT_WORD.finditer(right))
        neighbours = []
        if before:
            neighbours.append((len(left) - before[-1].end(), before[-1].group()))
        if after:
            neighbours.append((after[0].start(), after[0].group()))
        if neighbours:
            nearest = min(neighbours, key=lambda x: x[0])[1]
            if re.search(r'[\u3040-\u30ff\u3400-\u9fff]', nearest):
                return 'Japanese'
            if latin_language:
                return latin_language(left + ' ' + right, default_language)
        return default_language

    def unit_name(expression, lang, plural):
        parts = re.split(r'\s*([/·⋅*])\s*', expression)
        result = []
        denominator = False
        for part in parts:
            if part in ('/', '·', '⋅', '*'):
                denominator = part == '/'
                result.append({'French': 'par' if denominator else 'fois', 'English': 'per' if denominator else 'times', 'Japanese': '毎' if denominator else '掛ける'}[lang])
                continue
            power = 2 if part.endswith(('²', '^2')) else 3 if part.endswith(('³', '^3')) else 1
            symbol = re.sub(r'(?:[²³]|\^[23])$', '', part)
            name = UNITS[symbol][lang][int(plural and not denominator)]
            if lang == 'Japanese' and japanese_units:
                name = japanese_units.get(symbol, name)
            if power > 1:
                if lang == 'Japanese':
                    name = ('平方' if power == 2 else '立方') + name
                elif lang == 'French':
                    name += (' carrés' if power == 2 else ' cubes') if plural and not denominator else (' carré' if power == 2 else ' cube')
                else:
                    name += ' squared' if power == 2 else ' cubed'
            result.append(name)
        return ' '.join(result)

    def measurement(match):
        lang = language(match)
        if lang not in ('French', 'English', 'Japanese'):
            lang = default_language
        quantity, expression = match.group('q', 'u')
        try:
            amount = float(quantity.replace(',', '.'))
            plural = amount >= 2 if lang == 'French' else amount != 1
        except ValueError:
            plural = quantity.casefold() not in ('un', 'une', 'one', '一')
        if lang == 'Japanese' and expression in ('°C', '°F'):
            return ('摂氏' if expression == '°C' else '華氏') + quantity + '度'
        return quantity + ' ' + unit_name(expression, lang, plural)

    # Preserve grouped digits as a single value before number conversion.
    text = re.sub(r'(?<!\d)\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?!\d)', lambda m: re.sub(r'\s', '', m.group()), text)
    text = re.sub(r'(?<!\d)\d{1,3}(?:,\d{3})+(?:\.\d+)?(?!\d)',
                  lambda m: m.group().replace(',', '') if language(m) in ('English', 'Japanese') else m.group(), text)
    def scientific(match):
        if language(match) == 'Japanese':
            return match.group(1) + '掛ける十の' + match.group(2).lstrip('+') + '乗'
        words = {'French': ' fois dix puissance ', 'English': ' times ten to the power of ', 'Japanese': '掛ける十の累乗'}[language(match)]
        return match.group(1) + words + match.group(2).lstrip('+')
    text = re.sub(r'(\d+(?:[.,]\d+)?)[eE]([+-]?\d+)', scientific, text)
    def clock(match):
        h, m, s = match.group(1, 2, 3)
        if int(h) > 23 or int(m) > 59 or s is not None and int(s) > 59:
            return match.group()
        lang = language(match)
        if lang == 'Japanese':
            return h + '時' + m + '分' + (s + '秒' if s else '')
        return h + ' ' + UNITS['h'][lang][int(int(h) != 1)] + ' ' + m + ' ' + UNITS['min'][lang][int(int(m) != 1)] + ((' ' + s + ' ' + UNITS['s'][lang][int(int(s) != 1)]) if s else '')
    text = re.sub(r'(?<!\d)(\d{1,2})(?:h|:)(\d{2})(?::(\d{2}))?(?!\d)', clock, text)
    def minus(match):
        return {'French': 'moins ', 'English': 'minus ', 'Japanese': 'マイナス'}[language(match)]
    text = re.sub(r'(?<!\w)[−-](?=\d)', minus, text)
    text = re.sub(r'([€$£¥])\s*(\d+(?:[.,]\d+)?)', lambda m: m.group(2) + ' ' + m.group(1), text)
    text = MEASURE.sub(measurement, text)
    text = re.sub(r'(?<!\d)(\d+)\s*/\s*(\d+)(?!\d)',
                  lambda m: m.group(2) + '分の' + m.group(1) if language(m) == 'Japanese'
                  else m.group(1) + (' over ' if language(m) == 'English' else ' sur ') + m.group(2), text)
    return text
