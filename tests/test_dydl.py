# -*- coding: utf-8 -*-
"""dydl 单元测试：不联网，只测纯逻辑部分。"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from dydl.cli import (  # noqa: E402
    build_name,
    cand,
    find_target,
    human_size,
    norm_url,
    parse_bugpk,
    parse_generic,
    parse_xingzhige,
    qrank,
    rank,
    sanitize,
)

SHARE_TEXT = (
    "把这个1.79 复制打开抖音，看看【栗学剪辑的作品】粗剪一下 # 剪辑 # 卡点 "
    "https://v.douyin.com/qZtfMugyXRQ/ odA:/ 07/11 :3pm k@c.nd"
)

BUGPK_JSON = {
    "code": 200,
    "data": {
        "type": "video",
        "title": "粗剪一下 #剪辑 #卡点",
        "desc": "粗剪一下 #剪辑 #卡点",
        "author": {"name": "栗学剪辑", "id": "3014190899661562"},
        "cover": "https://p3.douyinpic.com/cover.jpeg",
        "url": "https://v3-kefu.douyinvod.com/aa/bb/video/tos/cn/x/?a=6920&br=1040&mime_type=video_mp4",
        "quality": "original",
        "duration": 14.034,
        "music": {"title": "Cedar Shed", "author": "DJMANQUES", "url": "https://sf6/music.mp3"},
        "video_backup": [
            {
                "label": "standard_h264|576p|1296535|h264",
                "quality": "576p",
                "url": "https://v11-o.douyinvod.com/cc/dd/video/tos/cn/y/?br=721&mime_type=video_mp4",
                "bit_rate": 1296535,
                "width": 864,
                "height": 576,
                "size": 1296535,
                "codec": "h264",
            }
        ],
        "images": [],
        "extra": {"aweme_id": "7685338828194882789", "statistics": {"digg_count": 134121}},
    },
}

XZG_JSON = {
    "code": 0,
    "data": {
        "jx": {"url": "https://v.douyin.com/qZtfMugyXRQ/", "item_id": "7685338828194882789", "type": "视频"},
        "author": {"name": "栗学剪辑", "uid": "60158027598"},
        "stat": {"like": 134121, "comment": 686, "aweme_id": "7685338828194882789"},
        "item": {
            "title": "粗剪一下 #剪辑 #卡点",
            "cover": "https://p95/cover.jpeg",
            "url": "https://v5-bjtc-cold.douyinvod.com/ee/ff/video/tos/cn/z/mime_type=video_mp4",
            "quality": "1080p",
            "fps": 30,
            "bitrate": "991.22kbps",
            "codec": "bytevc1",
            "duration": 14.034,
            "size": 1738854,
            "height": 1080,
            "width": 1620,
            "ury": "https://api-play-hl.amemv.com/aweme/v1/play/?video_id=v1e00fgi&ratio=540p",
        },
    },
}


class TestFindTarget(unittest.TestCase):
    def test_share_text(self):
        raw, kind = find_target(SHARE_TEXT)
        self.assertEqual(kind, "url")
        self.assertEqual(raw, "https://v.douyin.com/qZtfMugyXRQ/")

    def test_short_link(self):
        self.assertEqual(find_target("https://v.douyin.com/abc_DEF-1/")[0],
                         "https://v.douyin.com/abc_DEF-1/")

    def test_long_video_url(self):
        raw, kind = find_target("https://www.douyin.com/video/7685338828194882789?previous_page=app")
        self.assertEqual(kind, "url")
        self.assertIn("7685338828194882789", raw)

    def test_bare_id(self):
        raw, kind = find_target("7685338828194882789")
        self.assertEqual((raw, kind), ("7685338828194882789", "id"))

    def test_garbage(self):
        self.assertEqual(find_target("今天天气不错"), ("", ""))

    def test_trailing_punct_stripped(self):
        raw, _ = find_target("看这个 https://v.douyin.com/qZtfMugyXRQ/，很好")
        self.assertEqual(raw, "https://v.douyin.com/qZtfMugyXRQ/")


class TestTextHelpers(unittest.TestCase):
    def test_norm_url(self):
        self.assertEqual(norm_url("//v.douyin.com/x/"), "https://v.douyin.com/x/")

    def test_sanitize_illegal_chars(self):
        self.assertEqual(sanitize('a/b\\c:d*e?f"g<h>i|j'), "a_b_c_d_e_f_g_h_i_j")

    def test_sanitize_strips_hashtags_and_emoji(self):
        out = sanitize("粗剪一下 #剪辑 #卡点 🔥🔥 视频")
        self.assertNotIn("#", out)
        self.assertNotIn("🔥", out)
        self.assertTrue(out.startswith("粗剪一下"))

    def test_sanitize_empty_and_limit(self):
        self.assertEqual(sanitize(""), "douyin")
        self.assertLessEqual(len(sanitize("啊" * 300, 120)), 120)

    def test_human_size(self):
        self.assertEqual(human_size(512), "512B")
        self.assertEqual(human_size(2048), "2.00KB")
        self.assertEqual(human_size(1868967), "1.78MB")
        self.assertEqual(human_size("bad"), "-")

    def test_build_name(self):
        info = {"author": "栗学剪辑", "title": "粗剪一下 #剪辑"}
        name = build_name(info, "7685338828194882789", None)
        self.assertIn("栗学剪辑", name)
        self.assertIn("7685338828194882789", name)
        self.assertNotIn("#", name)
        self.assertEqual(build_name(info, "1", "自定名"), "自定名")


class TestCandidates(unittest.TestCase):
    def test_br_parsed_from_cdn_url(self):
        c = cand("https://x.douyinvod.com/a?br=1040&mime_type=video_mp4", "original")
        self.assertEqual(c["bitrate"], 1_040_000)

    def test_kbps_bitrate(self):
        c = cand("https://x/a.mp4", "1080p", bitrate="991.22kbps")
        self.assertEqual(c["bitrate"], 991_220)

    def test_height_from_quality_label(self):
        self.assertEqual(cand("https://x/a.mp4", "720p")["height"], 720)

    def test_qrank_ordering(self):
        self.assertGreater(qrank("original", 0), qrank("1080p", 1080))
        self.assertGreater(qrank("1080p", 1080), qrank("720p", 720))
        self.assertLess(qrank("original", 0, "bugpk:backup"), qrank("576p", 576, "bugpk:main"))

    def _pool(self):
        return [
            cand("https://m.mp4?br=1040", "original", source="bugpk:main"),
            cand("https://b.mp4?br=721", "576p", 576, 864, 1296535, 1296535, "h264", "bugpk:backup"),
        ]

    def test_rank_best_prefers_original(self):
        self.assertEqual(rank(self._pool(), "best")[0]["source"], "bugpk:main")

    def test_rank_720_drops_original(self):
        out = rank(self._pool(), "720")
        self.assertEqual([c["quality"] for c in out], ["576p"])

    def test_rank_540_falls_back_to_smallest(self):
        out = rank(self._pool(), "540")
        self.assertEqual(out[0]["quality"], "576p")

    def test_rank_dedupes_urls(self):
        pool = self._pool() + [dict(self._pool()[0])]
        self.assertEqual(len(rank(pool, "best")), 2)


class TestParsers(unittest.TestCase):
    def test_parse_bugpk(self):
        info = parse_bugpk(BUGPK_JSON)
        self.assertEqual(info["author"], "栗学剪辑")
        self.assertEqual(info["item_id"], "7685338828194882789")
        self.assertEqual(len(info["candidates"]), 2)
        self.assertEqual(info["candidates"][0]["quality"], "original")
        self.assertEqual(info["music"]["title"], "Cedar Shed")
        self.assertEqual(info["statistics"]["digg_count"], 134121)

    def test_parse_xingzhige(self):
        info = parse_xingzhige(XZG_JSON)
        self.assertEqual(info["item_id"], "7685338828194882789")
        self.assertEqual(info["candidates"][0]["height"], 1080)
        self.assertEqual(info["candidates"][0]["codec"], "bytevc1")
        self.assertTrue(any(c["source"].endswith("ury") for c in info["candidates"]))

    def test_parse_generic_walks_nested(self):
        data = {"anything": [{"deep": {"play": "https://v1.douyinvod.com/x/video/tos/cn/a?mime_type=video_mp4"}}]}
        info = parse_generic(data, "weird")
        self.assertEqual(len(info["candidates"]), 1)
        self.assertIn("douyinvod", info["candidates"][0]["url"])

    def test_end_to_end_ranking_from_bugpk(self):
        info = parse_bugpk(BUGPK_JSON)
        best = rank(info["candidates"], "best")[0]
        self.assertEqual(best["source"], "bugpk:main")


if __name__ == "__main__":
    unittest.main(verbosity=2)


class TestI18n(unittest.TestCase):
    """Language catalogue and ARG resolution."""

    def setUp(self):
        import os
        self._env = {k: os.environ.get(k) for k in ("DYDK_LANG", "LC_ALL", "LANG")}
        for k in self._env:
            os.environ.pop(k, None)
        from dydl import i18n
        self.i18n = i18n
        i18n.set_lang("en")

    def tearDown(self):
        import os
        for k, v in self._env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.i18n.set_lang("en")

    def test_every_message_has_both_languages(self):
        for key, entry in self.i18n.MESSAGES.items():
            self.assertIn("en", entry, key)
            self.assertIn("zh", entry, key)
            self.assertTrue(entry["en"], key)
            self.assertTrue(entry["zh"], key)

    def test_placeholders_match_across_languages(self):
        import string
        fmt = string.Formatter()
        for key, entry in self.i18n.MESSAGES.items():
            names = {
                lang: {f for _, f, _, _ in fmt.parse(text) if f}
                for lang, text in entry.items()
            }
            self.assertEqual(names["en"], names["zh"], f"placeholder mismatch in {key}")

    def test_explicit_language_selection(self):
        self.assertEqual(self.i18n.set_lang("en"), "en")
        self.assertEqual(self.i18n.lang(), "en")
        self.assertEqual(self.i18n.t("no_target_input"), "No Douyin link or video ID found in the input")
        self.assertEqual(self.i18n.set_lang("zh"), "zh")
        self.assertIn("抖音链接", self.i18n.t("no_target_input"))

    def test_auto_detection_from_env(self):
        import os
        os.environ["LANG"] = "zh_CN.UTF-8"
        self.assertEqual(self.i18n.set_lang("auto"), "zh")
        os.environ["LANG"] = "en_US.UTF-8"
        self.assertEqual(self.i18n.set_lang("auto"), "en")
        os.environ["DYDK_LANG"] = "zh"
        self.assertEqual(self.i18n.set_lang("auto"), "zh")
        os.environ["DYDK_LANG"] = "en"
        self.assertEqual(self.i18n.set_lang("auto"), "en")

    def test_missing_key_does_not_raise(self):
        self.assertEqual(self.i18n.t("nope_not_a_key"), "nope_not_a_key")

    def test_formatting(self):
        self.i18n.set_lang("en")
        self.assertIn("bugpk", self.i18n.t("parse_source", name="bugpk"))
        self.assertTrue(self.i18n.help_text("help_out"))


SHARE_HTML = (
    '<html><script>window._ROUTER_DATA = '
    '{"loaderData":{"video_(id)/page":{"videoInfoRes":{"item_list":[{'
    '"aweme_id":"7719750178051427953","desc":"一只虾逃出了中国美术史\\n#标签",'
    '"author":{"nickname":"第零帧"},'
    '"video":{"width":1888,"height":1072,"duration":45542,'
    '"play_addr":{"uri":"v1e00fgi0000dch0rofog65mon7vibr0",'
    '"url_list":["https://aweme.snssdk.com/aweme/v1/playwm/?video_id=v1e00fgi0000dch0rofog65mon7vibr0"]},'
    '"cover":{"url_list":["https://p3.douyinpic.com/cover.jpeg"]}},'
    '"images":[],"music":{"title":"BGM","author":"ART","play_url":{"url_list":["https://sf6/music.mp3"]}},'
    '"statistics":{"digg_count":111}}]}}}}}'
    ';</script></html>'
)


class TestShareResolver(unittest.TestCase):
    def test_parse_share_html(self):
        from dydl.cli import parse_share_html
        info = parse_share_html(SHARE_HTML)
        self.assertEqual(info["item_id"], "7719750178051427953")
        self.assertEqual(info["author"], "第零帧")
        self.assertEqual(info["duration"], 45.542)
        self.assertEqual(info["cover"], "https://p3.douyinpic.com/cover.jpeg")
        self.assertEqual(info["music"]["title"], "BGM")
        self.assertEqual(info["statistics"]["digg_count"], 111)
        self.assertEqual(len(info["candidates"]), 3)

    def test_share_candidates_shape(self):
        from dydl.cli import parse_share_html
        info = parse_share_html(SHARE_HTML)
        c = info["candidates"][0]
        self.assertEqual(c["quality"], "1080p")
        self.assertEqual(c["height"], 1072)          # source height caps the label
        self.assertEqual(c["source"], "share:1080p")
        self.assertIn("ratio=1080p", c["url"])
        self.assertEqual(c["referer"], "")           # play-API CDN rejects Referer
        self.assertTrue(all(x["referer"] == "" for x in info["candidates"]))

    def test_parse_share_html_requires_router_data(self):
        from dydl.cli import parse_share_html
        with self.assertRaises(ValueError):
            parse_share_html("<html>captcha shell</html>")

    def test_share_note_url_is_recognized(self):
        raw, kind = find_target("https://www.iesdouyin.com/share/note/7717936093664909170/")
        self.assertEqual(kind, "url")
        self.assertIn("share/note/7717936093664909170", raw)
