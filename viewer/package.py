"""Build a single offline HTML document from the three public teaching sheets."""
from __future__ import annotations

import hashlib
import io
from pathlib import Path
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parent
NAME = '矿山工作台-CAD图纸查看器.html'
ZIP = 'mining-cad-r3-viewer.zip'


def package():
    subprocess.run(['node', '--test', 'viewer.test.cjs'], cwd=ROOT, check=True)
    html = subprocess.check_output(['node', 'build.cjs', '--stdout'], cwd=ROOT)
    if not html.startswith(b'<!') or not html.rstrip().endswith(b'</html>'):
        raise ValueError('HTML output is incomplete')
    raw = io.BytesIO()
    meta = zipfile.ZipInfo(NAME, date_time=(2026, 12, 31, 0, 0, 0))
    meta.create_system = 3
    meta.external_attr = 0o100644 << 16
    with zipfile.ZipFile(raw, 'w') as z:
        z.writestr(meta, html, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    with zipfile.ZipFile(raw) as z:
        if z.namelist() != [NAME] or z.testzip() or z.read(NAME) != html:
            raise ValueError('ZIP verification failed')
    data = raw.getvalue()
    with Path(ZIP).open('xb') as f:
        f.write(data)
    for title, value in ((NAME, html), (ZIP, data)):
        print(hashlib.sha256(value).hexdigest(), len(value), title)


if __name__ == '__main__':
    package()
