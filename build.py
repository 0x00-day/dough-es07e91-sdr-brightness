"""Reproduce the experimental ES07E91 R1 SDR patch offline. No monitor connection."""

import argparse
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from struct import pack
from zipfile import BadZipFile, ZipFile

import verify

ZIP_SHA = "1e51bd2ade0f3e6ae800f52de3d63710cfbf1f31e1e7cd7ead402c7ba8560e58"
MEMBER = "dough_es07e91_v1.0.19_USB-update.bin"
SIZE = 0x190000
START, END = 0xC83AC, 0xC8410


def check(condition, message):
    if not condition:
        raise ValueError(message)


def read_stock(path):
    """Accept only the known vendor archive or its exact original BIN."""
    check(
        path.is_file() and path.stat().st_size <= 2 * SIZE,
        "Expected the original ES07E91 1.0.19 ZIP or BIN",
    )
    original = path.read_bytes()
    if sha256(original).hexdigest() == ZIP_SHA:
        with ZipFile(BytesIO(original)) as archive:
            original = archive.read(MEMBER)
    check(
        len(original) == SIZE and sha256(original).hexdigest() == verify.ORIGINAL,
        "Unrecognized firmware. Only the original ES07E91 1.0.19 ZIP or BIN is supported.",
    )
    return original


def trailer(image):
    """CRC-8 over the fixed image with the last byte treated as erased."""
    table = []
    for n in range(256):
        for _ in range(8):
            n = (n << 1) ^ (0x107 if n & 128 else 0)
        table.append(n)
    state = 0
    for b in image[:-1]:
        state = table[state ^ b]
    return table[state ^ 0xFF]


def code():
    # Compact the stock eight-point calculation into a fixed-count loop.
    # Use only the existing frame and the existing destination. No calls.
    words, fixes = [], []
    labels = {"out": 0xC847E}

    def pc():
        return START + 2 * len(words)

    def label(name):
        labels[name] = pc()

    def emit(*w):
        words.extend(w)

    def jump(op, target):
        fixes.append((len(words), op, target))
        emit(op)

    def ext(op, k):
        k &= 65535
        emit(0xF000 | (k >> 11) | (k & 0x7E0), op | (k & 31))

    def constant(r, values):
        n = int.from_bytes(bytes(values), "little")
        # Signed low half in extended ADDIU, so fold a carry into LUI.
        ext(0x6820 | (r << 8), (n + 0x8000) >> 16)
        ext(0x4800 | (r << 8), n)

    # Entry at the original fall-through of profile 9 Standard.
    # 0xc8488 leaves a0=16 on the SDR path, vs 96 at 0xc839c for HDR.
    emit(0x7410)  # cmpi a0,16
    jump(0x6100, "stock")  # bnez T
    emit(0xF040, 0xA65B, 0x6B01, 0xEA6C)  # lbu v0,91(a2) / li v1,1 / and v0,v1
    jump(0x2A00, "stock")  # Limit brightness enabled
    emit(0xF040, 0xA653, 0x6B18, 0xEA6C)  # lbu v0,83(a2) / mask SDR mode
    jump(0x2A00, "stock")  # reserved or non-Standard
    emit(0x5965)  # sltiu s1,101
    jump(0x6000, "stock")  # out-of-range
    label("trial")
    constant(2, [253, 233, 226, 172])
    constant(3, [149, 137, 128, 128])
    jump(0x1000, "calc")
    label("stock")
    constant(2, [220, 182, 177, 134])
    constant(3, [116, 107, 100, 100])
    label("calc")
    emit(0xD204, 0xD305)  # existing scratch slots sp+16..23
    emit(0x0404, 0x67B0)  # a0=sp+16 / a1=s0
    emit(0x6E08, 0x6A64, 0x6500)  # a2=8 / v0=100 / nop
    label("loop")
    emit(0xA460, 0x4C01)  # lbu v1,0(a0) / increment source
    emit(0xE978, 0x4EFF)  # mult s1,v1 / decrement counter
    emit(0xEB12, 0xEB5A, 0xEB12, 0x4B02)  # mflo v1 / div v1,v0 / mflo v1 / add 2
    emit(0xC560, 0x4D01)  # sb v1,0(a1) / increment destination
    jump(0x2E00, "loop")  # bnez a2
    jump(0x1000, "out")  # original submission of 8-byte profile
    check(pc() == END, f"Incorrect length {pc() - START}")
    for index, op, target in fixes:
        delta = labels[target] - (START + 2 * index + 2)
        bits = 11 if op == 0x1000 else 8
        check(delta % 2 == 0 and -(1 << bits) <= delta < (1 << bits), "Bad branch")
        words[index] = op | (delta // 2 & ((1 << bits) - 1))
    return pack("<50H", *words)


def build(stock):
    check(
        len(stock) == SIZE and sha256(stock).hexdigest() == verify.ORIGINAL,
        "Wrong source image",
    )
    check(stock[-1] == trailer(stock), "Unexpected source checksum")
    result = bytearray(stock)
    result[START:END] = code()
    result[-1] = trailer(result)
    check(sha256(result).hexdigest() == verify.CANDIDATE, "Build differs from R1")
    return bytes(result)


def main():
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog="By default the build stays in memory. No firmware file is written.",
    )
    parser.add_argument(
        "stock", type=Path, help="Original Dough 1.0.19 ZIP or extracted BIN"
    )
    action = parser.add_mutually_exclusive_group()
    action.add_argument(
        "--output", type=Path, help="Write a new R1 file after verification"
    )
    action.add_argument(
        "--compare", type=Path, help="Compare an existing R1 file byte for byte"
    )
    args = parser.parse_args()
    print("EXPERIMENTAL / ES07E91 only. A failed flash may leave the display unusable.")
    try:
        stock = read_stock(args.stock)
        result = build(stock)
        if args.compare:
            check(
                args.compare.is_file()
                and args.compare.stat().st_size == SIZE
                and args.compare.read_bytes() == result,
                "Comparison file does not match R1",
            )
            print("Comparison file is byte-identical to R1.")
        verify.run(stock, result)
        if args.output:
            with args.output.open("xb") as output:
                output.write(result)
            check(
                args.output.read_bytes() == result,
                "Output readback failed. Discard the file.",
            )
            print(f"Wrote {args.output} ({len(result):,} bytes). No device access.")
    except FileExistsError:
        parser.exit(
            1, "Refusing to overwrite an existing file. Choose a new output path.\n"
        )
    except (OSError, ValueError, BadZipFile) as error:
        parser.exit(
            1, f"Stopped. {str(error).rstrip('.')}. Do not use any partial output.\n"
        )


if __name__ == "__main__":
    main()
