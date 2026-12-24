# Name the offending title line in the participant-export error (#78)

- [x] `ValueError` of `participants_frame._check_title` quotes the offending first line (cut at 80 characters) and the expected title instead of "kind 'name'"
- [x] Unit test asserting the exact message for a wrong name line, an HTML page, a blank export, an asset-first export and an over-long line
- [x] `docs/` and `README.md` checked: no text quotes the old message, nothing to update
