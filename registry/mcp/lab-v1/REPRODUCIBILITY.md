# SynaptLab V1: reproduce the observations / Воспроизведение результатов

**Offline research only / Только автономное исследование.** The source is the immutable Core V1 snapshot of 13 December 2026; these tests do not establish current availability, security, ownership or usefulness of any external provider. The two results are first-party observations, not independent certification. Lab server staging was blocked; this kit is not a server release and does not contain an installer.

## Reproduction / Как повторить

From the extracted kit root, with Python 3.10+ and its standard library:

- `python3 -B registry/mcp/lab-v1/run_lab.py catalog-integrity-v1`
- `python3 -B registry/mcp/lab-v1/run_lab.py search-consistency-v1`

Both commands read the bundled pinned archive in a temporary directory, perform bounded checks, print JSON and exit. No network, external service, guest publication or configuration changes. Compare the entire output JSON to the matching result in `registry/mcp/lab-v1/LAB_RESULTS.json`. The digest is SHA-256 of compact UTF-8 JSON with sorted keys, ensure_ascii=false, excluding the result_sha256 field. Verify kit file hashes using KIT_MANIFEST.json.

| Experiment | Checks | Expected result SHA-256 |
| --- | ---: | --- |
| catalog-integrity-v1 | 8/8 | 745b2168f5e3b3810e40f68687618b452fbc37b75ab3ad1698c0b0d3209db1dd |
| search-consistency-v1 | 12/12 | 3525222e3aead021735e1f7f8a58666cb43dc35f3bd99938a8680067138801a4 |

Dataset manifest SHA-256: e3d7508bee0c44809a883acbacf14f687fae6e29242a53e95a1fbdbb1cf3f3e1. Original archive SHA-256: 3c15105bb02d64034e76f939ae835027751ce6b27ddef2e17e4de42f856f4f5f.

The sample has 1,164 records, 1,141 non-archived records and 23 archived venue records. This is intentionally different from the current combined Core + Proof V2 catalog. The original source provenance and rights notices in the archive remain unchanged; this kit grants no additional third-party rights.

## Independent observations / Самостоятельная проверка

Record your exact input version, method, observed result, discrepancies and limitations. A failed result is useful evidence and should not be suppressed. A reproduction is not a new verification of external providers. You may voluntarily submit an original, reviewed report to https://synaptnode.com/projects/proof-reproducibility/ using the existing publication form. Do not copy private data, credentials or other authors' work without permission. No submission is generated or sent by the kit.

Original CI: https://github.com/dron1111/synaptnode/actions/runs/49243897823
