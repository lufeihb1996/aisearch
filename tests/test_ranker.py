import unittest

from app.services.ranker_service import is_chinese_post


class ChinesePostTests(unittest.TestCase):
    def test_chinese_posts_are_detected(self):
        self.assertTrue(is_chinese_post("刚刚开源了一个本地跑的视频生成模型，12G 显存就能用，效果很惊艳 https://github.com/a/b"))
        self.assertTrue(is_chinese_post("Qwen3 发布了，推理速度提升三倍，已经可以在 HuggingFace 下载"))
        self.assertTrue(is_chinese_post("short", lang="zh"))
        self.assertTrue(is_chinese_post("short", lang="zh-tw"))

    def test_other_languages_are_kept(self):
        self.assertFalse(is_chinese_post("Introducing a new open-weights video model that runs on 12GB VRAM"))
        self.assertFalse(is_chinese_post("新しい動画生成モデルを公開しました。ローカルで動きます"))  # Japanese
        self.assertFalse(is_chinese_post("새로운 오픈소스 모델 공개 중국어 한자"))  # Korean
        self.assertFalse(is_chinese_post("Huge drop from the 通义 team: Qwen3 is out with open weights and Apache license"))
        self.assertFalse(is_chinese_post("Great thread\n\n[引用原帖]: new model release"))
        self.assertFalse(is_chinese_post("", lang="en"))


if __name__ == "__main__":
    unittest.main()
