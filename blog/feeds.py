#!/usr/bin/env python
#coding=utf-8
try:
    from urlparse import urljoin
except ImportError:
    from urllib.parse import urljoin

from django.http import Http404
from django.utils.translation import ugettext as _
from django.utils.feedgenerator import Atom1Feed
from django.contrib.syndication.views import Feed
from django.conf import settings

from models import Post
from utils import html
from blog import models


global_title_template = 'blog/feeds/title.html'
global_description_template = 'blog/feeds/description.html'
global_item_copyright = getattr(settings, "FEED_COPYRIGHT", _('PyDiary by Gorf'))
global_title = getattr(settings, "FEED_GLOBAL_TITLE", _("Emerge Day2day: Latest Posts"))
global_description = getattr(settings, "FEED_GLOBAL_DESCRIPTION", _("logging your life..."))


class RssLatestPosts(Feed):
    """
    RSS Feed of the most recently published posts.
    """
    title_template = global_title_template
    description_template = global_description_template
    item_copyright = global_item_copyright
    title = global_title
    link = "/"
    description = global_description
    author_name = "PyDiary RSS generator"

    def items(self):
        posts = Post.objects.filter(
            post_type__iexact='post',
            post_status__iexact=models.POST_STATUS[0][0]
        )[:15]
        for post in posts:
            post.content = html.htmlDecode(post.content)
        return posts

    def item_author_name(self, item):
        return getattr(settings, "FEED_POST_AUTHOR_NAME", 'Gorf')

    def item_link(self, item):
        blog_url_prefix = getattr(settings, "FEED_BLOG_URL_PREFIX", "/")
        return urljoin(blog_url_prefix, item.get_absolute_url())

    def item_pubdate(self, item):
        return item.pubdate


class AtomLatestPosts(Feed):
    """
    Atom Feed of the most recently published posts.
    """
    feed_type = Atom1Feed
    title_template = global_title_template
    description_template = global_description_template
    item_copyright = global_item_copyright
    title = global_title
    link = "/"
    subtitle = global_description
    author_name = "PyDiary ATOM generator"

    def items(self):
        posts = Post.objects.filter(
            post_type__iexact='post',
            post_status__iexact=models.POST_STATUS[0][0]
        )[:15]
        for post in posts:
            post.content = html.htmlDecode(post.content)
        return posts

    def item_author_name(self, item):
        return getattr(settings, "FEED_POST_AUTHOR_NAME", 'Gorf')

    def item_link(self, item):
        blog_url_prefix = getattr(settings, "FEED_BLOG_URL_PREFIX", "/")
        return urljoin(blog_url_prefix, item.get_absolute_url())

    def item_pubdate(self, item):
        return item.pubdate


def feed_by_name(request, url):
    """兼容旧 URL 名称：{% url 'feeds' url='rss' %}"""
    mapping = {
        'rss': RssLatestPosts(),
        'atom': AtomLatestPosts(),
    }
    feed = mapping.get(url)
    if feed is None:
        raise Http404('Unknown feed')
    return feed(request)
