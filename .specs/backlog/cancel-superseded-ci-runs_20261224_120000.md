# Cancel superseded pull-request CI runs (#108)

- [x] Add `concurrency` with `cancel-in-progress` (pull_request events only) to tests, docs, assertion-weakening, pr-body-template, pr-title-conventional
- [x] Confirm release workflows (callers of tests.yml) declare no concurrency group, so no caller/callee cancellation
- [x] Document the behaviour in docs/contributing.md
- [x] Gate-integrity check against origin/main
