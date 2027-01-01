# Vendored wheel sources (offline Windows ship build)

Exact `win_amd64` wheels for the pinned ship lock (`requirements-win.txt`). The wheels themselves
are **not committed** (binary bloat; GitHub's 100 MB/file limit) — this file is the auditable
record so the set can be re-fetched and verified offline, and the M8 installer bundles them so
the target machine needs no Python and no network. Regenerate with `vendor/gen-sources.py`
(see its header) after any `requirements-win.txt` change.

Every `sha256` below also appears in `requirements-win.txt`; `pip install --require-hashes` refuses
any wheel whose hash does not match.

## cffi 2.1.1
- wheel: `cffi-2.1.1-cp312-cp312-win_amd64.whl`
- sha256: `f53e442b08449d42821fa4a4fba000095af9f62742a500f978a9f557ec44339a`
- source: https://files.pythonhosted.org/packages/d9/79/615cc094e2fb508cade7de88d3b4f6c4ec2bab695c97bce9153dc65aadf5/cffi-2.1.1-cp312-cp312-win_amd64.whl

## cryptography 51.0.1
- wheel: `cryptography-51.0.1-cp311-abi3-win_amd64.whl`
- sha256: `4cff43c6fde29acf0466adca952a9be5832e08fc4486d2e2bc500578b15c4854`
- source: https://files.pythonhosted.org/packages/18/83/bf4889a36372945397435ab22b9129de03c8c3c6ae5f511fdb160e97797f/cryptography-51.0.1-cp311-abi3-win_amd64.whl

## pycparser 3.0
- wheel: `pycparser-3.0-py3-none-any.whl`
- sha256: `b727414169a36b7d524c1c3e31839a521725078d7b2ff038656844266160a992`
- source: https://files.pythonhosted.org/packages/0c/c3/44f3fbbfa403ea2a7c779186dc20772604442dde72947e7d01069cbe98e3/pycparser-3.0-py3-none-any.whl

## PyMuPDF 1.27.2.3
- wheel: `pymupdf-1.27.2.3-cp310-abi3-win_amd64.whl`
- sha256: `d20f68ef15195e073071dbc4ae7455257c7889af7584e39df490c0a92728526e`
- source: https://files.pythonhosted.org/packages/44/47/5fb10fe73f96b31253a41647c362ea9e0380920bddf16028414a051247fc/pymupdf-1.27.2.3-cp310-abi3-win_amd64.whl

## pypdfium2 5.16.1
- wheel: `pypdfium2-5.16.1-py3-none-win_amd64.whl`
- sha256: `90e3484ee3eec10daddf2d1509e7d7bd06e845437b76941e870720633df13391`
- source: https://files.pythonhosted.org/packages/27/50/73023b28115d518e2e6a5b8f55e597bc6f64302bedc0fb80abb90fbe2e1c/pypdfium2-5.16.1-py3-none-win_amd64.whl

## PySide6_Essentials 6.11.1
- wheel: `pyside6_essentials-6.11.1-cp310-abi3-win_amd64.whl`
- sha256: `63311bd48e32c584599ab04b9ef7c324082374cd2c9fa533f978fb893bb47e40`
- source: https://files.pythonhosted.org/packages/64/0e/b663ecc96ca57b5c91b83b6615d6b174380b0faf30338125c26e053d6aa7/pyside6_essentials-6.11.1-cp310-abi3-win_amd64.whl

## shiboken6 6.11.1
- wheel: `shiboken6-6.11.1-cp310-abi3-win_amd64.whl`
- sha256: `c2c6863aa80ec18c0f82cea3417837b279cdc60024ac17123461dc9042577df7`
- source: https://files.pythonhosted.org/packages/52/b5/3f6fb2ee65b534193fb4ef713dd619dc31dadff5d12c16979a7699ad58be/shiboken6-6.11.1-cp310-abi3-win_amd64.whl
