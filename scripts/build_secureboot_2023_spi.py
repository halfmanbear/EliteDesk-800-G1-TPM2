#!/usr/bin/env python3
"""Build an experimental L01 TPM2 SPI image with Microsoft 2023 trust anchors.

This encodes observed board-specific variable records. It cannot validate how
L01 firmware behaves at boot; the output is deliberately named TEST_ONLY.
"""

from __future__ import annotations

import hashlib
import struct
import uuid
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "build/l01-tpm2.bin"
OUT = ROOT / "build/l01-tpm2-secureboot-2023-TEST_ONLY.bin"
STORE_START = 0x580000
STORE_END = 0x5E0000
EXPECTED_BASE_SHA256 = "a6e51014a2068a925ead47344733f4d394ff5f216eadd18aeae6437fde07f0fc"
X509_ESL_GUID = uuid.UUID("a5c059a1-94e4-4aa7-87b5-ab155c2bf072")
PKCS7_GUID = uuid.UUID("4aafd29d-68df-49ee-8aa9-347d375665a7")
GLOBAL_GUID_INDEX = 0xFE
IMAGE_SECURITY_GUID_INDEX = 0xFA
EXPECTED_UPDATE_SHA256 = {
    "KEKUpdate_HP_PK3.bin": "a57838a4f901e05dbe386c65815e18115a6495b0c1f56960260a3fca1a6f0eed",
    "DBUpdate2024.bin": "ddade5c1354808438e33a565190f4d70ac71a933b15f8cdbec0f04c54f39e23f",
    "DBUpdate3P2023.bin": "7a8fdc1e88638f4299221ca559e4e11c9d960a5b3ae47c92ca4fb11df96fd3ae",
    "DBUpdateOROM2023.bin": "73c1c7a90e321ffd3aff105d903d991ee344b353b945c7b5f9093014afc88ad2",
}


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def records(image: bytes):
    pos = STORE_START
    while pos + 7 <= STORE_END and image[pos] != 0xFF:
        size = int.from_bytes(image[pos : pos + 3], "little")
        if size < 7 or pos + size > STORE_END:
            raise ValueError(f"invalid record length at {pos:#x}: {size}")
        raw = image[pos : pos + size]
        if sum(raw[4:]) & 0xFF:
            raise ValueError(f"bad record checksum at {pos:#x}")
        yield pos, raw
        pos += size
    if any(byte != 0xFF for byte in image[pos:STORE_END]):
        raise ValueError(f"non-erased data after final record at {pos:#x}")


def find_key_record(image: bytes, name: str, guid_index: int, live_esl: bytes):
    matches = []
    name_bytes = name.encode("ascii") + b"\x00"
    for pos, raw in records(image):
        if raw[5] != guid_index or raw[6] != 0x0F:
            continue
        if not raw[7:].startswith(name_bytes):
            continue
        matches.append((pos, raw))
    active = [(pos, raw) for pos, raw in matches if raw[3] & 1]
    if len(active) != 1:
        raise ValueError(f"expected one active {name} record, found {len(active)}")
    pos, raw = active[0]
    prefix = raw[: 7 + len(name_bytes)]
    if raw[len(prefix) :] != live_esl:
        raise ValueError(f"{name} export differs from the SPI image at {pos:#x}")
    return pos, raw, prefix


def validate_esl(data: bytes) -> None:
    pos = 0
    while pos < len(data):
        if pos + 28 > len(data):
            raise ValueError("truncated EFI_SIGNATURE_LIST")
        guid = uuid.UUID(bytes_le=data[pos : pos + 16])
        size, header_size, signature_size = struct.unpack_from("<III", data, pos + 16)
        if guid != X509_ESL_GUID or signature_size < 17:
            raise ValueError("expected X.509 EFI_SIGNATURE_LIST")
        if size < 28 + header_size + signature_size or pos + size > len(data):
            raise ValueError("invalid EFI_SIGNATURE_LIST length")
        if (size - 28 - header_size) % signature_size:
            raise ValueError("partial EFI_SIGNATURE_DATA")
        pos += size
    if pos != len(data):
        raise ValueError("ESL framing error")


def signed_update_payload(path: Path) -> bytes:
    data = path.read_bytes()
    if sha256(data) != EXPECTED_UPDATE_SHA256[path.name]:
        raise ValueError(f"unexpected signed update hash: {path}")
    if len(data) < 40:
        raise ValueError(f"short signed update: {path}")
    cert_len, revision, cert_type = struct.unpack_from("<IHH", data, 16)
    cert_guid = uuid.UUID(bytes_le=data[24:40])
    if revision != 0x0200 or cert_type != 0x0EF1 or cert_guid != PKCS7_GUID:
        raise ValueError(f"unexpected authentication header: {path}")
    payload_start = 16 + cert_len
    if payload_start >= len(data):
        raise ValueError(f"missing signed update payload: {path}")
    payload = data[payload_start:]
    validate_esl(payload)
    return payload


def make_record(prefix: bytes, value: bytes) -> bytes:
    size = len(prefix) + len(value)
    if size >= 1 << 24:
        raise ValueError("record exceeds 24-bit length")
    raw = bytearray(prefix + value)
    raw[:3] = size.to_bytes(3, "little")
    raw[4] = -sum(raw[5:]) & 0xFF
    if sum(raw[4:]) & 0xFF:
        raise AssertionError("record checksum")
    return bytes(raw)


def main() -> None:
    base = BASE.read_bytes()
    if len(base) != 0x1000000 or sha256(base) != EXPECTED_BASE_SHA256:
        raise ValueError("unexpected base image; refusing to patch")
    record_list = list(records(base))
    if len(record_list) != 481 or record_list[-1][0] + len(record_list[-1][1]) != 0x5BE9D8:
        raise ValueError("original variable store changed")

    updates = ROOT / "build/secureboot-2023"
    plan = [
        ("KEK", GLOBAL_GUID_INDEX, ["KEKUpdate_HP_PK3.bin"]),
        ("db", IMAGE_SECURITY_GUID_INDEX, [
            "DBUpdate2024.bin",
            "DBUpdate3P2023.bin",
            "DBUpdateOROM2023.bin",
        ]),
    ]
    result = bytearray(base)
    cursor = 0x5BE9D8
    for name, guid_index, filenames in plan:
        live_esl = (ROOT / f"{name}.esl").read_bytes()
        validate_esl(live_esl)
        old_pos, old_raw, prefix = find_key_record(base, name, guid_index, live_esl)
        extra = b"".join(signed_update_payload(updates / filename) for filename in filenames)
        new = make_record(prefix, live_esl + extra)
        if not old_raw[3] & 1 or not new[3] & 1:
            raise AssertionError("active state bit")
        if cursor + len(new) > STORE_END:
            raise ValueError("not enough erased variable space")
        if any(byte != 0xFF for byte in result[cursor : cursor + len(new)]):
            raise ValueError("new record would overwrite data")
        result[old_pos + 3] &= 0xFE
        result[cursor : cursor + len(new)] = new
        print(f"{name}: retired {old_pos:#x}, appended {cursor:#x}, {len(extra)} new bytes")
        cursor += len(new)

    candidate = bytes(result)
    list(records(candidate))
    for name, guid_index, filenames in plan:
        active = []
        for pos, raw in records(candidate):
            if raw[5] == guid_index and raw[6] == 0x0F and raw[7:].startswith(name.encode() + b"\x00") and raw[3] & 1:
                active.append((pos, raw))
        if len(active) != 1:
            raise AssertionError(f"active {name} count is {len(active)}")
        for filename in filenames:
            payload = signed_update_payload(updates / filename)
            if payload not in active[0][1]:
                raise AssertionError(f"missing {filename}")
    if candidate[:STORE_START] != base[:STORE_START] or candidate[STORE_END:] != base[STORE_END:]:
        raise AssertionError("changes outside variable store")
    OUT.write_bytes(candidate)
    print(f"output: {OUT}")
    print(f"sha256: {sha256(candidate)}")
    print("TEST ONLY: static checks do not establish firmware behavior or bootability")


if __name__ == "__main__":
    main()
