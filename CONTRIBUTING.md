# Contributing to Melitra Client

We welcome fixes, documentation improvements, and examples for the CLI and the Python and TypeScript SDKs. Small corrections can go straight to a pull request. For a new command, a change to either SDK API, or a change to which prompts leave a developer’s machine, open a feature request first so maintainers and users can discuss the behavior.

## Set up a checkout

Fork the repository, clone your fork, and create a branch. Follow the [client development guide](docs/DEVELOP.md) to install the checkout and run the tests.

## Make and test a change

- For command syntax, update the CLI parser and check `melitra help COMMAND`. Check both human-readable and JSON output when the command supports both.
- For SDK behavior, exercise the public `melitra.Multi` or `melitra.run` entry point. HTTP tests use synthetic responses. Use fictional prompts, keys, and Multi IDs in examples.
- For bug fixes, add a regression test that exercises the original behavior. You can run a single file with `python -m pytest tests/test_cli_commands.py`.
- For user-facing changes, update the relevant guide. Packaging changes can be checked with `python -m build`.

The source map and documentation layout are in [AGENTS.md](AGENTS.md).

## Send a pull request

Target `main`. Describe what a user can now do, link any related issue, and list the commands you ran. For terminal output or README visuals, include a short redacted example or screenshot. Keep unrelated changes in separate pull requests so reviewers can reproduce each change independently.

For a bug or feature request, use the [issue chooser](https://github.com/Melitra/melitra-client/issues/new/choose). For sensitive reports, follow [SECURITY.md](SECURITY.md). Our [code of conduct](CODE_OF_CONDUCT.md) applies to issues, pull requests, and reviews.

## License

Unless you explicitly state otherwise, contributions you intentionally submit for inclusion in Melitra Client are provided under the [Apache License, Version 2.0](LICENSE), as described in section 5.
