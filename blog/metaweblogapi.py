# -*- coding: utf-8 -*-
"""
MetaWeblog / WordPress XML-RPC API for PyDiary.

Obsidian / desktop clients can publish via https://gentoogle.com/rpc/
"""
import os
import re
import xmlrpclib
import datetime
import time

from pydiary.settings import MEDIA_ROOT, MEDIA_URL
from django.contrib.auth.models import User
from django.db.models import ObjectDoesNotExist
from django.contrib.sites.models import Site

from models import Category, Post, Tags, POST_STATUS


def convert_time(t):
    return datetime.datetime.fromtimestamp(
        time.mktime(time.strptime(str(t)[:17], '%Y%m%dT%H:%M:%S'))
    )


def authenticated(func):
    """Authenticate against staff users."""
    def _wrapper(blogid, username, password, *args, **kw):
        try:
            user = User.objects.get(username=username, is_staff=True)
            if user.check_password(password):
                return func(user, blogid, *args, **kw)
            raise ValueError("Authentication Failure")
        except User.DoesNotExist:
            raise ValueError("Authentication Failure")
    return _wrapper


def auth_user(username, password):
    try:
        user = User.objects.get(username=username, is_staff=True)
        if user.check_password(password):
            return True
        raise ValueError("Authentication Failure")
    except User.DoesNotExist:
        raise ValueError("Authentication Failure")


def _struct_get(struct, *keys):
    for key in keys:
        if struct.has_key(key) and struct.get(key) not in (None, ''):
            return struct.get(key)
    return None


def _detect_markup(struct):
    """Prefer explicit markup; otherwise sniff Markdown vs HTML."""
    explicit = _struct_get(struct, 'mt_markup', 'markup', 'wp_markdown')
    if explicit:
        value = unicode(explicit).strip().lower()
        if value in ('markdown', 'md', '1', 'true', 'yes'):
            return 'markdown'
        if value in ('html', '0', 'false', 'none'):
            return 'html'

    for field in struct.get('custom_fields', []) or []:
        key = unicode(field.get('key', '')).lower()
        val = unicode(field.get('value', '')).strip().lower()
        if key in ('markup', '_markup', 'mt_markup') and val in (
                'markdown', 'md', '1', 'true', 'yes'):
            return 'markdown'

    desc = struct.get('description') or ''
    if isinstance(desc, str):
        try:
            desc = desc.decode('utf-8')
        except Exception:
            desc = unicode(desc, errors='ignore')
    text = desc.strip()
    if not text:
        return 'html'
    if text.startswith(u'<') and re.match(ur'^<(p|div|h[1-6]|ul|ol|pre|article|section)\b', text, re.I):
        return 'html'
    if re.search(ur'(^|\n)\s{0,3}#{1,6}\s+\S|(^|\n)```|(^|\n)\*\s+\S|\[.+\]\(.+\)', text):
        return 'markdown'
    return 'html'


def _slugify(text):
    if not text:
        return 'post'
    if isinstance(text, str):
        try:
            text = text.decode('utf-8')
        except Exception:
            text = unicode(text, errors='ignore')
    slug = text.strip().replace(u' ', u'-').replace(u'\u3000', u'-')
    slug = re.sub(ur'[\\/:*?"<>|#]+', u'', slug)
    slug = re.sub(ur'-{2,}', u'-', slug).strip(u'-')
    return slug[:200] or 'post'


def _apply_categories(post, struct):
    names = struct.get('categories') or []
    if not isinstance(names, (list, tuple)):
        names = [names]
    post.category.clear()
    for name in names:
        if not name:
            continue
        cats = Category.objects.filter(name__iexact=unicode(name))
        for cat in cats:
            post.category.add(cat)


def _apply_tags(post, struct):
    raw = _struct_get(struct, 'mt_keywords', 'mt_tags', 'tags')
    if not raw:
        return
    if isinstance(raw, (list, tuple)):
        names = [unicode(x).strip() for x in raw if unicode(x).strip()]
    else:
        names = [x.strip() for x in unicode(raw).replace(u'，', u',').split(u',') if x.strip()]
    if not names:
        return
    post.tags.clear()
    for name in names:
        try:
            tag = Tags.objects.get(name=name)
        except Tags.DoesNotExist:
            tag = Tags(name=name, slug=_slugify(name))
            tag.save()
        post.tags.add(tag)


def _fill_post_from_struct(post, struct, publish):
    status = POST_STATUS[1][0]
    if publish:
        status = POST_STATUS[0][0]
    post.title = struct.get('title') or post.title or u'Untitled'
    post.content = struct.get('description') or u''
    post.post_status = status
    post.markup = _detect_markup(struct)
    if struct.has_key('dateCreated') and struct.get('dateCreated'):
        post.pubdate = convert_time(struct['dateCreated'])
    wp_slug = _struct_get(struct, 'wp_slug', 'post_name', 'slug')
    if wp_slug:
        post.post_name = _slugify(wp_slug)
    elif not post.post_name:
        post.post_name = _slugify(post.title)
    return post


def newPost(user, blogid, struct, publish):
    """Create a post from MetaWeblog / WordPress XML-RPC.

    If wp_slug / post_name already exists, update that post instead
    (方便 Obsidian 同一篇笔记反复点「发布」覆盖更新).
    """
    draft = Post()
    if not struct.has_key('dateCreated') or not struct.get('dateCreated'):
        draft.pubdate = datetime.datetime.now()
    _fill_post_from_struct(draft, struct, publish)

    post = None
    if draft.post_name:
        try:
            post = Post.objects.get(post_name=draft.post_name)
        except Post.DoesNotExist:
            post = None
    if post is None:
        post = draft
        post.save()
    else:
        _fill_post_from_struct(post, struct, publish)
        post.save()
    _apply_categories(post, struct)
    _apply_tags(post, struct)
    return post.id

newPost = authenticated(newPost)


def editPost(user, blogid, struct, publish):
    """Update an existing post."""
    post = Post.objects.get(pk=int(blogid))
    _fill_post_from_struct(post, struct, publish)
    post.save()
    _apply_categories(post, struct)
    _apply_tags(post, struct)
    return True

editPost = authenticated(editPost)


def getCategories(user, blogid):
    objs = Category.objects.all()
    categories = []
    for o in objs:
        categories.append({
            'categoryId': str(o.id),
            'parentId': '0',
            'description': o.name,
            'categoryDescription': o.desc or o.name,
            'categoryName': o.name,
            'htmlUrl': o.get_absolute_url(),
            'rssUrl': '',
            'title': o.name,
        })
    return categories

getCategories = authenticated(getCategories)


def getPost(user, postid):
    if isinstance(postid, str):
        postid = int(postid)
    try:
        post = Post.objects.get(pk=postid)
    except ObjectDoesNotExist:
        raise ValueError("Post is not existed")
    return make_post(post)

getPost = authenticated(getPost)


def getUsersBlogs(user, appkey):
    site = Site.objects.get_current()
    domain = site.domain
    if not domain.startswith('http'):
        domain = 'https://%s' % domain
    return [{
        'blogid': '1',
        'url': domain,
        'blogName': site.name or 'PyDiary',
        'isAdmin': True,
        'xmlrpc': domain.rstrip('/') + '/rpc/',
    }]

getUsersBlogs = authenticated(getUsersBlogs)


def make_post(post):
    site = Site.objects.get_current()
    domain = site.domain
    if not domain.startswith('http'):
        domain = 'https://%s' % domain
    link = domain.rstrip('/') + post.get_absolute_url()
    return {
        'permaLink': link,
        'link': link,
        'title': post.title,
        'description': post.content,
        'postid': str(post.id),
        'categories': [c.name for c in post.category.all()],
        'mt_keywords': u','.join([t.name for t in post.tags.all()]),
        'mt_markup': post.markup or 'html',
        'wp_slug': post.post_name or '',
        'dateCreated': xmlrpclib.DateTime(post.pubdate.timetuple()),
        'post_status': post.post_status,
    }


def getRecentPosts(user, blogid, number):
    if isinstance(number, str):
        number = int(number)
    objs = Post.objects.filter(post_type__exact='post')[:number]
    return [make_post(obj) for obj in objs]

getRecentPosts = authenticated(getRecentPosts)


def deletePost(appkey, postid, username, password, publish):
    if auth_user(username, password):
        post = Post.objects.get(pk=int(postid))
        if post:
            post.delete()
            return True
        raise ValueError('Specified post not found!')
    raise ValueError('Authentication Failure')


def _compress_image_bits(raw_bits, name):
    """Shrink large uploads for faster page loads. Returns (data, safe_name)."""
    try:
        from PIL import Image
        try:
            from cStringIO import StringIO
        except ImportError:
            try:
                from StringIO import StringIO
            except ImportError:
                from io import BytesIO as StringIO
    except Exception:
        return raw_bits, name

    try:
        im = Image.open(StringIO(raw_bits))
        im.load()
    except Exception:
        return raw_bits, name

    max_edge = 1280
    w, h = im.size
    if max(w, h) > max_edge:
        if w >= h:
            nh = int(h * max_edge / float(w))
            nw = max_edge
        else:
            nw = int(w * max_edge / float(h))
            nh = max_edge
        try:
            im = im.resize((nw, nh), Image.ANTIALIAS)
        except Exception:
            im = im.resize((nw, nh))

    stem, ext = os.path.splitext(name)
    ext = (ext or '').lower()
    out = StringIO()
    # Prefer JPEG for photos/illustrations; keep PNG only for tiny graphics
    use_jpeg = True
    if ext == '.gif':
        return raw_bits, name
    if im.mode in ('RGBA', 'LA') or (im.mode == 'P' and 'transparency' in im.info):
        # flatten on white for JPEG
        bg = Image.new('RGB', im.size, (255, 255, 255))
        rgba = im.convert('RGBA')
        bg.paste(rgba, mask=rgba.split()[-1])
        im = bg
    elif im.mode != 'RGB':
        im = im.convert('RGB')

    if use_jpeg:
        try:
            im.save(out, 'JPEG', quality=82, optimize=True)
            new_name = stem + '.jpg'
        except Exception:
            # Old PIL sometimes fails JPEG encode; keep original bytes
            return raw_bits, name
    else:
        try:
            im.save(out, 'PNG', optimize=True)
            new_name = stem + '.png'
        except Exception:
            return raw_bits, name
    data = out.getvalue()
    # keep original if compression somehow larger
    if len(data) >= len(raw_bits) and max(w, h) <= max_edge:
        return raw_bits, name
    return data, new_name


def newMediaObject(user, blogid, struct):
    """Upload an image and return its public URL."""
    datestr = datetime.datetime.today().strftime('%Y%m')
    upath = os.path.join(MEDIA_ROOT, 'upload', 'files', datestr)
    (base, ext) = struct['type'].split('/')
    if base != 'image':
        raise ValueError('%s not supported' % struct['type'])
    # sanitize filename (ASCII-safe for URL)
    raw_name = os.path.basename(struct['name'] or 'image.bin')
    safe_name = re.sub(r'[^\w.\-]+', '_', raw_name)
    if not safe_name or safe_name.startswith('.'):
        safe_name = 'image' + (os.path.splitext(raw_name)[1] or '.bin')

    bits = struct['bits'].data
    try:
        bits, safe_name = _compress_image_bits(bits, safe_name)
    except Exception:
        bits = struct['bits'].data
    safe_name = re.sub(r'[^\w.\-]+', '_', os.path.basename(safe_name))

    if not os.path.exists(upath):
        os.makedirs(upath)
    imagefile = os.path.realpath(os.path.join(upath, safe_name))
    if not imagefile.startswith(os.path.realpath(upath)):
        raise ValueError('to %s disallowed' % upath)

    # avoid overwrite: add short suffix when file exists
    if os.path.exists(imagefile):
        stem, extn = os.path.splitext(safe_name)
        safe_name = '%s_%s%s' % (stem, datetime.datetime.now().strftime('%H%M%S'), extn)
        imagefile = os.path.join(upath, safe_name)

    f = open(imagefile, 'wb+')
    f.write(bits)
    f.close()

    # Prefer absolute URL so Markdown/img works everywhere
    try:
        domain = Site.objects.get_current().domain
    except Exception:
        domain = 'gentoogle.com'
    if '://' not in domain:
        domain = 'https://' + domain
    rel = (MEDIA_URL.rstrip('/') + '/upload/files/' + datestr + '/' + safe_name)
    abs_url = domain.rstrip('/') + rel
    return {
        'url': abs_url.replace('\\', '/')
    }

newMediaObject = authenticated(newMediaObject)
