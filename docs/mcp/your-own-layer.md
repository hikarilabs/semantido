---
title: Serve your own layer
description: Point semantido-mcp at the module that builds your layer, check it in CI, and connect a database.
---

# Serve your own layer

Give the server a module that builds your layer:

```python
# myapp/semantic.py
from semantido import SemanticLayer

from myapp.concepts import REGISTRY
from myapp.models import Base


def build_layer() -> SemanticLayer:
    return Base.sync_semantic_layer(concept_registry=REGISTRY)
```

```bash
semantido-mcp check --models myapp.semantic --database-url postgresql://reader@db/markets
semantido-mcp --models myapp.semantic --database-url postgresql://reader@db/markets
```

`check` lints the layer and checks that the database has every table and column the layer describes. It exits 1 when the server would refuse to start, so it can gate CI.

`--models` takes `module` or `module:attribute`. The attribute (`build_layer` if left out) can be a function that returns a `SemanticLayer`, a `SemanticLayer`, or a semantido declarative base; a base is synced without concepts, so use a function when you have a concept registry. The server has to be able to import the module: run it in your project's environment (`uv add semantido-mcp`, then `uv run semantido-mcp ...`), or with `--app-dir` pointing at your project when the models need nothing beyond semantido and SQLAlchemy.

New to building a layer? Start with [Annotating your models](../guides/annotating-models.md) and [The concept registry](../guides/concept-registry.md).

## Databases

The database is optional. Without one, `check_query` returns the SQL for you to run elsewhere.

- **SQLite** is what the tests run on. Files open read-only, and a progress handler stops queries that run past the timeout, since SQLite has no statement timeout. It also has no date or fixed-point types, so `describe_table` tells agents to bucket months with `strftime`.
- **Other databases** (Postgres, Snowflake, ...): set the URL, install the driver, and connect as a role that can only SELECT, with a statement timeout set on the role. The guard parses with the engine's dialect and is the second line of defence, not the first.
- The start-up check compares the layer with the database's default schema.
