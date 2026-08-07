# -*- coding: utf-8 -*-
from django import template
from django.template.defaultfilters import striptags
from django.utils.encoding import force_unicode

register = template.Library()
def substring(value, length):
    '''Truncate string; CJK chars count as width 2.'''
    if value is None:
        return ''
    text = force_unicode(striptags(value))
    try:
        max_len = int(length)
    except (TypeError, ValueError):
        max_len = 44
    if max_len <= 0 or not text:
        return text

    result = []
    remain = max_len
    for char in text:
        if remain <= 0:
            break
        width = 2 if char > u'\x80' else 1
        if width > remain and result:
            break
        result.append(char)
        remain -= width
    out = u''.join(result)
    if out != text:
        out += '...'
    return out
register.filter(substring)

def priority_name(value):
    '''return priority name'''
    if value == 2:
        return 'high'
    elif value == 1:
        return 'medium'
    else:
        return 'low'
register.filter('priority_name',priority_name)
