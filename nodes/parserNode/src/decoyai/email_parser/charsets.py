"""Charset allowlist, aliases and decoders (contract §4.2 and §4.2.1; decision log E6).

Every charset label taken from a message goes through :func:`resolve` before
any codec name reaches Python. A label is accepted only if it resolves to a
canonical name in :data:`CANONICAL`, which lists real character sets only.
Python also accepts codec names such as ``unicode_escape``, ``utf-7`` or
``idna``; they rewrite text, so they are not in the table and resolve to
``None``.

The canonical name is what ``TextResult.charset_used`` reports. Where the
WHATWG Encoding Standard decodes a label with a superset (Shift_JIS,
EUC-KR, Big5), the same superset codec is used here. Unlike WHATWG,
``us-ascii`` and ``iso-8859-1`` keep their own strict decoders and are not
folded into windows-1252.

The tables are mirrored in contract §4.2.1; a test keeps the two equal.
"""

from __future__ import annotations

import codecs

# canonical name -> Python codec
CANONICAL: dict[str, str] = {
    "utf-8": "utf_8",
    "utf-16": "utf_16",
    "utf-16le": "utf_16_le",
    "utf-16be": "utf_16_be",
    "utf-32": "utf_32",
    "utf-32le": "utf_32_le",
    "utf-32be": "utf_32_be",
    "us-ascii": "ascii",
    "iso-8859-1": "latin_1",
    "iso-8859-2": "iso8859_2",
    "iso-8859-3": "iso8859_3",
    "iso-8859-4": "iso8859_4",
    "iso-8859-5": "iso8859_5",
    "iso-8859-6": "iso8859_6",
    "iso-8859-7": "iso8859_7",
    "iso-8859-8": "iso8859_8",
    "iso-8859-9": "iso8859_9",
    "iso-8859-10": "iso8859_10",
    "iso-8859-11": "iso8859_11",
    "iso-8859-13": "iso8859_13",
    "iso-8859-14": "iso8859_14",
    "iso-8859-15": "iso8859_15",
    "iso-8859-16": "iso8859_16",
    "windows-874": "cp874",
    "windows-1250": "cp1250",
    "windows-1251": "cp1251",
    "windows-1252": "cp1252",
    "windows-1253": "cp1253",
    "windows-1254": "cp1254",
    "windows-1255": "cp1255",
    "windows-1256": "cp1256",
    "windows-1257": "cp1257",
    "windows-1258": "cp1258",
    "koi8-r": "koi8_r",
    "koi8-u": "koi8_u",
    "ibm866": "cp866",
    "macintosh": "mac_roman",
    "x-mac-cyrillic": "mac_cyrillic",
    "gbk": "gbk",
    "gb18030": "gb18030",
    "big5": "big5hkscs",
    "euc-jp": "euc_jp",
    "iso-2022-jp": "iso2022_jp",
    "shift_jis": "cp932",
    "euc-kr": "cp949",
}

# canonical name -> extra labels that resolve to it
ALIASES: dict[str, tuple[str, ...]] = {
    "utf-8": ("utf8", "unicode-1-1-utf-8", "unicode11utf8", "unicode20utf8", "x-unicode20utf8"),
    "utf-16": ("utf16",),
    "utf-16le": ("utf16le",),
    "utf-16be": ("utf16be",),
    "utf-32": ("utf32",),
    "utf-32le": ("utf32le",),
    "utf-32be": ("utf32be",),
    "us-ascii": (
        "ascii", "us_ascii", "us", "ansi_x3.4-1968", "ansi_x3.4-1986", "iso-ir-6",
        "iso_646.irv:1991", "iso646-us", "ibm367", "cp367", "csascii",
    ),
    "iso-8859-1": (
        "latin1", "latin-1", "l1", "iso8859-1", "iso88591", "iso_8859-1", "iso8859_1",
        "iso_8859-1:1987", "iso-ir-100", "ibm819", "cp819", "csisolatin1",
    ),
    "iso-8859-2": ("latin2", "l2", "iso8859-2", "iso88592", "iso_8859-2", "iso8859_2", "iso_8859-2:1987", "iso-ir-101", "csisolatin2"),
    "iso-8859-3": ("latin3", "l3", "iso8859-3", "iso88593", "iso_8859-3", "iso8859_3", "iso_8859-3:1988", "iso-ir-109", "csisolatin3"),
    "iso-8859-4": ("latin4", "l4", "iso8859-4", "iso88594", "iso_8859-4", "iso8859_4", "iso_8859-4:1988", "iso-ir-110", "csisolatin4"),
    "iso-8859-5": ("cyrillic", "iso8859-5", "iso88595", "iso_8859-5", "iso8859_5", "iso_8859-5:1988", "iso-ir-144", "csisolatincyrillic"),
    "iso-8859-6": (
        "arabic", "iso8859-6", "iso88596", "iso_8859-6", "iso8859_6", "iso_8859-6:1987", "iso-ir-127",
        "iso-8859-6-e", "iso-8859-6-i", "asmo-708", "ecma-114", "csisolatinarabic",
    ),
    "iso-8859-7": (
        "greek", "greek8", "iso8859-7", "iso88597", "iso_8859-7", "iso8859_7", "iso_8859-7:1987", "iso-ir-126",
        "elot_928", "ecma-118", "sun_eu_greek", "csisolatingreek",
    ),
    "iso-8859-8": (
        "hebrew", "iso8859-8", "iso88598", "iso_8859-8", "iso8859_8", "iso_8859-8:1988", "iso-ir-138",
        "iso-8859-8-e", "iso-8859-8-i", "csiso88598e", "csiso88598i", "csisolatinhebrew", "logical", "visual",
    ),
    "iso-8859-9": ("latin5", "l5", "iso8859-9", "iso88599", "iso_8859-9", "iso8859_9", "iso_8859-9:1989", "iso-ir-148", "csisolatin5"),
    "iso-8859-10": ("latin6", "l6", "iso8859-10", "iso885910", "iso_8859-10", "iso8859_10", "iso-ir-157", "csisolatin6"),
    "iso-8859-11": ("iso8859-11", "iso885911", "iso_8859-11", "iso8859_11"),
    "iso-8859-13": ("latin7", "l7", "iso8859-13", "iso885913", "iso_8859-13", "iso8859_13"),
    "iso-8859-14": ("latin8", "l8", "iso8859-14", "iso885914", "iso_8859-14", "iso8859_14"),
    "iso-8859-15": ("latin9", "l9", "iso8859-15", "iso885915", "iso_8859-15", "iso8859_15", "csisolatin9"),
    "iso-8859-16": ("latin10", "l10", "iso8859-16", "iso885916", "iso_8859-16", "iso8859_16"),
    "windows-874": ("cp874", "dos-874", "tis-620"),
    "windows-1250": ("cp1250", "x-cp1250"),
    "windows-1251": ("cp1251", "x-cp1251"),
    "windows-1252": ("cp1252", "x-cp1252"),
    "windows-1253": ("cp1253", "x-cp1253"),
    "windows-1254": ("cp1254", "x-cp1254"),
    "windows-1255": ("cp1255", "x-cp1255"),
    "windows-1256": ("cp1256", "x-cp1256"),
    "windows-1257": ("cp1257", "x-cp1257"),
    "windows-1258": ("cp1258", "x-cp1258"),
    "koi8-r": ("koi8", "koi", "koi8_r", "cskoi8r"),
    "koi8-u": ("koi8_u", "koi8-ru"),
    "ibm866": ("cp866", "866", "csibm866"),
    "macintosh": ("mac", "x-mac-roman", "csmacintosh"),
    "x-mac-cyrillic": ("x-mac-ukrainian",),
    "gbk": (
        "gb2312", "gb_2312", "gb_2312-80", "csgb2312", "csiso58gb231280", "iso-ir-58",
        "chinese", "x-gbk", "cp936", "windows-936", "euc-cn",
    ),
    "gb18030": (),
    "big5": ("big5-hkscs", "big5hkscs", "cn-big5", "csbig5", "x-x-big5"),
    "euc-jp": ("eucjp", "x-euc-jp", "cseucpkdfmtjapanese"),
    "iso-2022-jp": ("csiso2022jp",),
    "shift_jis": ("shift-jis", "sjis", "x-sjis", "ms_kanji", "ms932", "cp932", "windows-31j", "csshiftjis"),
    "euc-kr": (
        "euckr", "ks_c_5601-1987", "ks_c_5601-1989", "ksc5601", "ksc_5601", "iso-ir-149",
        "korean", "cp949", "windows-949", "cseuckr", "csksc56011987",
    ),
}

_LOOKUP: dict[str, str] = {name: name for name in CANONICAL}
for _canonical, _labels in ALIASES.items():
    for _label in _labels:
        _LOOKUP[_label] = _canonical


def normalize_label(label: str) -> str:
    """Trim the label, remove surrounding quotes and lowercase it."""
    return label.strip().strip("\"'").strip().lower()


def resolve(label: str | None) -> str | None:
    """Return the canonical charset name for a declared label, or ``None``."""
    if label is None:
        return None
    return _LOOKUP.get(normalize_label(label))


def decode_strict(data: bytes, canonical: str) -> str:
    """Decode with the codec of an allowlisted charset; raise on any invalid byte."""
    return data.decode(CANONICAL[canonical], "strict")


# windows-1252 with its five undefined bytes (0x81, 0x8D, 0x8F, 0x90, 0x9D)
# mapped to the code point of the same value, as Latin-1 does. It never fails.
_WINDOWS_1252_LAST_RESORT_TABLE = "".join(
    bytes([b]).decode("cp1252", errors="ignore") or chr(b) for b in range(256)
)


def decode_windows_1252_last_resort(data: bytes) -> str:
    """The last-resort decoder of contract §4.2 step 4."""
    return codecs.charmap_decode(data, "strict", _WINDOWS_1252_LAST_RESORT_TABLE)[0]
