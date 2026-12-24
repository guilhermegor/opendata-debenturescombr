# Logger coverage for the primary-placement readers (#85)

- [x] Test the empty-export warning through a plain `logging.Logger` (wrapped in `LogEmitter`), parametrized over the three readers
- [x] Document the `logging.LoggerAdapter` refusal (`TypeError`) in `docs/api/reference.md`, with a parametrized test on the three readers
- [ ] Accepting `LoggerAdapter` stays undecided: it depends on the public logger type of PR #76 (issue #75), still waiting for an owner decision
