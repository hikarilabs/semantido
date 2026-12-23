"""Serve every docs page as raw Markdown under /raw-docs/, Wren-style.

Lets an LLM (or a curious human) fetch e.g.
  https://docs.semantido.ai/raw-docs/concepts/correctness.md
instead of parsing rendered HTML. Pairs with the 'Ask Claude about this
page' pattern: link to the raw-docs URL in a chat prompt.
"""

import re
from pathlib import Path

SNIPPET = re.compile(r'^--8<-- "([^":]+):([\w-]+)"$', re.MULTILINE)


def _section(match: re.Match) -> str:
    """The text a snippet line includes, so raw pages are complete too."""
    text = Path(match[1]).read_text(encoding="utf-8")
    text = text.split(f"[start:{match[2]}] -->\n", 1)[1]
    return text.split(f"<!-- --8<-- [end:{match[2]}]", 1)[0].rstrip()


def on_post_build(config, **kwargs):
    src = Path(config["docs_dir"])
    dst = Path(config["site_dir"]) / "raw-docs"
    for md in src.rglob("*.md"):
        target = dst / md.relative_to(src)
        target.parent.mkdir(parents=True, exist_ok=True)
        text = SNIPPET.sub(_section, md.read_text(encoding="utf-8"))
        target.write_text(text, encoding="utf-8")
