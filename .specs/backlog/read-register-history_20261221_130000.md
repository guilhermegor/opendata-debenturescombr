# Read the SND per-asset history cuts (#27)

Ledger for `read_defaults`, `read_renegotiations` and `read_daily_journal`.

- [x] Parse the Inadimplencias and Repactuacoes HTML tables with one stdlib helper
- [x] Carry the date row to each asset under it (defaults)
- [x] Read the Diario export, one row per Data / Texto entry
- [x] "Nao existe resposta" and the empty Diario body read as an empty frame
- [x] Pin the labels in three contracts; stamp provenance
- [x] Document the public readers in `docs/api/reference.md`
- [x] Review round 1: evict the cache on parse failure, refuse a reversed range, a body-less page, a mismatched asset and a malformed journal entry; keep 0x85 bytes in journal text
- [x] Review round 2: structural markup errors, a page cut inside a table and a blank date raise ValueError and evict the cache
- [ ] Repactuacoes `evento` filter: no working combination found, not exposed
