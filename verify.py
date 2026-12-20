"""ES07E91 R1 offline checks for Python 3.10+. Invoked by build.py.
Checks the identity and integrity of two in-memory images and
compares the simulated profile bytes. Uses no external libraries.

The emulated path assumes one display region, a fixed input state, no
unmodeled peripheral effects, and the instruction semantics inferred from
the stock program. Stops before the peripheral. Cannot establish bootability,
panel safety, heat, current, luminance or actual USB update compatibility.
"""

import hashlib
from functools import lru_cache
from itertools import product


def require(test, message):
    if not test:
        raise ValueError(message)


# Partial MIPS16-style decoder for this path only.
# Modeled calls on this path have no delay slots. The tuple carries
# the next offset, operation, and up to three operands.
data = b""
trial = b""


def h(i):
    return int.from_bytes(data[i : i + 2], "little")


def sx(n, width):
    return (n ^ 1 << width - 1) - (1 << width - 1)


def jal_t(w, n):
    return (((w & 31) << 21 | (w & 992) << 11 | n) << 2) - 100663296


def im(e, w):
    return (e & 31) << 11 | e & 2016 | w & 31


@lru_cache(None)
def decode(i):
    a = h(i)
    ext = a >> 11 == 30
    w = h(i + 2) if ext else a
    j = i + (4 if ext else 2)
    op = w >> 11
    x = w >> 8 & 7
    y = w >> 5 & 7
    z = w >> 2 & 7
    m = im(a, w) if ext else w & 255
    s = sx(m, 16 if ext else 8)
    if op == 3:
        return (i + 4, "jalx" if w & 1024 else "jal", jal_t(w, h(i + 2)), None, None)
    if op == 13:
        if ext and y == 1:
            return (j, "lui", x, m << 16, None)
        if ext and y > 1:
            return (j, "li?", x, m, y)
        return (j, "li", x, m, None)
    if op == 9:
        return (j, "add", x, x, s)
    if op == 8:
        return (
            j,
            "add",
            y,
            x,
            sx((a & 15) << 11 | a & 2032 | w & 15, 15) if ext else sx(w & 15, 4),
        )
    if op in (0, 1, 18, 22, 26):
        return (
            j,
            {0: "add", 1: "add", 18: "lw", 22: "lw", 26: "sw"}[op],
            x,
            "sp" if op in (0, 18, 26) else "pc",
            s if ext else m * 4,
        )
    if op in (16, 17, 19, 20, 21, 24, 25, 27):
        return (
            j,
            {
                16: "lb",
                17: "lh",
                19: "lw",
                20: "lbu",
                21: "lhu",
                24: "sb",
                25: "sh",
                27: "sw",
            }[op],
            y,
            x,
            s if ext else (w & 31) * (1, 2, 1, 4)[op & 3],
        )
    if op == 28:
        return (j, "sub" if w & 2 else "add3", z, x, y)
    if op == 6:
        return (
            j,
            ("sll", "sh?", "srl", "sra")[w & 3],
            x,
            y,
            a >> 6 & 31 if ext else z or 8,
        )
    if op == 14:
        return (j, "cmpi", x, m, None)
    if op in (10, 11):
        return (j, ("slti", "sltiu")[op - 10], x, s if ext else m, None)
    if op == 2:
        return (j, "b", j + 2 * (s if ext else sx(w & 2047, 11)), None, None)
    if op in (4, 5) or (op == 12 and x in (0, 1)):
        return (
            j,
            "bnz" if (w & 256 if op == 12 else op == 5) else "bz",
            x if op != 12 else "T",
            j + 2 * s,
            None,
        )
    if op == 12:
        if x == 2:
            return (j, "sw", "ra", "sp", s if ext else m * 4)
        if x == 3:
            return (j, "add", "sp", "sp", s if ext else s * 8)
        if x == 7:
            return (j, "mov", y, reg(w & 31), None)
        if x == 5:
            return (j, "mov", reg(w >> 5 & 7 | w & 24), w & 7, None)
    if op == 29:
        k = w & 31
        if k == 0:
            return (
                j,
                ("jalr" if y & 2 else "jr") + ("c" if y & 4 else ""),
                "ra" if y & 1 else x,
                None,
                None,
            )
        if k == 17:
            return (
                j,
                ("zeb", "zeh", "zew", "?", "seb", "seh", "sew", "?")[y],
                x,
                None,
                None,
            )
        if k in (16, 18):
            return (j, "mfhi" if k == 16 else "mflo", x, None, None)
        return (
            j,
            "_ _ slt sltu sllv _ srlv srav _ _ cmp neg and or xor not _ _ _ _ _ _ _ _ mult multu div divu _ _ _ _".split()[
                k
            ],
            x,
            y,
            None,
        )
    return (j, "?", w, None, None)


def reg(x):
    return {0: "zero", 16: 0, 17: 1, 29: "sp", 31: "ra", 24: "T"}.get(
        x, x if 2 <= x < 8 else f"r{x}"
    )


MASK = 0xFFFFFFFF
FLASH = 0x86000000
RAM = 0xA0100000
STACK = 0x10000
EXIT = 0xDEADBEEF


def replay(mode, brightness, limited, hdr, bank=0, menu=True, direct=None, extra=0):
    """Direct test starts at the builder. Otherwise use the menu adjustment path."""
    r = {
        "sp": STACK,
        "ra": EXIT,
        "zero": 0,
        0: 0x51515151,
        1: 0x14141414,
        4: brightness,
    }
    mem = {}
    calls = []
    profiles = []
    scalar = []
    writes = []
    visits = 0
    block = 0

    def put(a, val, n=1):
        require(
            (STACK - 1024 <= a < STACK + 64) or (RAM <= a < RAM + 0x4000),
            f"Unexpected simulated memory access {a:#x}",
        )
        for k in range(n):
            mem[a + k] = (val >> (8 * k)) & 255

    def get(a, n=1):
        if FLASH <= a and a + n <= FLASH + len(data):
            return int.from_bytes(data[a - FLASH : a - FLASH + n], "little")
        return sum(mem[a + k] << (8 * k) for k in range(n))

    put(RAM + 0x3651, 0)
    put(RAM + 0x2098, 0)
    put(RAM + 0x2B24, 0x6E if menu else 0, 2)
    put(RAM + 0x2BB9, 0)
    put(RAM + 0x2B6B, 0)
    put(RAM + 0x2B40 + 0x20, 0)
    put(RAM + 0x20CC + 0x24, 3)
    put(RAM + 0x2B7A, bank)
    for offset in range(4):
        put(RAM + 0x2B40 + offset, 100 - brightness if brightness <= 100 else 0)
    put(RAM + 0x2B40 + (0 if hdr else 2) + (0 if bank == 1 else 1), brightness)
    put(RAM + 0x2B93, (mode << (5 if hdr else 3)) | extra)
    put(RAM + 0x2B9B, int(limited))
    # Region and preset calls are fixed. The display predicate returns hdr.
    stubs = {0xBF28C, 0xBF39C, 0x2B7C4, 0xC3910}
    if not menu:
        stubs.update({0xC77A4, 0xC8028, 0xC76D8})
    functions = {0xBF0D8, 0x1CAA8, 0x1BE80, 0x24CE0, 0xC821C, 0xC7B04, 0xC75A8}
    pc, boundary = 0xBF0D8, 0xC7574
    if direct is not None:
        r[4] = direct
        pc = 0xC821C
    for count in range(1200):
        if pc == EXIT:
            break
        if pc == boundary:
            # Inspect the prepared arguments and return without peripheral I/O.
            values = tuple(get(r[6] + k) for k in range(r[5]))
            if r[4] == 3:
                profiles.append(values)
            elif r[4] == 0x16:
                scalar.extend(values)
            else:
                raise ValueError("Unrecognized output type")
            r[2] = 1
            pc = r["ra"]
            continue
        nxt, op, x, y, z = decode(pc)

        if pc == 0xC83AC:
            require(r[0] == RAM + 0x3050 and r[6] == RAM + 0x2B40, "Wrong buffer")
            require(r[4] == (96 if hdr else 16), "Unexpected discriminator")
            block += 1
        if pc == 0xC83C8 and data is trial:
            visits += 1
        if op in ("lui", "li"):
            r[x] = y
        elif op == "mov":
            if x != "zero":
                r[x] = r[y]
        elif op == "add":
            r[x] = (r[y] + z) & MASK
        elif op == "add3":
            r[x] = (r[y] + r[z]) & MASK
        elif op == "sub":
            r[x] = (r[y] - r[z]) & MASK
        elif op == "neg":
            r[x] = (-r[y]) & MASK
        elif op == "and":
            r[x] &= r[y]
        elif op == "or":
            r[x] |= r[y]
        elif op == "xor":
            r[x] ^= r[y]
        elif op == "sll":
            r[x] = (r[y] << z) & MASK
        elif op == "srl":
            r[x] = r[y] >> z
        elif op == "mult":
            r["lo"] = (r[x] * r[y]) & MASK
        elif op == "div":
            a, d = sx(r[x], 32), sx(r[y], 32)
            q = abs(a) // abs(d)
            r["lo"] = (-q if (a < 0) != (d < 0) else q) & MASK
        elif op == "mflo":
            r[x] = r["lo"]
        elif op in ("lw", "lbu", "lhu"):
            r[x] = get(r[y] + z, dict(lw=4, lbu=1, lhu=2)[op])
        elif op in ("sw", "sb", "sh"):
            if 0xC83AC <= pc < 0xC8410 and data is trial:
                writes.append((op, r[y] + z - r["sp"] if y == "sp" else r[y] + z))
            put(r[y] + z, r[x], dict(sw=4, sb=1, sh=2)[op])
        elif op == "sltiu":
            r["T"] = int(r[x] < (y & MASK))
        elif op == "cmpi":
            r["T"] = r[x] ^ y
        elif op in ("bz", "bnz"):
            if (r[x] == 0) == (op == "bz"):
                nxt = y
        elif op == "b":
            nxt = x
        elif op == "jal":
            calls.append(x)
            r["ra"] = nxt
            if x in stubs:
                r[2] = int(hdr) if x == 0xC3910 else 0
            else:
                require(x in functions or x == boundary, f"Unexpected call to {x:#x}")
                if x == 0xC821C:
                    require(r[4] == 9, "Unexpected profile")
                nxt = x
        elif op == "jr":
            val = r[x]
            if val == EXIT:
                nxt = EXIT
            elif FLASH <= val < FLASH + len(data):
                nxt = (val - FLASH) & ~1
            else:
                nxt = val
        else:
            raise ValueError(f"Unhandled operation {op} at {pc:x}")
        pc = nxt
    else:
        raise ValueError("Simulation step limit reached")

    n = 1 if menu or direct is not None else 2
    if direct is None:
        require(scalar == [255], "Unexpected slider scalar")
    else:
        require(not scalar, "Unexpected scalar on direct path")
    require(
        r["sp"] == STACK and r[0] == 0x51515151 and r[1] == 0x14141414,
        "Caller context changed",
    )
    require(
        len(profiles) == n and len(set(profiles)) == 1, "Missing or varying profile"
    )
    expected_standard = (direct in (None, 9)) and (mode == 0 or (mode == 3 and not hdr))
    require(block == n * int(expected_standard), "Standard reachability")
    wanted = (
        data is trial
        and direct in (None, 9)
        and not hdr
        and mode == 0
        and not limited
        and brightness <= 100
    )
    require(visits == n * int(wanted), "Unexpected trial selection")
    if data is trial:
        allowed = [("sw", 16), ("sw", 20)] + [
            ("sb", RAM + 0x3050 + k) for k in range(8)
        ]
        require(writes == allowed * block, "Unexpected arithmetic write")
    return profiles[0], tuple(calls), tuple(scalar)


def reference(mode, b, limited=False):
    """Independent transcription of the two profile calculations."""
    value = b // 2 if limited else b
    if mode == 0:
        return tuple(
            2 + value * k // 100 for k in (220, 182, 177, 134, 116, 107, 100, 100)
        )
    if mode == 1:
        cap = 139 - int((100 - b) * 89 / 99)
        return tuple(min(cap, x) for x in (139, 130, 121, 112, 103, 94)) + (50, 50)
    return (2 + value * 85 // 100,) * 6 + (2 + value * 83 // 100,) * 2


ORIGINAL = "c54e56344cf286648603514900ec63fdddad20409a931e5886f09e5b67fdcb5f"
CANDIDATE = "91ce0bf1e92aa845efbb96db2d9d5b045a42b5885c8ed41eb209166591bb7872"
TARGET = (255, 235, 228, 174, 151, 139, 130, 130)


def validate_image(image, expected, label):
    require(
        len(image) == 0x190000 and hashlib.sha256(image).hexdigest() == expected,
        "Image hash mismatch for " + label,
    )
    # Independent bitwise CRC-8 of the 25 banks, final slot treated as erased.
    acc = 0
    for b in image[:-1] + bytes([255]):
        acc ^= b
        for k in range(8):
            acc = ((acc * 2) & 255) ^ (7 if acc >= 128 else 0)
    require(acc == image[-1], "Check byte mismatch")
    print(f"{label}  {expected}  CRC-8 {acc:02X}")
    return image


def cases():
    for hdr, mode, cap, b, bank, menu in product(
        range(2), range(4), range(2), range(101), range(2), range(2)
    ):
        # Populate unrelated mode bits in the second bank.
        other = (0x9F if hdr else 0xE7) if bank else 0
        yield (mode, b, cap, hdr, bank, menu, None, other)
    for profile, hdr, cap, b in product(
        range(13), range(2), range(2), [0, 1, 49, 50, 99, 100]
    ):
        yield (0, b, cap, hdr, 0, True, profile, 0)
    for b, hdr, cap in product(range(101, 256), range(2), range(2)):
        yield (0, b, cap, hdr, 0, True, 9, 0)


def run(base, candidate):
    """Check both images before emulating any instruction."""
    global data, trial
    validate_image(base, ORIGINAL, "Stock")
    trial = validate_image(candidate, CANDIDATE, "R1")
    diffs = [i for i in range(len(base)) if base[i] != trial[i]]
    require(
        len(diffs) == 94
        and diffs[-1] == len(base) - 1
        and all(0xC83AC <= i < 0xC8410 for i in diffs[:-1]),
        "Unexpected differences",
    )
    tests = list(cases())
    data = base
    decode.cache_clear()
    results = [replay(*c) for c in tests]
    data = trial
    decode.cache_clear()
    selected = 0
    changed = 0
    for test, (before, calls, scalar) in zip(tests, results):
        mode, b, cap, hdr, bank, menu, profile, extra = test
        after, new_calls, new_scalar = replay(*test)
        require(
            (calls, scalar) == (new_calls, new_scalar),
            f"Changed calls or scalar {test}",
        )
        expected = before
        if profile in (None, 9) and not hdr and mode < 3 and b <= 100:
            require(before == reference(mode, b, cap), f"Stock mismatch {test}")
            if mode == 0 and not cap:
                selected += 1
                expected = tuple((p * b + 2 * (100 - b)) // 100 for p in TARGET)
        changed += int(before != after)
        require(
            after == expected, f"Unexpected result on {test}: {after} vs {expected}"
        )
    require(
        (len(tests), selected, changed) == (7396, 410, 405),
        "Incomplete regression suite",
    )
    print(
        f"PASS. {len(tests):,} paired offline comparisons, {selected} use the experimental curve."
    )
    print(
        "Trial at 100 in SDR Standard with Limit brightness off",
        replay(0, 100, 0, 0)[0],
    )
    print(
        "Offline simulation only. Panel output, safety and recovery remain unverified."
    )
