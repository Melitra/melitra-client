# Developing Melitra Client

These commands are for contributors working in a checkout of `Melitra/melitra-client`. To integrate the released client into an application, see the [SDK reference](sdk.md).

## Set up and test

Use Python 3.10 or later on macOS, Linux, or WSL2. The release-verification tests also use the system OpenSSL executable at `/usr/bin/openssl`.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e . pytest build
melitra --version
python -m pytest -q
```

The default suite uses fixtures. Leave `MELITRA_LIVE_STYLE_EVAL_ID` unset for local and PR tests. Setting it opts into requests paid for by the selected Multi’s creator.

## Build a distribution

Run `python -m build` from the checkout root. The wheel and source archive appear in `dist/`. On pull requests and pushes to main, [Buildkite](https://buildkite.com/tara-raj/melitra-client-ci) builds the distributions, installs the wheel, and runs the tests on Python 3.10 and 3.12. GitHub requires the `buildkite/melitra-client-ci` check for merges into main.

For the source map, see [AGENTS.md](../AGENTS.md). For review and submission, see [CONTRIBUTING.md](../CONTRIBUTING.md).
