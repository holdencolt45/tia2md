# Contributing

Thanks for your interest in tia2md.

- Open an issue first for anything bigger than a small fix.
- The converter (`tia2md.py`) must stay pure Python standard library, with no
  network modules and no third-party dependencies.
- Scripts (`*.py`, `*.ps1`) must be ASCII-only.
- Run the tests before sending a pull request: `python3 -m unittest`.
- Test fixtures and samples must be synthetic. Never commit real project
  exports, tag names, block names or anything from a real plant or customer.
- Keep commits small and describe what changed and why.

By contributing you agree that your contribution is released under the MIT
license of this project.
