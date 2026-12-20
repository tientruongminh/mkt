"""Discover PDF/HTML links on explicitly configured public listing pages."""
import re
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser
from urllib.error import HTTPError
from urllib.request import build_opener

from bs4 import BeautifulSoup

from mi.collector import history
from mi.collector.web_discovery import _read
from mi.intake.intake import normalise_url
from mi.retrieval.fetcher import PublicRedirects
from mi.retrieval.public_url import check_public_url


def _fold(text):
    from mi.reference.entities import folded
    return folded(text or '')


def discover(ctx):
    links, pages = {}, []
    configured = ctx.settings.get('collector', {}).get('monitor_pages', [])
    for item in configured:
        item = {'url': item} if isinstance(item, str) else item
        url = normalise_url(item['url'])
        history.observe(ctx, item, kind='listing')
        if not history.eligible(ctx, {'url': url}):
            continue
        try:
            check_public_url(url)
            opener = build_opener(PublicRedirects(ctx, url, allow_public_redirects=True))
            rules = RobotFileParser()
            try:
                raw, _ = _read(opener, urljoin(url, '/robots.txt'), 256000)
                rules.parse(raw.decode('utf-8', errors='replace').splitlines())
                if not rules.can_fetch('MarketIntelligencePilot', url):
                    raise ValueError('robots_disallowed')
            except HTTPError as exc:
                if exc.code not in {404, 410}:
                    raise
            raw, final = _read(opener, url, 4000000)
            soup = BeautifulSoup(raw, 'html.parser')
            for node in soup(['script', 'style', 'nav', 'footer']):
                node.decompose()
            count = 0
            for node in soup.select(item.get('link_selector', 'a[href]')):
                if not node.get('href'):
                    continue
                try:
                    target = normalise_url(urljoin(final, node['href']))
                except ValueError:
                    continue
                if target == url:
                    continue
                if not item.get('allow_external', False) and urlsplit(target).hostname != urlsplit(final).hostname:
                    continue
                if re.search(r'\.(?:css|js|png|jpg|jpeg|gif|svg|zip|mp4)(?:\?|$)', target, re.I):
                    continue
                if item.get('include_pattern') and not re.search(item['include_pattern'], target):
                    continue
                image = node.find('img')
                title = (node.get_text(' ', strip=True) or node.get('title')
                         or (image.get('alt') or image.get('title') if image else '') or '').strip()
                # Topic pages also list unrelated "most read" stories: keep links whose title names the subject.
                if item.get('title_pattern') and not re.search(item['title_pattern'], _fold(title + ' ' + target)):
                    continue
                if urlsplit(target).hostname == urlsplit(url).hostname and rules.mtime() and not rules.can_fetch('MarketIntelligencePilot', target):
                    continue
                if target in links:          # image link first, text link later: keep the readable title
                    if title and not links[target]['title']:
                        links[target]['title'] = title
                        ctx.store.put_record('web_search_sources', target, dict(links[target], provenance='configured_public_listing'))
                    continue
                row = {'url': target, 'title': title, 'discovery_url': url}
                for key in ('company_id', 'search_kind'):
                    if item.get(key):
                        row[key] = item[key]
                links[target] = row
                ctx.store.put_record('web_search_sources', target, dict(row, provenance='configured_public_listing'))
                count += 1
                if count >= int(item.get('max_links', 100)):
                    break
            history.checked(ctx, url, 'checked', links_found=count)
            pages.append({'url': url, 'outcome': 'read', 'links_found': count})
        except Exception as exc:
            history.checked(ctx, url, 'error', error=type(exc).__name__)
            pages.append({'url': url, 'outcome': 'error', 'error': type(exc).__name__})
    return list(links.values()), pages
