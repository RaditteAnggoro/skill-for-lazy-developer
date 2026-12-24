"""Render stored entries as Markdown, HTML, or JSON."""

import html
import json
from datetime import date
from pathlib import Path


def to_markdown(entries):
    lines = ["# Digest", ""]
    lines += [f"- [{e['title']}]({e['link']}) ({e['feed']})" for e in entries]
    return "\n".join(lines) + "\n"


def to_html(entries):
    items = "".join(
        f'<li><a href="{html.escape(e["link"])}">{html.escape(e["title"])}</a> '
        f"({html.escape(e['feed'])})</li>\n"
        for e in entries
    )
    return f"<h1>Digest</h1>\n<ul>\n{items}</ul>\n"


def to_json(entries):
    return json.dumps(entries, indent=2) + "\n"


FORMATS = {
    "markdown": (to_markdown, "md"),
    "html": (to_html, "html"),
    "json": (to_json, "json"),
}


def write(entries, fmt, output_dir, output=None):
    render, extension = FORMATS[fmt]
    target = Path(output) if output else Path(output_dir) / f"{date.today()}.{extension}"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(render(entries), encoding="utf-8")
    return target
