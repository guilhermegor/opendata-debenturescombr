"""The shared downloader's default timeout outlasts the SND's report generation."""

import inspect

from opendata_debenturescombr._internal.utils.http_downloader import download_file


INT_SND_FIRST_BYTE_S = 40


def test_download_file_default_timeout_outlasts_snd_first_byte() -> None:
    """SND exports send no byte for about 40 s, so the default read timeout must exceed it."""
    cls_param = inspect.signature(download_file).parameters["int_timeout_s"]
    assert cls_param.default > INT_SND_FIRST_BYTE_S
