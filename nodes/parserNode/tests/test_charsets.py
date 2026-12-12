"""E6: charset allowlist, aliases and the windows-1252 last resort."""

from __future__ import annotations

import codecs
import re
from pathlib import Path

import pytest

from decoyai.email_parser import charsets

CONTRACT = Path(__file__).resolve().parent.parent / "docs" / "email-parser" / "normalized-email-v1.md"

# Labels Python would decode with, but which are not character sets. They must never resolve.
REFUSED = [
    "utf-7", "unicode_escape", "raw_unicode_escape", "unicode-escape", "idna", "punycode", "rot13", "rot_13",
    "base64", "hex", "zlib", "quopri", "uu", "bz2", "mbcs", "oem", "charmap", "utf-8-sig", "utf_8_sig",
    "iso-2022-kr", "iso-2022-cn", "hz", "undefined", "unknown-8bit", "x-unknown", "default", "",
]


def test_every_canonical_charset_is_a_python_text_encoding():
    for canonical, codec in charsets.CANONICAL.items():
        info = codecs.lookup(codec)
        assert info._is_text_encoding, canonical  # noqa: SLF001


def test_canonical_names_are_normalized_and_resolve_to_themselves():
    for canonical in charsets.CANONICAL:
        assert canonical == charsets.normalize_label(canonical)
        assert charsets.resolve(canonical) == canonical


def test_every_alias_resolves_to_exactly_one_canonical_name():
    seen: dict[str, str] = {}
    for canonical, labels in charsets.ALIASES.items():
        assert canonical in charsets.CANONICAL
        for label in labels:
            assert label == charsets.normalize_label(label), label
            assert label not in charsets.CANONICAL, label
            assert label not in seen, f"{label} listed for {seen.get(label)} and {canonical}"
            seen[label] = canonical
            assert charsets.resolve(label) == canonical
    assert set(charsets.ALIASES) == set(charsets.CANONICAL)


@pytest.mark.parametrize("label", REFUSED)
def test_non_charset_codecs_are_refused(label):
    assert charsets.resolve(label) is None


def test_refused_labels_include_codecs_python_would_run():
    # The reason for the allowlist: Python accepts these as text decoders, and they rewrite text.
    for label in ("utf-7", "unicode_escape", "raw_unicode_escape", "idna"):
        assert codecs.lookup(label)._is_text_encoding  # noqa: SLF001
    assert b"caf\\u00e9".decode("unicode_escape") == "café"


@pytest.mark.parametrize(
    ("label", "canonical"),
    [
        ('"UTF-8"', "utf-8"),
        (" utf8 ", "utf-8"),
        ("'Windows-1252'", "windows-1252"),
        ("ISO-8859-8-I", "iso-8859-8"),
        ("latin1", "iso-8859-1"),
        ("US-ASCII", "us-ascii"),
        ("gb2312", "gbk"),
        ("ks_c_5601-1987", "euc-kr"),
        ("Shift_JIS", "shift_jis"),
        (None, None),
    ],
)
def test_label_resolution(label, canonical):
    assert charsets.resolve(label) == canonical


def test_last_resort_never_fails_and_maps_undefined_bytes_like_latin1():
    every_byte = bytes(range(256))
    text = charsets.decode_windows_1252_last_resort(every_byte)
    assert len(text) == 256
    assert text[0x80] == "€" and text[0x93] == "“"
    for undefined in (0x81, 0x8D, 0x8F, 0x90, 0x9D):
        assert text[undefined] == chr(undefined)
    with pytest.raises(UnicodeDecodeError):
        every_byte.decode("cp1252")  # the strict codec fails on the undefined bytes


def _contract_table() -> dict[str, tuple[str, list[str]]]:
    section = CONTRACT.read_text(encoding="utf-8").split("### 4.2.1", 1)[1].split("\n### ", 1)[0]
    rows = {}
    for line in section.splitlines():
        if not line.startswith("| `"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        canonical = cells[0].strip("`")
        codec = cells[1].strip("`")
        aliases = re.findall(r"`([^`]+)`", cells[2])
        rows[canonical] = (codec, aliases)
    return rows


def test_contract_table_matches_the_code():
    table = _contract_table()
    assert list(table) == list(charsets.CANONICAL)
    for canonical, (codec, aliases) in table.items():
        assert codec == charsets.CANONICAL[canonical], canonical
        assert aliases == list(charsets.ALIASES[canonical]), canonical
