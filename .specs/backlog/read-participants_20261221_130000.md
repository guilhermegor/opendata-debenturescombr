# Read the SND participant registers (#16)

Ledger for the four readers of the debentures.com.br participant exports
(`participantes/*_e.asp`).

- [x] Parse the participant block grammar (`parse_participants`)
- [x] One row per participant-asset pair; `INFERIDO_PARTICIPANTE` for the unlabelled name line
- [x] Strip the `;` cell wrapper of the coordenadores export
- [x] Stamp provenance (`url`, `updated_at`)
- [x] Document the public readers in `docs/api/reference.md`
- [x] Refuse a cut-off, row-less or off-layout export and evict it from the cache
