#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
把 Obsidian 的 Markdown 笔记发布到 gentoogle.com（PyDiary / MetaWeblog）。

用法（Windows PowerShell 示例）:
  python tools/publish_to_gentoogle.py "D:\\ObsidianVault\\文章\\我的笔记.md"
  python tools/publish_to_gentoogle.py "笔记.md" --draft
  python tools/publish_to_gentoogle.py "笔记.md" --category linux --tags "python,obsidian"

首次使用前，复制同目录下的 publish_to_gentoogle.config.example.json
为 publish_to_gentoogle.config.json，填入账号密码。

会自动上传文中本地图片（Markdown / Obsidian ![[]]），并替换成线上地址。
"""
from __future__ import print_function

import argparse
import json
import mimetypes
import os
import re
import sys

try:
    import xmlrpc.client as xmlrpc_client
except ImportError:
    import xmlrpclib as xmlrpc_client


HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(HERE, 'publish_to_gentoogle.config.json')

IMAGE_EXTS = (
    '.png', '.jpg', '.jpeg', '.gif', '.webp', '.bmp', '.svg', '.ico'
)


def _configure_stdio():
    """让 Windows / Obsidian 能正确显示中文提示。"""
    os.environ.setdefault('PYTHONIOENCODING', 'utf-8')
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            try:
                stream.reconfigure(encoding='utf-8', errors='replace')
            except Exception:
                pass


def _out(msg):
    if isinstance(msg, bytes):
        msg = msg.decode('utf-8', 'replace')
    try:
        print(msg)
    except UnicodeEncodeError:
        enc = getattr(sys.stdout, 'encoding', None) or 'utf-8'
        data = msg.encode(enc, 'replace')
        if hasattr(sys.stdout, 'buffer'):
            sys.stdout.buffer.write(data + b'\n')
        else:
            sys.stdout.write(data + '\n')


def load_config():
    if not os.path.exists(CONFIG_PATH):
        _out(u'缺少配置文件: %s' % CONFIG_PATH)
        _out(u'请复制 publish_to_gentoogle.config.example.json 并填入账号信息。')
        sys.exit(1)
    # Windows 默认可能是 GBK，配置文件一律按 UTF-8 读
    with open(CONFIG_PATH, 'rb') as f:
        raw = f.read()
    if raw.startswith(b'\xef\xbb\xbf'):
        raw = raw[3:]
    text = raw.decode('utf-8')
    return json.loads(text)


def read_markdown(path):
    with open(path, 'rb') as f:
        data = f.read()
    for enc in ('utf-8-sig', 'utf-8', 'gbk'):
        try:
            return data.decode(enc)
        except Exception:
            continue
    return data.decode('utf-8', 'replace')


def split_frontmatter(text):
    """Support Obsidian YAML front matter."""
    if not text.startswith('---'):
        return {}, text
    parts = text.split('---', 2)
    if len(parts) < 3:
        return {}, text
    meta = {}
    for line in parts[1].splitlines():
        line = line.strip()
        if not line or line.startswith('#') or ':' not in line:
            continue
        key, val = line.split(':', 1)
        key = key.strip()
        # ASCII 键转小写；中文键保持原样
        if re.match(r'^[A-Za-z0-9_-]+$', key):
            key = key.lower()
        val = val.strip().strip('"').strip("'")
        if val:
            meta[key] = val
    return meta, parts[2].lstrip('\n')


def _split_names(raw):
    if not raw:
        return []
    return [x.strip() for x in raw.replace(u'，', u',').split(u',') if x.strip()]


def resolve_categories(meta, cfg, cli_category=None):
    """分类优先级：笔记 front matter > 栏目映射 > 命令行/插件 > 配置默认。"""
    cats = []
    source = u''

    if meta.get('categories'):
        cats = _split_names(meta['categories'])
        source = u'frontmatter.categories'
    elif meta.get('category'):
        cats = _split_names(meta['category'])
        source = u'frontmatter.category'
    elif meta.get(u'分类'):
        cats = _split_names(meta[u'分类'])
        source = u'frontmatter.分类'
    elif meta.get(u'栏目'):
        cmap = cfg.get('category_map') or {}
        mapped = cmap.get(meta[u'栏目'])
        if mapped:
            cats = _split_names(mapped)
            source = u'栏目映射(%s→%s)' % (meta[u'栏目'], mapped)

    if not cats and cli_category:
        cats = _split_names(cli_category)
        source = u'命令行/插件'

    if not cats:
        default_category = cfg.get('default_category') or ''
        if default_category:
            cats = _split_names(default_category)
            source = u'配置默认'

    return cats, source


def guess_title(meta, body, path):
    if meta.get('title'):
        return meta['title']
    for line in body.splitlines():
        m = re.match(r'^#\s+(.+)$', line.strip())
        if m:
            return m.group(1).strip()
    return os.path.splitext(os.path.basename(path))[0]


def strip_first_h1(body, title):
    lines = body.splitlines()
    if lines and re.match(r'^#\s+(.+)$', lines[0].strip()):
        if lines[0].strip()[2:].strip() == title:
            return '\n'.join(lines[1:]).lstrip('\n')
    return body


def _is_remote_or_data(src):
    s = (src or '').strip().lower()
    return (
        s.startswith('http://')
        or s.startswith('https://')
        or s.startswith('data:')
        or s.startswith('//')
    )


def _guess_mime(path):
    mime, _ = mimetypes.guess_type(path)
    if mime and mime.startswith('image/'):
        return mime
    ext = os.path.splitext(path)[1].lower()
    return {
        '.png': 'image/png',
        '.jpg': 'image/jpeg',
        '.jpeg': 'image/jpeg',
        '.gif': 'image/gif',
        '.webp': 'image/webp',
        '.bmp': 'image/bmp',
        '.svg': 'image/svg+xml',
        '.ico': 'image/x-icon',
    }.get(ext, 'image/png')


def _find_vault_root(note_dir):
    cur = note_dir
    for _ in range(12):
        if os.path.isdir(os.path.join(cur, '.obsidian')):
            return cur
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    return None


def resolve_local_image(src, note_path):
    """把相对路径 / Obsidian 附件名解析成磁盘绝对路径。"""
    src = (src or '').strip().strip('"').strip("'")
    if not src or _is_remote_or_data(src):
        return None
    # drop optional #heading / ?query
    src = src.split('#', 1)[0].split('?', 1)[0]
    src = src.replace('/', os.sep).replace('\\', os.sep)

    note_dir = os.path.dirname(os.path.abspath(note_path))
    candidates = [
        os.path.join(note_dir, src),
        os.path.abspath(src) if os.path.isabs(src) else None,
    ]
    vault = _find_vault_root(note_dir)
    if vault:
        candidates.append(os.path.join(vault, src))
        # 相对路径失败时，再按文件名在库里搜一次（附件目录）
        if not any(c and os.path.isfile(c) for c in candidates if c):
            base = os.path.basename(src)
            for root, dirs, files in os.walk(vault):
                dirs[:] = [d for d in dirs if d not in (
                    '.git', '.smart-env', 'node_modules', '.trash'
                )]
                if base in files:
                    candidates.append(os.path.join(root, base))
                    break

    for c in candidates:
        if c and os.path.isfile(c):
            ext = os.path.splitext(c)[1].lower()
            if ext in IMAGE_EXTS:
                return c
    return None


def upload_media(proxy, username, password, local_path):
    data, upload_name = _prepare_image_for_upload(local_path)
    struct = {
        'name': upload_name,
        'type': _guess_mime(upload_name),
        'bits': xmlrpc_client.Binary(data),
    }
    result = proxy.metaWeblog.newMediaObject('1', username, password, struct)
    url = result.get('url') if isinstance(result, dict) else result
    if url and url.startswith('/'):
        url = 'https://gentoogle.com' + url
    return url


def _prepare_image_for_upload(local_path):
    """Compress/resize local image before upload to speed up page loads."""
    name = os.path.basename(local_path)
    with open(local_path, 'rb') as f:
        raw = f.read()
    try:
        from PIL import Image
        try:
            from io import BytesIO
        except ImportError:
            from StringIO import StringIO as BytesIO  # noqa: N814
    except Exception:
        return raw, name

    try:
        im = Image.open(BytesIO(raw))
        im.load()
    except Exception:
        return raw, name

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
            resample = Image.Resampling.LANCZOS
        except AttributeError:
            resample = getattr(Image, 'LANCZOS', Image.ANTIALIAS)
        im = im.resize((nw, nh), resample)

    stem = os.path.splitext(name)[0]
    ext = os.path.splitext(name)[1].lower()
    if ext == '.gif':
        return raw, name

    if im.mode in ('RGBA', 'LA') or (im.mode == 'P' and 'transparency' in getattr(im, 'info', {})):
        bg = Image.new('RGB', im.size, (255, 255, 255))
        rgba = im.convert('RGBA')
        bg.paste(rgba, mask=rgba.split()[-1])
        im = bg
    elif im.mode != 'RGB':
        im = im.convert('RGB')

    out = BytesIO()
    im.save(out, 'JPEG', quality=82, optimize=True)
    data = out.getvalue()
    if len(data) >= len(raw) and max(w, h) <= max_edge:
        return raw, name
    _out(u'  压缩: %s %.0fKB -> %.0fKB' % (name, len(raw) / 1024.0, len(data) / 1024.0))
    return data, stem + '.jpg'


def rewrite_local_images(body, note_path, proxy, username, password):
    """上传本地图并改写 Markdown / wiki / HTML 引用。"""
    cache = {}
    missing = []
    uploaded = []

    def ensure_url(local_src):
        key = local_src
        if key in cache:
            return cache[key]
        path = resolve_local_image(local_src, note_path)
        if not path:
            missing.append(local_src)
            cache[key] = None
            return None
        _out(u'上传图片: %s' % os.path.basename(path))
        url = upload_media(proxy, username, password, path)
        cache[key] = url
        uploaded.append(os.path.basename(path))
        return url

    # ![alt](path)  — skip remote
    def repl_md(m):
        alt, src = m.group(1), m.group(2)
        if _is_remote_or_data(src):
            return m.group(0)
        url = ensure_url(src)
        if not url:
            return m.group(0)
        return u'![%s](%s)' % (alt, url)

    body = re.sub(r'!\[([^\]]*)\]\(([^)\s]+)(?:\s+"[^"]*")?\)', repl_md, body)

    # ![[path]] or ![[path|size]] / ![[path|alias]]
    def repl_wiki(m):
        inner = m.group(1).strip()
        if '|' in inner:
            src, rest = inner.split('|', 1)
            src = src.strip()
            alt = rest.strip()
        else:
            src, alt = inner, os.path.splitext(os.path.basename(inner))[0]
        if _is_remote_or_data(src):
            return m.group(0)
        # wiki image must look like image
        if os.path.splitext(src)[1].lower() not in IMAGE_EXTS:
            # might still be image without ext in vault — try resolve
            pass
        url = ensure_url(src)
        if not url:
            return m.group(0)
        return u'![%s](%s)' % (alt, url)

    body = re.sub(r'!\[\[([^\]]+)\]\]', repl_wiki, body)

    # <img src="...">
    def repl_html(m):
        prefix, quote, src = m.group(1), m.group(2), m.group(3)
        if _is_remote_or_data(src):
            return m.group(0)
        url = ensure_url(src)
        if not url:
            return m.group(0)
        return u'%s%s%s%s' % (prefix, quote, url, quote)

    body = re.sub(
        r'(<img\b[^>]*\bsrc\s*=\s*)([\'"])([^\'"]+)\2',
        repl_html,
        body,
        flags=re.I,
    )

    return body, uploaded, missing


def publish(path, draft=False, category=None, tags=None):
    cfg = load_config()
    endpoint = cfg.get('endpoint', 'https://gentoogle.com/rpc/').rstrip('/') + '/'
    username = cfg['username']
    password = cfg['password']
    default_tags = cfg.get('default_tags', '')

    text = read_markdown(path)
    meta, body = split_frontmatter(text)
    title = guess_title(meta, body, path)
    body = strip_first_h1(body, title)

    cats, cat_source = resolve_categories(meta, cfg, cli_category=category)

    tag_str = tags or meta.get('tags') or meta.get(u'标签') or default_tags or ''

    proxy = xmlrpc_client.ServerProxy(endpoint, allow_none=True)

    # 提醒：分类名必须和后台已有分类一致
    if cats:
        try:
            remote = proxy.metaWeblog.getCategories('1', username, password)
            known = set()
            for c in remote or []:
                for key in ('description', 'categoryName', 'title', 'name'):
                    if c.get(key):
                        val = c.get(key)
                        if isinstance(val, bytes):
                            val = val.decode('utf-8', 'replace')
                        known.add(val)
            unknown = [c for c in cats if c not in known]
            if unknown:
                _out(u'警告: 后台没有这些分类，将不会挂上: %s' % u', '.join(unknown))
                _out(u'可用分类: %s' % u', '.join(sorted(known)))
        except Exception:
            pass

    body, uploaded, missing = rewrite_local_images(
        body, path, proxy, username, password
    )

    struct = {
        'title': title,
        'description': body,
        'categories': cats,
        'mt_markup': 'markdown',
        'mt_keywords': tag_str,
        'wp_slug': meta.get('slug') or meta.get(u'别名') or '',
    }

    publish_flag = not draft
    post_id = proxy.metaWeblog.newPost('1', username, password, struct, publish_flag)
    _out(u'发布成功!')
    _out(u'标题: %s' % title)
    _out(u'文章 ID: %s' % post_id)
    if cats:
        _out(u'分类: %s（来源: %s）' % (u', '.join(cats), cat_source))
    else:
        _out(u'分类: （未指定，可在笔记开头写 分类: 财经）')
    _out(u'格式: Markdown（站点会渲染成网页）')
    if uploaded:
        _out(u'已上传图片: %d 张' % len(uploaded))
    if missing:
        _out(u'未找到本地图片: %s' % u', '.join(missing))
    if draft:
        _out(u'状态: 草稿（可在后台发布）')
    else:
        _out(u'状态: 已发布')
        _out(u'后台: https://gentoogle.com/admin/blog/post/%s/' % post_id)
    return post_id


def main():
    _configure_stdio()
    parser = argparse.ArgumentParser(description=u'Publish Obsidian Markdown to gentoogle.com')
    parser.add_argument('markdown_file', help=u'Path to .md file')
    parser.add_argument('--draft', action='store_true', help=u'Save as draft')
    parser.add_argument('--category', default=None, help=u'Category name (fallback)')
    parser.add_argument('--tags', default=None, help=u'Comma-separated tags')
    args = parser.parse_args()

    path = os.path.abspath(args.markdown_file)
    if not os.path.exists(path):
        _out(u'找不到文件: %s' % path)
        sys.exit(1)
    publish(path, draft=args.draft, category=args.category, tags=args.tags)


if __name__ == '__main__':
    main()
