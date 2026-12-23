import json
import unittest
from html.parser import HTMLParser
from unittest.mock import patch
from xml.etree import ElementTree

from app import app


class Metadata(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.links = []
        self.canonical = []
        self.meta = {}
        self.heading_count = 0
        self.title = ""
        self.schema = ""
        self.capture = None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "a":
            self.links.append(attrs.get("href"))
        if tag == "link" and attrs.get("rel") == "canonical":
            self.canonical.append(attrs["href"])
        if tag == "meta":
            self.meta[attrs.get("property", attrs.get("name"))] = attrs.get("content")
        if tag == "h1":
            self.heading_count += 1
        if tag == "title":
            self.capture = "title"
        if tag == "script" and attrs.get("type") == "application/ld+json":
            self.capture = "schema"

    def handle_data(self, data):
        if self.capture:
            setattr(self, self.capture, data)

    def handle_endtag(self, tag):
        if tag in ("title", "script"):
            self.capture = None


class SearchTests(unittest.TestCase):
    def test_discovery(self):
        client = app.test_client()
        base = "https://mf-24.onrender.com"
        with patch.dict(app.config, SITE_URL=base):
            robots = client.get("/robots.txt").text
            self.assertIn(f"Sitemap: {base}/sitemap.xml", robots)
            xml = ElementTree.fromstring(client.get("/sitemap.xml").data)
            urls = [loc.text for loc in xml.findall(".//{*}loc")]
            self.assertEqual(len(set(urls)), 12)
            self.assertEqual(len(urls), 12)
            home = Metadata(client.get("/").text)
            self.assertIn("google-site-verification", home.meta)
            titles = set()
            descriptions = set()
            for url in urls:
                with self.subTest(url=url):
                    self.assertTrue(url.startswith(base + "/"))
                    path = url[len(base):]
                    self.assertIn(path, home.links)
                    response = client.get(path, headers={"Host": "alternate.example"})
                    self.assertEqual(response.status_code, 200)
                    page = Metadata(response.text)
                    titles.add(page.title)
                    descriptions.add(page.meta["description"])
                    self.assertEqual(page.heading_count, 1)
                    self.assertEqual(page.canonical, [url])
                    self.assertEqual(page.meta["og:url"], url)
                    self.assertEqual(json.loads(page.schema)["url"], url)
            self.assertEqual(len(titles), 12)
            self.assertEqual(len(descriptions), 12)
            self.assertEqual(client.get("/healthz").headers["X-Robots-Tag"], "noindex")
