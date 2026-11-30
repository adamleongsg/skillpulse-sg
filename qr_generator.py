"""Pure-Python ISO/IEC 18004 QR Code Generator (Byte Mode, Error Correction Level M).

Zero external dependencies! Produces standards-compliant scannable QR codes in:
  - Raw boolean module matrix
  - Vector SVG string / file
  - High-contrast PNG bytes / file (encoded using Python's built-in zlib + struct)

Supports Versions 1 through 10 (up to 213 UTF-8 bytes — plenty for any URL).
"""

from __future__ import annotations

import struct
import zlib
from pathlib import Path

# ISO/IEC 18004 Table 9 — Error Correction Level M parameters (Versions 1..10):
# version: (total_codewords, ec_per_block, [(num_blocks, data_codewords_per_block), ...])
EC_M_PARAMS: dict[int, tuple[int, int, list[tuple[int, int]]]] = {
    1: (26, 10, [(1, 16)]),
    2: (44, 16, [(1, 28)]),
    3: (70, 26, [(1, 44)]),
    4: (100, 18, [(2, 32)]),
    5: (134, 24, [(2, 43)]),
    6: (172, 16, [(4, 27)]),
    7: (196, 18, [(4, 31)]),
    8: (242, 22, [(2, 38), (2, 39)]),
    9: (292, 22, [(3, 36), (2, 37)]),
    10: (346, 26, [(4, 43), (1, 44)]),
}

# ISO/IEC 18004 Table E.1 — Alignment pattern center coordinates
ALIGNMENT_CENTERS: dict[int, list[int]] = {
    1: [],
    2: [6, 18],
    3: [6, 22],
    4: [6, 26],
    5: [6, 30],
    6: [6, 34],
    7: [6, 22, 38],
    8: [6, 24, 42],
    9: [6, 26, 46],
    10: [6, 28, 50],
}

# Precompute GF(256) exp/log tables for primitive polynomial x^8 + x^4 + x^3 + x^2 + 1 (0x11D)
_GF_EXP = [0] * 512
_GF_LOG = [0] * 256
_x = 1
for _i in range(255):
    _GF_EXP[_i] = _x
    _GF_LOG[_x] = _i
    _x <<= 1
    if _x & 0x100:
        _x ^= 0x11D
for _i in range(255, 512):
    _GF_EXP[_i] = _GF_EXP[_i - 255]


def _gf_mul(a: int, b: int) -> int:
    if a == 0 or b == 0:
        return 0
    return _GF_EXP[_GF_LOG[a] + _GF_LOG[b]]


def _rs_generator_poly(degree: int) -> list[int]:
    poly = [1]
    for i in range(degree):
        root = _GF_EXP[i]
        next_poly = [0] * (len(poly) + 1)
        for j, coef in enumerate(poly):
            next_poly[j] ^= coef
            next_poly[j + 1] ^= _gf_mul(coef, root)
        poly = next_poly
    return poly


def rs_encode(data: list[int], ec_len: int) -> list[int]:
    gen = _rs_generator_poly(ec_len)
    rem = list(data) + [0] * ec_len
    for i in range(len(data)):
        factor = rem[i]
        if factor != 0:
            for j in range(1, len(gen)):
                rem[i + j] ^= _gf_mul(gen[j], factor)
    return rem[len(data) :]


def _select_version(byte_len: int) -> int:
    for version in range(1, 11):
        _, _, groups = EC_M_PARAMS[version]
        total_data_bytes = sum(cnt * cw for cnt, cw in groups)
        count_bits = 8 if version <= 9 else 16
        if 4 + count_bits + byte_len * 8 <= total_data_bytes * 8:
            return version
    raise ValueError(f"Payload too long ({byte_len} bytes); maximum supported is 213 bytes.")


def _encode_data_codewords(payload: bytes, version: int) -> list[int]:
    _, _, groups = EC_M_PARAMS[version]
    total_data_bytes = sum(cnt * cw for cnt, cw in groups)
    count_bits = 8 if version <= 9 else 16

    bits: list[int] = []

    def append_bits(val: int, length: int) -> None:
        for shift in range(length - 1, -1, -1):
            bits.append((val >> shift) & 1)

    append_bits(0b0100, 4)  # Byte mode
    append_bits(len(payload), count_bits)
    for b in payload:
        append_bits(b, 8)

    max_bits = total_data_bytes * 8
    append_bits(0, min(4, max_bits - len(bits)))

    while len(bits) % 8 != 0:
        bits.append(0)

    codewords = []
    for i in range(0, len(bits), 8):
        byte_val = 0
        for b in bits[i : i + 8]:
            byte_val = (byte_val << 1) | b
        codewords.append(byte_val)

    pad_bytes = (0xEC, 0x11)
    pad_idx = 0
    while len(codewords) < total_data_bytes:
        codewords.append(pad_bytes[pad_idx % 2])
        pad_idx += 1

    return codewords


def _interleave_blocks(data_cw: list[int], version: int) -> list[int]:
    _, ec_len, groups = EC_M_PARAMS[version]
    data_blocks: list[list[int]] = []
    ec_blocks: list[list[int]] = []

    offset = 0
    for count, cw_len in groups:
        for _ in range(count):
            blk = data_cw[offset : offset + cw_len]
            offset += cw_len
            data_blocks.append(blk)
            ec_blocks.append(rs_encode(blk, ec_len))

    result: list[int] = []
    max_data_len = max(len(b) for b in data_blocks)
    for i in range(max_data_len):
        for blk in data_blocks:
            if i < len(blk):
                result.append(blk[i])
    for i in range(ec_len):
        for eblk in ec_blocks:
            result.append(eblk[i])
    return result


def _format_bits(mask: int) -> int:
    data = (0b00 << 3) | (mask & 0b111)  # EC Level M = 00
    rem = data << 10
    for i in range(4, -1, -1):
        if rem & (1 << (i + 10)):
            rem ^= 0x537 << i
    return ((data << 10) | rem) ^ 0x5412


def _version_bits(version: int) -> int:
    rem = version << 12
    for i in range(5, -1, -1):
        if rem & (1 << (i + 12)):
            rem ^= 0x1F25 << i
    return (version << 12) | rem


def _build_base_matrix(version: int) -> tuple[list[list[bool]], list[list[bool]]]:
    size = 17 + 4 * version
    modules = [[False] * size for _ in range(size)]
    is_func = [[False] * size for _ in range(size)]

    def set_func(r: int, c: int, val: bool) -> None:
        if 0 <= r < size and 0 <= c < size:
            modules[r][c] = val
            is_func[r][c] = True

    def draw_finder(top: int, left: int) -> None:
        for dr in range(-1, 8):
            for dc in range(-1, 8):
                r, c = top + dr, left + dc
                if not (0 <= r < size and 0 <= c < size):
                    continue
                if 0 <= dr <= 6 and 0 <= dc <= 6:
                    dark = (
                        dr in (0, 6)
                        or dc in (0, 6)
                        or (2 <= dr <= 4 and 2 <= dc <= 4)
                    )
                else:
                    dark = False
                set_func(r, c, dark)

    draw_finder(0, 0)
    draw_finder(0, size - 7)
    draw_finder(size - 7, 0)

    for i in range(8, size - 8):
        dark = (i % 2) == 0
        set_func(6, i, dark)
        set_func(i, 6, dark)

    centers = ALIGNMENT_CENTERS[version]
    for r_c in centers:
        for c_c in centers:
            if (
                (r_c <= 8 and c_c <= 8)
                or (r_c <= 8 and c_c >= size - 9)
                or (r_c >= size - 9 and c_c <= 8)
            ):
                continue
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    dark = max(abs(dr), abs(dc)) != 1
                    set_func(r_c + dr, c_c + dc, dark)

    for i in range(9):
        if i != 6:
            set_func(8, i, False)
            set_func(i, 8, False)
    for i in range(8):
        set_func(8, size - 1 - i, False)
    for i in range(7):
        set_func(size - 1 - i, 8, False)
    set_func(size - 8, 8, True)

    if version >= 7:
        vbits = _version_bits(version)
        for i in range(18):
            bit = bool((vbits >> i) & 1)
            a = size - 11 + (i % 3)
            b = i // 3
            set_func(b, a, bit)
            set_func(a, b, bit)

    return modules, is_func


def _place_codewords(
    modules: list[list[bool]], is_func: list[list[bool]], codewords: list[int]
) -> None:
    size = len(modules)
    bits: list[bool] = []
    for cw in codewords:
        for shift in range(7, -1, -1):
            bits.append(bool((cw >> shift) & 1))

    bit_idx = 0
    upward = True
    col = size - 1
    while col > 0:
        if col == 6:
            col -= 1
        rows = range(size - 1, -1, -1) if upward else range(size)
        for r in rows:
            for c in (col, col - 1):
                if not is_func[r][c]:
                    modules[r][c] = bits[bit_idx] if bit_idx < len(bits) else False
                    bit_idx += 1
        upward = not upward
        col -= 2


def _mask_condition(mask: int, r: int, c: int) -> bool:
    if mask == 0:
        return (r + c) % 2 == 0
    if mask == 1:
        return r % 2 == 0
    if mask == 2:
        return c % 3 == 0
    if mask == 3:
        return (r + c) % 3 == 0
    if mask == 4:
        return (r // 2 + c // 3) % 2 == 0
    if mask == 5:
        return (r * c) % 2 + (r * c) % 3 == 0
    if mask == 6:
        return ((r * c) % 2 + (r * c) % 3) % 2 == 0
    return ((r + c) % 2 + (r * c) % 3) % 2 == 0


def _write_format_info(modules: list[list[bool]], mask: int) -> None:
    size = len(modules)
    fmt = _format_bits(mask)

    coords1 = [
        (8, 0), (8, 1), (8, 2), (8, 3), (8, 4), (8, 5), (8, 7), (8, 8),
        (7, 8), (5, 8), (4, 8), (3, 8), (2, 8), (1, 8), (0, 8),
    ]
    coords2 = [
        (size - 1, 8), (size - 2, 8), (size - 3, 8), (size - 4, 8),
        (size - 5, 8), (size - 6, 8), (size - 7, 8),
        (8, size - 8), (8, size - 7), (8, size - 6), (8, size - 5),
        (8, size - 4), (8, size - 3), (8, size - 2), (8, size - 1),
    ]
    for idx in range(15):
        bit = bool((fmt >> (14 - idx)) & 1)
        r1, c1 = coords1[idx]
        r2, c2 = coords2[idx]
        modules[r1][c1] = bit
        modules[r2][c2] = bit


def _penalty_score(mat: list[list[bool]]) -> int:
    size = len(mat)
    penalty = 0

    for r in range(size):
        run_len = 1
        for c in range(1, size):
            if mat[r][c] == mat[r][c - 1]:
                run_len += 1
            else:
                if run_len >= 5:
                    penalty += 3 + (run_len - 5)
                run_len = 1
        if run_len >= 5:
            penalty += 3 + (run_len - 5)

    for c in range(size):
        run_len = 1
        for r in range(1, size):
            if mat[r][c] == mat[r - 1][c]:
                run_len += 1
            else:
                if run_len >= 5:
                    penalty += 3 + (run_len - 5)
                run_len = 1
        if run_len >= 5:
            penalty += 3 + (run_len - 5)

    for r in range(size - 1):
        for c in range(size - 1):
            v = mat[r][c]
            if v == mat[r][c + 1] == mat[r + 1][c] == mat[r + 1][c + 1]:
                penalty += 3

    p1 = [True, False, True, True, True, False, True, False, False, False, False]
    p2 = [False, False, False, False, True, False, True, True, True, False, True]
    for r in range(size):
        row = mat[r]
        for c in range(size - 10):
            seg = row[c : c + 11]
            if seg == p1 or seg == p2:
                penalty += 40
    for c in range(size):
        col_vals = [mat[r][c] for r in range(size)]
        for r in range(size - 10):
            seg = col_vals[r : r + 11]
            if seg == p1 or seg == p2:
                penalty += 40

    dark = sum(1 for row in mat for v in row if v)
    total = size * size
    diff_pct = abs((dark * 100 // total) - 50)
    penalty += (diff_pct // 5) * 10
    return penalty


def generate_qr_matrix(text: str) -> list[list[bool]]:
    payload = text.encode("utf-8")
    version = _select_version(len(payload))
    data_cw = _encode_data_codewords(payload, version)
    final_cw = _interleave_blocks(data_cw, version)

    base_modules, is_func = _build_base_matrix(version)
    _place_codewords(base_modules, is_func, final_cw)

    size = len(base_modules)
    best_mat: list[list[bool]] | None = None
    best_penalty = 10**9

    for mask in range(8):
        cand = [row[:] for row in base_modules]
        for r in range(size):
            for c in range(size):
                if not is_func[r][c] and _mask_condition(mask, r, c):
                    cand[r][c] = not cand[r][c]
        _write_format_info(cand, mask)
        score = _penalty_score(cand)
        if score < best_penalty:
            best_penalty = score
            best_mat = cand

    assert best_mat is not None
    return best_mat


def render_qr_svg(
    text: str,
    quiet_zone: int = 4,
    dark_color: str = "#0f172a",
    light_color: str = "#ffffff",
    size_px: int = 320,
    caption: str | None = None,
) -> str:
    mat = generate_qr_matrix(text)
    n = len(mat)
    vb = n + quiet_zone * 2
    rects = []
    for r in range(n):
        for c in range(n):
            if mat[r][c]:
                rects.append(
                    f'<rect x="{c + quiet_zone}" y="{r + quiet_zone}" width="1" height="1"/>'
                )

    extra_h = 34 if caption else 0
    svg_h = size_px + extra_h
    caption_el = ""
    if caption:
        safe_cap = (
            caption.replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
        )
        caption_el = (
            f'<text x="{size_px / 2}" y="{size_px + 20}" '
            f'text-anchor="middle" font-family="system-ui,-apple-system,sans-serif" '
            f'font-size="12" font-weight="600" fill="{dark_color}">{safe_cap}</text>'
        )

    safe_aria = text.replace('"', "&quot;")
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{size_px}" height="{svg_h}" '
        f'viewBox="0 0 {size_px} {svg_h}" role="img" aria-label="QR Code for {safe_aria}">'
        f'<rect width="{size_px}" height="{svg_h}" rx="16" fill="{light_color}"/>'
        f'<svg x="0" y="0" width="{size_px}" height="{size_px}" viewBox="0 0 {vb} {vb}" shape-rendering="crispEdges">'
        f'<rect width="{vb}" height="{vb}" fill="{light_color}"/>'
        f'<g fill="{dark_color}">{"".join(rects)}</g>'
        f"</svg>{caption_el}</svg>"
    )


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)


def render_qr_png_bytes(
    text: str, scale: int = 10, quiet_zone: int = 4
) -> bytes:
    mat = generate_qr_matrix(text)
    n = len(mat)
    total_mods = n + quiet_zone * 2
    img_size = total_mods * scale

    rows_raw = bytearray()
    white_row = bytes([255] * img_size)
    for _ in range(quiet_zone * scale):
        rows_raw.append(0)
        rows_raw.extend(white_row)

    pad_side = bytes([255] * (quiet_zone * scale))
    black_cell = bytes([15] * scale)
    white_cell = bytes([255] * scale)
    for r in range(n):
        line = bytearray(pad_side)
        for c in range(n):
            line.extend(black_cell if mat[r][c] else white_cell)
        line.extend(pad_side)
        line_bytes = bytes(line)
        for _ in range(scale):
            rows_raw.append(0)
            rows_raw.extend(line_bytes)

    for _ in range(quiet_zone * scale):
        rows_raw.append(0)
        rows_raw.extend(white_row)

    ihdr = struct.pack(">IIBBBBB", img_size, img_size, 8, 0, 0, 0, 0)
    idat = zlib.compress(bytes(rows_raw), level=9)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", idat)
        + _png_chunk(b"IEND", b"")
    )


def save_qr_files(
    text: str, out_base: Path, caption: str | None = None
) -> tuple[Path, Path]:
    out_base.parent.mkdir(parents=True, exist_ok=True)
    svg_path = out_base.with_suffix(".svg")
    png_path = out_base.with_suffix(".png")
    svg_path.write_text(render_qr_svg(text, caption=caption), encoding="utf-8")
    png_path.write_bytes(render_qr_png_bytes(text, scale=12, quiet_zone=4))
    return png_path, svg_path


def verify_qr_matrix_decode(mat: list[list[bool]]) -> str:
    """Self-test decoder: verifies format BCH + Reed-Solomon blocks and decodes UTF-8 payload."""
    size = len(mat)
    version = (size - 17) // 4
    if version not in EC_M_PARAMS:
        raise ValueError(f"Unexpected QR size {size}")

    coords1 = [
        (8, 0), (8, 1), (8, 2), (8, 3), (8, 4), (8, 5), (8, 7), (8, 8),
        (7, 8), (5, 8), (4, 8), (3, 8), (2, 8), (1, 8), (0, 8),
    ]
    fmt = 0
    for r, c in coords1:
        fmt = (fmt << 1) | (1 if mat[r][c] else 0)
    unmasked_fmt = fmt ^ 0x5412
    data5 = unmasked_fmt >> 10
    ec_bits = data5 >> 3
    mask = data5 & 0b111
    if ec_bits != 0b00 or _format_bits(mask) != fmt:
        raise ValueError("Format info BCH verification failed")

    _, is_func = _build_base_matrix(version)
    bits: list[int] = []
    upward = True
    col = size - 1
    while col > 0:
        if col == 6:
            col -= 1
        rows = range(size - 1, -1, -1) if upward else range(size)
        for r in rows:
            for c in (col, col - 1):
                if not is_func[r][c]:
                    v = mat[r][c]
                    if _mask_condition(mask, r, c):
                        v = not v
                    bits.append(1 if v else 0)
        upward = not upward
        col -= 2

    total_cw, ec_len, groups = EC_M_PARAMS[version]
    codewords = []
    for i in range(total_cw):
        val = 0
        for b in bits[i * 8 : (i + 1) * 8]:
            val = (val << 1) | b
        codewords.append(val)

    block_lens = [cw_len for cnt, cw_len in groups for _ in range(cnt)]
    data_blocks: list[list[int]] = [[] for _ in block_lens]
    ec_blocks: list[list[int]] = [[] for _ in block_lens]

    idx = 0
    for pos in range(max(block_lens)):
        for b_i, blen in enumerate(block_lens):
            if pos < blen:
                data_blocks[b_i].append(codewords[idx])
                idx += 1
    for _ in range(ec_len):
        for b_i in range(len(block_lens)):
            ec_blocks[b_i].append(codewords[idx])
            idx += 1

    for b_i in range(len(block_lens)):
        if rs_encode(data_blocks[b_i], ec_len) != ec_blocks[b_i]:
            raise ValueError(f"Reed-Solomon check failed on block {b_i}")

    flat_data = [b for blk in data_blocks for b in blk]
    data_bits = []
    for b in flat_data:
        for shift in range(7, -1, -1):
            data_bits.append((b >> shift) & 1)

    def read_int(start: int, length: int) -> int:
        val = 0
        for b in data_bits[start : start + length]:
            val = (val << 1) | b
        return val

    mode = read_int(0, 4)
    if mode != 0b0100:
        raise ValueError(f"Unexpected QR mode {mode}")
    count_bits = 8 if version <= 9 else 16
    byte_len = read_int(4, count_bits)
    pos = 4 + count_bits
    out_bytes = bytes(read_int(pos + i * 8, 8) for i in range(byte_len))
    return out_bytes.decode("utf-8")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Generate scannable PNG & SVG QR codes.")
    parser.add_argument("url", help="URL or text to encode")
    parser.add_argument("--out", default="qr-codes/app-qr", help="Output path without extension")
    parser.add_argument("--caption", default=None, help="Optional SVG caption")
    args = parser.parse_args()
    png_p, svg_p = save_qr_files(args.url, Path(args.out), caption=args.caption)
    print(f"Saved PNG: {png_p}")
    print(f"Saved SVG: {svg_p}")
