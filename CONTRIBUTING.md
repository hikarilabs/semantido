
# How to contribute
Contributions are welcome and encouraged! This project aims to provide a solid foundation for production text-to-SQL systems while staying out of your way.

Guidelines for making `semantido` the coolest semantic wrapper for SQLAlchemy:

1. Fork the repo, develop and test your code changes, add docs.
2. Make sure that your commit messages clearly describe the changes.
3. Send a pull request.
4. Report bugs or suggest features via GitHub Issues.
5. Submit PRs for bug fixes or enhancements (tests appreciated).
6. Improve documentation or add examples.
7. Share your use cases, they help shape the roadmap.

Setup
-----
You need Python 3.11 or later and [uv](https://docs.astral.sh/uv/). Clone your fork
and install the project with its dev dependencies:

```bash
git clone https://github.com/<your-username>/semantido.git
cd semantido
uv sync --extra dev
```

Making changes
-----
Some notes on making changes to ``semantido``.
- If you've added a new feature or modified an existing feature, make sure to add or update any applicable documentation in docstrings and in the
documentation (in ``docs/``). See [Documentation](#documentation) for how to build it.

- The codebase *aims* for greater than 90% test coverage after each commit. This is a guideline, not a *must*.
  The test command below reports it.

Testing changes
-----
Run the same checks as CI before you open a pull request:

```bash
uv run ruff check src tests examples
uv run mypy src/semantido
uv run pytest tests -q --cov=semantido
```

CI runs the tests on Python 3.11 to 3.14. To use another version locally:

```bash
uv run --isolated --python 3.14 --extra dev pytest tests -q
```

If you change the Apache Ossie export, also run the contract check. It needs a
checkout of the converters at the commit pinned in `.github/workflows/ci.yml`:

```bash
git clone https://github.com/apache/ossie-converters ../ossie-converters
git -C ../ossie-converters checkout fb84844e4a24c2db009b94573c3584e628661fc1
git -C ../ossie-converters submodule update --init
bash tests/contract/check.sh ../ossie-converters
```

Coding Style
-----
This library follows PEP 8. Format the files you changed with ruff, and check the
package with Pylint, which is configured in ``.pylintrc``:

```bash
uv run ruff format path/to/file.py
uv run pylint src/semantido
```

Building the package
-----
Build the source distribution and the wheel into ``dist/``, then check them:

```bash
uv build
uvx twine check --strict dist/*
```

Documentation
-----
If you fix a bug, all documentation that references the change must be updated to reflect the fix, ideally in the same commit.
The docs dependencies live in a hatch environment, which uvx runs without installing hatch:

```bash
uvx hatch run docs:build    # build the site into site/
uvx hatch run docs:serve    # preview it at http://localhost:8000
```

Versioning
-----
This library follows `Semantic Versioning`: http://semver.org/
It is currently in minor alpha version 1 (``x.1.z``), which means that anything
may change at any time and the semantic wrapper should not be considered stable.
