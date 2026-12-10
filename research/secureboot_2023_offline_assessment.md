# Secure Boot 2023 offline assessment for L01 v02.78

Status: **experimental image built; no board test yet**. This assessment uses
the original 16 MiB SPI dump and the reconstructed TPM2 image. It does **not**
use a current SPI read. The working board's ME, NVRAM and other state may
therefore differ. The user reported the TPM2 BIOS working, BitLocker fully
decrypted, Secure Boot off, and an external SPI programmer available for
recovery.

The reported F10 options are `Clear Secure Boot keys` (`Don't Clear` or
`Clear`) and `Key Ownership` (`HP Keys` or `Custom`). HP's desktop guidance
says switching to Custom clears the Secure Boot key databases. The SPI image
experiment does not require that F10 change; it should be kept separate from
testing the image.

## Inputs

| Input | SHA-256 | Observation |
| --- | --- | --- |
| Original dump, first 16 MiB | `dc713333d6516afb870ec0013a68fb527652ab8d7c0c272dae83063173609834` | Board-specific SPI image; original file also has an 80-byte programmer footer. |
| `build/l01-tpm2.bin` | `a6e51014a2068a925ead47344733f4d394ff5f216eadd18aeae6437fde07f0fc` | Rebuilt TPM2 image; retains the original variable store. |
| Live Windows exports | `PK.esl`, `KEK.esl`, `db.esl`, `dbx.esl` | Used only for comparison, not as a full current SPI image. |

The full `dump_1_MX25L12873F@WSON8.BIN` is 16,777,296 bytes and has SHA-256
`cf5aed0a537d09b92708536531dc7a3ddaad43fd6df07e560786d883d5cb4b31`.
Its extra 80-byte `-Configuration-` programmer footer must not be flashed.
The official HP SoftPaq `sp103785.exe` has SHA-256
`bb6b711aa093f3c97525bedeb64df81ecc558b3a07cb946db9febf2eb8875619`;
its extracted `vendor-cache/L01_0278.BIN` has SHA-256
`c13e4495042f0bda3deadf4d110bf241cdeb6679153cde001b24e7e337b4e2c1`.
The vendor image is a reference, not a substitute for board-specific SPI
contents. The TPM2 image was rebuilt with
`./build-tpm2-linux-macos.sh build --base backups/read-1.bin`; host checks
passed, but this particular file has not been newly tested on the board.

| Live export | Bytes | SHA-256 |
| --- | ---: | --- |
| `PK.esl` | 1,463 | `c0ac059c708dc3f02b78a418d04299bf35a8e76064e49eaf5be7731e78039592` |
| `KEK.esl` | 3,027 | `3bfd0f440f87dc6f5d5e25976ca07fa1c563ac5438cdfc79cecd7f9a161b66e3` |
| `db.esl` | 4,600 | `f2b51031a1b1e4fc190e0759e27475745f3f7b694ee78340689feda29cc7ad2d` |
| `dbx.esl` | 728 | `d4051e1cf6524755545fb935dbae445822b5ff8beb3631e7951d9ceb8ec92e65` |

The original SPI dump's BIOS region starts at `0x580000`. UEFIExtract reports
`0x580000`–`0x5dffff` as **non-empty padding**, not as a recognized NVAR or VSS
variable store. The first firmware volume begins at `0x5e0000`. A separate
`NVRAM external defaults` firmware file exists at `0x5fefa8`; its parsed
defaults include setup variables, but no Secure Boot key database.

## What the raw records show

Starting at `0x580000`, 481 packed records can be stepped by interpreting
the first three bytes of each record as a little-endian record length. The
used sequence ends at `0x5be9d8`; the rest of this 384 KiB area is `0xff`.
All 481 original records satisfy an 8-bit zero sum from record byte 4 to the
end. Record byte 4 changes when the body changes and is the apparent checksum.

For indexed, ASCII-named entries, record byte 5 is a GUID table index,
byte 6 is a variable attribute byte, and the NUL-terminated name begins at
byte 7. `PK` and `KEK` use GUID index `0xfe`; `db` and `dbx` use `0xfa`.
Their attribute byte is `0x0f`. This interpretation is supported by matching
entire exported ESL values at the end of the three positive-trust records.

For every repeated indexed ASCII variable examined, old copies have status
byte 3 bit 0 clear, and the last copy has it set. The final `dbx` copy changes
only that bit relative to an earlier byte-identical copy. This strongly
supports bit 0 as the active-record marker. It remains an inference from the
dump; no L01 source or live firmware trace has confirmed the selection logic.
Examples in the original dump include `Setup` (13 older copies and one final
copy), `MonotonicCounter` (35 older and one final), and `dbx` (seven older
and one final). Other record variants have different body layouts and are
preserved verbatim.

| Variable | Record offset | Record bytes | Live ESL within record |
| --- | ---: | ---: | ---: |
| `db` | `0x581c91` | 4,610 | Entire 4,600-byte export at record offset 10 |
| `KEK` | `0x582ecb` | 3,038 | Entire 3,027-byte export at record offset 11 |
| `PK` | `0x583ae1` | 1,473 | Entire 1,463-byte export at record offset 10 |

The `dbx` name appears in several later records, including identical payloads
with different record status bytes. The live `dbx.esl` export is only a
substring of those larger records, so it must not be used as a full
replacement image for that variable.

For the three positive-trust variables, the exported live ESLs match bytes in
the original dump exactly. The installed certificates are the HP PK, Microsoft
KEK CA 2011 and HP KEK, and the 2011 Microsoft boot CAs plus HP's DB key.
The 2023 certificates are absent from these exports.

The certificates identified in those exports have these SHA-1 fingerprints
(used here solely as identifiers):

| Variable | Certificate | SHA-1 |
| --- | --- | --- |
| PK | HP platform key | `bba4b07810638f77e1a86200e36ec1619df14e81` |
| KEK | Microsoft KEK CA 2011 | `31590bfd89c9d74ed087dfac66334b3931254b30` |
| KEK | HP KEK | `419f5a190f7e6adb853b9f24183b8059c2f0dcf6` |
| db | Microsoft UEFI CA 2011 | `46def63b5ce61cf8ba0de2e6639c1019d0ed14f3` |
| db | Windows Production PCA 2011 | `580a6f4cc4e4b669b9ebdc1b2b3e087b80d0678d` |
| db | HP DB key | `69525b095f85f4c1fb77e69af66352d1dc191101` |

The live HP PK matches the HP PK3 certificate used to sign Microsoft's
HP-specific KEK update. The `dbx.esl` export contains 14 SHA-256 revocation
entries in two signature lists. Its 728 bytes are only a substring of the
original dump's later, much larger `dbx` records. The reason for this
difference is unverified; the current SPI state may differ or the export may
not represent the whole stored record. The candidate preserves the original
dump's `dbx` rather than reconstructing it from the export.

The files in `build/secureboot-2023/` are Microsoft's signed update objects.
They provide the required 2023 certificate payloads, but copying their bytes
into a firmware image would not execute an authenticated UEFI variable update.
The experimental image copies only their ESL payloads into raw records. The
signed files themselves are not SPI images. Their source, sizes and hashes
are recorded in `build/secureboot-2023/manifest.json`. The payloads are:

| Signed object | SHA-256 | Payload size | Added certificate (SHA-1) |
| --- | --- | ---: | --- |
| `KEKUpdate_HP_PK3.bin` | `a57838a4f901e05dbe386c65815e18115a6495b0c1f56960260a3fca1a6f0eed` | 1,506 | Microsoft KEK 2K CA 2023 (`459ab6fb5e284d272d5e3e6abc8ed663829d632b`) |
| `DBUpdate2024.bin` | `ddade5c1354808438e33a565190f4d70ac71a933b15f8cdbec0f04c54f39e23f` | 1,498 | Windows UEFI CA 2023 (`45a0fa32604773c82433c3b7d59e7466b3ac0c67`) |
| `DBUpdate3P2023.bin` | `7a8fdc1e88638f4299221ca559e4e11c9d960a5b3ae47c92ca4fb11df96fd3ae` | 1,492 | Microsoft UEFI CA 2023 (`b5eeb4a6706048073f0ed296e7f580a790b59eaa`) |
| `DBUpdateOROM2023.bin` | `73c1c7a90e321ffd3aff105d903d991ee344b353b945c7b5f9093014afc88ad2` | 1,503 | Microsoft Option ROM UEFI CA 2023 (`3fb39e2b8bd183bf9e4594e72183ca60afcd4277`) |

Each signed object is hash-pinned by the builder and its payload parses as
one X.509 `EFI_SIGNATURE_LIST`. The PKCS#7 signatures have not been
cryptographically verified in this investigation. Direct SPI insertion also
does not exercise the authenticated UEFI variable write path.

## Windows result and image decision

On 2026-12-10, Windows reported Secure Boot servicing error event 1797
(`Windows UEFI CA 2023` absent from `db`) and event 1802 for the KEK and three
DB updates. Each event 1802 named this L01 v02.78 / board 1998 device and
`SkipReason: KI_8`, a Microsoft firmware-compatibility pause. The Windows
service status remained `InProgress` and `AvailableUpdates` remained `22852`.
The user's PowerShell output also showed `UEFICA2023Error=2147500037`
(`0x80004005`), `UEFICA2023ErrorEvent=1797`, and scheduled task
`LastTaskResult=2147944153` (`0x800706d9`). `AvailableUpdates=22852` is
`0x5944`. Event 1802 reported `BucketConfidenceLevel: Temporarily Paused`,
bucket `16dfc328b93d025fd8566e65b9ad69de15d10ebdfdf9277f7418b79f604e3457`,
and attributes `FirmwareManufacturer:Hewlett-Packard`,
`FirmwareVersion:L01 v02.78`, `OEMModelBaseBoard:1998`,
`OEMManufacturerName:Hewlett-Packard`, `OSArchitecture:amd64`.
Microsoft documents KI_7/8/9 as HP compatibility pauses. Changing firmware
or SMBIOS identity could change the Windows device bucket but would not
resolve the firmware behavior that prompted it. This candidate does not
alter any identity field.

An experimental candidate is generated by
`python3 scripts/build_secureboot_2023_spi.py`:
`build/l01-tpm2-secureboot-2023-TEST_ONLY.bin`, SHA-256
`6207d0560219e7b165c7117712be403d85e22d472ae88b04b19e7fed724269f9`.
The script requires the exact known TPM2 image hash, all four downloaded
Microsoft signed objects, and matching `KEK.esl` and `db.esl` exports. It
clears bit 0 in the old `KEK` and `db` record status bytes, then appends new
records at `0x5be9d8` and `0x5bfb98`. The new records preserve the original
2011 entries and add the Microsoft KEK 2K 2023, Windows UEFI CA 2023,
Microsoft UEFI CA 2023, and Microsoft Option ROM UEFI CA 2023 ESLs. `PK` and
`dbx` are untouched.

The old `db` status byte at `0x581c94` changes `0x83` to `0x82`; old `KEK`
status at `0x582ece` changes `0x73` to `0x72`. The new records reuse the old
active status values and recompute the apparent additive checksum. Their
data ends at `0x5c1f27`, within previously erased space. The builder pins
the base and Microsoft-object hashes, validates the signed-object framing,
and refuses any mismatch between live `KEK`/`db` ESL exports and their old
SPI record contents.

Offline checks confirm the same 16 MiB size, valid observed 8-bit checksums
for all original and appended records, exactly one bit-0-active `KEK` and
`db`, and no changes outside `0x580000`–`0x5dffff`. UEFIExtract parses the
candidate's firmware volumes and still treats this variable area as opaque
padding. **The candidate is not hardware-validated.** The firmware may use
additional checks, reject these records, select a different value, or fail to
boot. KI_8 independently flags a firmware compatibility concern. The original
dump may also differ from today's SPI contents, especially `dbx` and other
variables.

The output is exactly 16,777,216 bytes. Its descriptor, GbE, ME and firmware
volumes are byte-identical to `build/l01-tpm2.bin`; changes are confined to
the pre-FV variable area. Offline checks included a complete record walk,
valid observed checksums for original and appended records, one bit-0-active
`KEK` and `db`, presence of all four new ESL payloads, output SHA-256, an
unchanged-byte comparison outside the variable area, and UEFIExtract report
generation. The UEFIExtract report still shows `SecureBootMod`; it cannot
validate this opaque variable area or boot-time behavior.

## Board-test evidence needed

Nothing has been flashed for this Secure Boot experiment. When returning to
it, the low-write-count path is:

1. Save and verify a read of the currently working chip. This is a backup,
   not a flash. Compare it with the known working TPM2 image, allowing for
   firmware-written ME/NVRAM changes; inspect those differences and rebase
   the candidate on the current read if preserving them is the goal. The
   current builder pins the original TPM2 base hash and does **not** yet
   support rebasing on a new read.
2. Choose one candidate and program it once with programmer write
   verification. For the existing `TEST_ONLY` image, a pre-boot readback of
   the first 16 MiB must have SHA-256
   `6207d0560219e7b165c7117712be403d85e22d472ae88b04b19e7fed724269f9`.
   Do not include the original programmer footer in that comparison.
3. Boot and export `PK`, `KEK`, `db`, and `dbx` again. If firmware returns
   the new record contents byte-for-byte, `KEK` will be 4,533 bytes with
   SHA-256 `3d5d792fc61433a1b90e557a21089b76ef30d73592b8c106cf051ba33ced9f15`,
   and `db` will be 9,093 bytes with SHA-256
   `650dcad13c8da256aecc8757ed951e76690ee0a53fd8c2e0db8b991ad803ac11`.
   Different hashes warrant parsing the exported ESLs rather than an
   automatic failure conclusion; firmware may normalize or reorder them.
   Check that all four intended 2023 certificates and the old trust anchors
   are present, with the expected PK and revocations retained.
4. Check the reported Secure Boot state separately. The image does not turn
   Secure Boot on or change the firmware identity. Windows may continue to
   log KI_8 even if the certificates appear; a successful boot alone does
   not prove key enrollment or Windows servicing completion.

If boot or exported variables disagree with the candidate, restore the
working read and investigate before another edit. The external programmer
provides a recovery path; the image remains an experiment rather than a
firmware fix. The post-boot full-chip hash is not expected to match the
pre-boot image because firmware can update ME/NVRAM state during startup.

## Sources

- [UEFITool NVRAM structures](https://github.com/LongSoft/UEFITool/blob/new_engine/common/nvram.h) and the existing UEFIExtract report under `research/validation/`.
- [Microsoft Secure Boot events 1802 and 1803](https://support.microsoft.com/en-us/servicing/os/windows/2026/03/understanding-secure-boot-events-1802-and-1803).
- [HP Secure Boot customization guide](https://h10032.www1.hp.com/ctg/Manual/c05649759.pdf), which describes authenticated key backup and setup mode for supported HP platforms.
- [HP earlier desktop Secure Boot guidance](https://h10032.www1.hp.com/ctg/Manual/c03857419.pdf), which describes key ownership effects.
- [Microsoft Secure Boot objects](https://github.com/microsoft/secureboot_objects) and [device-bucket description](https://github.com/microsoft/secureboot_objects/blob/main/HighConfidenceBuckets/README.md).
- Local evidence: the four Windows ESL exports, `build/secureboot-2023/manifest.json`, `scripts/build_secureboot_2023_spi.py`, and `build/l01-tpm2-secureboot-2023-TEST_ONLY.bin.report.txt`.
