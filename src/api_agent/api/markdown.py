"""Render untrusted model Markdown for the workbench."""

from markdown_it import MarkdownIt
from nh3 import Cleaner

_MARKDOWN = MarkdownIt("commonmark", {"html": False}).enable(["table", "strikethrough"])
_CLEANER = Cleaner(
    tags={
        "a", "blockquote", "br", "code", "em", "h1", "h2", "h3", "h4", "h5", "h6", "hr",
        "li", "ol", "p", "pre", "s", "strong", "table", "tbody", "td", "th", "thead", "tr", "ul",
    },
    attributes={"a": {"href", "title"}, "ol": {"start"}},
    url_schemes={"https", "http"},
    url_relative="deny",
)


def render_answer(markdown: str) -> str:
    """Return sanitized HTML with no active content or embedded resources."""
    return _CLEANER.clean(_MARKDOWN.render(markdown))
