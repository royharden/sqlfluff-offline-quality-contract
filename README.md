# Offline SQL quality contract

Run a versioned set of synthetic ANSI SQL fixtures through SQLFluff and check
whether each fixture parses or produces the expected parse error. The runner
returns deterministic JSON for use in a local check or another tool.

## Replay the pinned study

Use Python 3.11 and Git. Work in a disposable copy of these files. The following
PowerShell commands fetch SQLFluff's official source and produce the required
local archive from the exact study revision.

```powershell
git clone --no-checkout https://github.com/sqlfluff/sqlfluff.git ../sqlfluff-upstream
$archive = Join-Path $PWD 'pinned-source.zip'
git -C ../sqlfluff-upstream archive --format=zip --output=$archive d4b0d74593a3f4571fc6bcfda3df44f21695d347
$pin = Get-Content pin.json -Raw | ConvertFrom-Json
if ((Get-FileHash $archive -Algorithm SHA256).Hash -ine $pin.archive_sha256) {
    throw 'The source archive hash differs from pin.json'
}
py -3.11 -m venv .venv
.venv/Scripts/python -m pip install --disable-pip-version-check -r requirements-lock.txt ./pinned-source.zip
.venv/Scripts/python runner.py
.venv/Scripts/python -m unittest -v test_contract
```

The archive is generated locally. The study pin is an October 29, 2026 source
snapshot which declares version 4.4.0. The earlier PyPI 4.4.0 distribution is a
separate build. The runner verifies the archive hash, installed version and
installed SQLFluff Python/configuration bytes before parsing.

Provisioning uses GitHub and a Python package index. At runtime the parser uses
raw templating, ignores local SQLFluff configuration, disables library imports
and takes SQL over standard input. An audit hook denies Python socket operations
in parser children and in the test parent. It is a guard for trusted
dependencies. No database or credentials are used.

## Fixture format and results

The version 1 manifest contains a nonempty fixtures array. Each entry must
provide a unique id, a relative file within the fixture directory, the ansi
dialect, and either clean or parse_error as its expected classification.
Use `runner.py --manifest PATH --fixtures DIRECTORY` to supply another
manifest and local fixture directory.

Results are sorted by fixture ID. Exit 0 means every classification matched.
Exit 1 means a mismatch, and exit 2 means the runner could not validate its
configuration. A nonzero SQLFluff exit counts as a parse error only when it
carries the expected SQLFluff PRS diagnostic form. SQLFluff's permissive
parser reports its own parsing behavior. Database validity remains outside
the contract.

## Attribution

The malformed documented fixture, its diagnostic, and the derived clean control
come from the [pinned SQLFluff troubleshooting example](https://github.com/sqlfluff/sqlfluff/blob/d4b0d74593a3f4571fc6bcfda3df44f21695d347/docsv/usage/troubleshooting.md).
The original [SQLFluff MIT notice](licenses/SQLFluff-LICENSE.md) accompanies that
material. The two filter fixtures are synthetic study cases.

The study was developed and validated with AI assistance. Its reported validation
comes from automated execution.
