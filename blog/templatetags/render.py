#-*- coding:utf-8 -*-
from django import template
from utils import markdown

register = template.Library()

# Obsidian-friendly Markdown extensions
MARKDOWN_EXTENSIONS = [
    'fenced_code',
    'tables',
    'toc',
    'def_list',
    'abbr',
]


@register.filter
def markup(content, markup_system):
    if not content:
        return content
    if markup_system == u"markdown":
        try:
            content = markdown.markdown(
                content,
                extensions=MARKDOWN_EXTENSIONS,
                output_format='html4',
            )
        except Exception:
            content = markdown.markdown(content, output_format='html4')
    return content
