# Read the SND conversions and swaps export (#26)

Ledger for `read_conversions_swaps`, the reader of `conversoes-permutas_e.asp`.

- [x] Strip the preamble and the `NOTAS:` legend (`strip_footer`)
- [x] Pin the 7 source labels from the real export (`CONTRACT_CONVERSIONS_SWAPS`)
- [x] `FIM` `Indeterminada` and any `-` cell (`CLASSE` today) becomes missing, not parse errors
- [x] Stamp provenance (`url`, `updated_at`)
- [x] Document the public reader in `docs/api/reference.md`
- [ ] If `PARIDADE` ever turns numeric in the live export, add a parsed column and keep the text one
