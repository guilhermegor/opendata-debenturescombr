# Move NoRedirectHandler to its own module (#100)

- [x] Create `_internal/utils/no_redirect_handler.py` holding `NoRedirectHandler`
- [x] Import it from `http_downloader.py` and `snd_session.py`
- [x] Add a unit test for the handler's redirect refusal
- [x] No docs/README reference the old location (grep clean)
