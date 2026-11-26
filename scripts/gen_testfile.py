#!/usr/bin/env python3
"""Deterministically generate data/testfile.bin: exactly 262144 bytes (256 KiB = 256 full packets).

Content: SHA-256 counter-mode stream seeded with a fixed string, so it is incompressible,
byte-for-byte reproducible, and every 1024-byte block differs from every other one
(a mis-sequenced packet always changes the received file's hash)."""
import hashlib
import sys

SIZE = 262144
SEED = b"BLG337E-project1-testfile-v1"

def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "data/testfile.bin"
    buf = bytearray()
    i = 0
    while len(buf) < SIZE:
        buf += hashlib.sha256(SEED + i.to_bytes(8, "big")).digest()
        i += 1
    with open(out, "wb") as f:
        f.write(bytes(buf[:SIZE]))
    print(f"{out}: {SIZE} bytes, sha256={hashlib.sha256(bytes(buf[:SIZE])).hexdigest()}")

if __name__ == "__main__":
    main()
