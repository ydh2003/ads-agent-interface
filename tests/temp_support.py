import os
import tempfile


def temporary_directory():
    base = os.environ.get("ADS_BRIDGE_LITE_TEST_TMP")
    if base:
        if not os.path.isdir(base):
            os.makedirs(base)
        return tempfile.TemporaryDirectory(dir=base)
    return tempfile.TemporaryDirectory()
