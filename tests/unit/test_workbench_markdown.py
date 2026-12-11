from html.parser import HTMLParser

from api_agent.api.markdown import render_answer


class Elements(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.tags = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))


def test_renders_common_answer_formatting():
    html = render_answer(
        "## Repository\n\n| Name | Stars |\n| --- | ---: |\n| **Project** | 10 |\n\n"
        "- [Source](https://example.org/repo)\n- `git status`\n\n"
        "```html\n<p>example</p>\n```"
    )
    tags = Elements(html).tags
    assert {"h2", "table", "th", "td", "strong", "ul", "code", "pre"} <= {tag for tag, _ in tags}
    assert ("a", {"href": "https://example.org/repo", "rel": "noopener noreferrer"}) in tags
    assert "&lt;p&gt;example&lt;/p&gt;" in html


def test_untrusted_html_links_and_embedded_resources_are_inert():
    html = render_answer(
        '<div id="trace"><script type="text/plain">example</script>'
        '<img src="https://example.org/raw.png" onerror="void(0)"></div>\n\n'
        '![remote](https://example.org/markdown.png)\n\n'
        '[script](java&#x73;cript:void%280%29) [data](data:text/plain,example) '
        '[relative](/health) [network path](//example.org) [safe](https://example.org/docs)'
    )
    tags = Elements(html).tags
    assert not {"div", "script", "img"} & {tag for tag, _ in tags}
    assert [attrs["href"] for _, attrs in tags if "href" in attrs] == ["https://example.org/docs"]
    assert not any({"id", "src", "onerror", "style"} & attrs.keys() for _, attrs in tags)
