"""The version shown in the README status and the site footer is the package's own."""
import re
from pathlib import Path

import redstring

ROOT = Path(__file__).resolve().parents[1]


def test_readme_status_and_site_footer_show_the_package_version():
    readme = re.findall(r"\*\*Current version: ([0-9][^*]*)\*\*", (ROOT / "README.md").read_text(encoding="utf-8"))
    footer = re.findall(r'<footer class="foot">.*?Redstring ([0-9][0-9.]*[0-9]),',
                        (ROOT / "site" / "index.html").read_text(encoding="utf-8"), re.S)
    assert readme == [redstring.__version__], readme
    assert footer == [redstring.__version__], footer
