import asyncio
import unittest

import httpx

from app.services import evidence_service as ev


class EvidenceUrlTests(unittest.TestCase):
    def test_supported_hosts_map_to_fixed_raw_urls(self):
        cases = {
            "https://github.com/owner/repo": "https://raw.githubusercontent.com/owner/repo/HEAD/README.md",
            "https://github.com/owner/repo/tree/main/src": "https://raw.githubusercontent.com/owner/repo/HEAD/README.md",
            "https://huggingface.co/Qwen/Qwen3-8B": "https://huggingface.co/Qwen/Qwen3-8B/raw/main/README.md",
            "https://huggingface.co/spaces/org/demo": "https://huggingface.co/spaces/org/demo/raw/main/README.md",
            "https://huggingface.co/datasets/org/data": "https://huggingface.co/datasets/org/data/raw/main/README.md",
        }
        for src, expected in cases.items():
            self.assertEqual(ev.evidence_url_for(src, ""), expected, src)

    def test_unsupported_or_suspicious_urls_are_ignored(self):
        for src in (
            "https://evil.example/owner/repo",
            "http://169.254.169.254/latest/meta-data",
            "https://github.com/owner",
            "https://huggingface.co/papers/2401.00001",
            "https://github.com/own%2Fer/repo",
            "not a url",
        ):
            self.assertIsNone(ev.evidence_url_for(src, ""), src)

    def test_pick_prefers_github_then_hf(self):
        item = {"project_links": [
            {"kind": "website", "url": "https://foo.dev"},
            {"kind": "huggingface", "url": "https://huggingface.co/a/b"},
            {"kind": "github", "url": "https://github.com/c/d"},
        ]}
        self.assertEqual(ev.pick_evidence_link(item), "https://raw.githubusercontent.com/c/d/HEAD/README.md")
        self.assertIsNone(ev.pick_evidence_link({"project_links": [{"kind": "website", "url": "https://foo.dev"}]}))


class CleanReadmeTests(unittest.TestCase):
    def test_strips_front_matter_images_html_and_code(self):
        raw = (
            "---\nlicense: apache-2.0\ntags: [x]\n---\n"
            "# Fast Agent\n![badge](https://img.shields.io/x.svg) <img src='a.png'>\n"
            "Runs on **8GB VRAM**. See [docs](https://x.dev).\n```bash\npip install x\n```\nDone."
        )
        out = ev.clean_readme(raw)
        self.assertNotIn("license", out)
        self.assertNotIn("shields", out)
        self.assertNotIn("<img", out)
        self.assertNotIn("pip install", out)
        self.assertIn("Fast Agent", out)
        self.assertIn("docs", out)
        self.assertIn("8GB VRAM", out)

    def test_excerpt_is_bounded(self):
        self.assertLessEqual(len(ev.clean_readme("word " * 5000)), ev.EXCERPT_CHARS)


class FetchTests(unittest.TestCase):
    def test_fetch_excerpt_handles_ok_and_errors(self):
        def handler(request):
            if "missing" in request.url.path:
                return httpx.Response(404)
            return httpx.Response(200, text="# Title\nHello world")

        async def run():
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
                ok = await ev._fetch_excerpt(client, "https://raw.githubusercontent.com/a/b/HEAD/README.md")
                missing = await ev._fetch_excerpt(client, "https://raw.githubusercontent.com/a/missing/HEAD/README.md")
            return ok, missing

        ok, missing = asyncio.run(run())
        self.assertEqual(ok, "Title Hello world")
        self.assertEqual(missing, "")

    def test_hn_comments_excerpt_extracts_top_practitioner_comments(self):
        def handler(request):
            return httpx.Response(
                200,
                json={
                    "children": [
                        {"text": "<p>We tested this in production and cut latency by 42% on A100 GPUs.</p>"},
                        {"text": "short"},
                        {"text": "Great writeup &mdash; note that Q4 quantization needs flash attention enabled."},
                    ]
                },
            )

        async def run():
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
                return await ev._fetch_hn_comments_excerpt(client, "50676390")

        out = asyncio.run(run())
        self.assertIn("HN 高赞评论:", out)
        self.assertIn("cut latency by 42%", out)
        self.assertIn("Q4 quantization", out)
        self.assertNotIn("<p>", out)


if __name__ == "__main__":
    unittest.main()
