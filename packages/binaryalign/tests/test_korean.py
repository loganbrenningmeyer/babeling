import os
import unittest
from pathlib import Path
from unicodedata import normalize

from binaryalign.tokenization.korean import KoreanSurface


class KoreanTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.seg = KoreanSurface()

    def check_text(self, text):
        doc = self.seg.nlp(text)
        self.assertEqual(doc.text, text)
        for surface in (self.seg.token_surface(text), self.seg.sentence_surface(text)):
            words, gaps = surface.arrays()
            self.assertEqual(surface.leading + "".join(w + g for w, g in zip(words, gaps)), text)
            self.assertTrue(all(not gap or gap.isspace() for gap in gaps))
        self.assertEqual([(t.idx, t.text) for t in doc if not t.is_space],
                         [(a, text[a:b]) for a, b in self.seg.token_surface(text).spans])
        self.assertEqual([s.text.strip() for s in doc.sents if s.text.strip()],
                         self.seg.split_sents(text))

    def test_tokens(self):
        for text, expected in [
            ("책을 읽었어요.", "책을 읽었어요 ."),
            ("서울大에서 K-pop을 봤다!", "서울大에서 K-pop을 봤다 !"),
            ("책 책  책", "책 책 책"),
            ("#서울 ㅋㅋㅋ👩🏽‍💻👍", "#서울 ㅋㅋㅋ 👩🏽‍💻 👍"),
            ("3.14%와 1,200원, 09:30까지", "3.14 % 와 1,200원 , 09:30까지"),
            ("v1.2.3과 BBLMATH12X를", "v1.2.3과 BBLMATH12X 를"),
            ("test+ko@example.org https://example.org/a.", "test+ko@example.org https://example.org/a ."),
            ("안녕하세요", "안녕하세요"),
            (normalize("NFD", "한글입니다"), normalize("NFD", "한글입니다")),
        ]:
            with self.subTest(text=text):
                self.check_text(text)
                self.assertEqual(self.seg.tokenize_with_spaces(text)[0], expected.split())

    def test_sentences(self):
        for parts in [
            ["“왜?”라고 물었다.", "「몰라!」", "돌아섰다."],
            ["“글쎄…”", "다시 생각했다."],
            ["말했다.[12]", "또 말했다."],
            ["어디야?!🙂", "여기。", "알겠어！"],
            ["아드난 Z. 아민은 말했다.", "취재가 끝났다."],
            ["2026. 12. 21. 오전 9시 30분에 만나요.", "네."],
            ["오늘은 2026. 12. 21.이다.", "네."],
            ["홈페이지 example.com에서 보세요.", "끝."],
            ["1. 준비물\n", "2. 만드는 법"],
            ["제목\r\n\r\n", "다음 문단"],
            ["오후 3:15에 와.", "늦지 마!"],
        ]:
            with self.subTest(parts=parts):
                text = "".join(parts)
                self.check_text(text)
                self.assertEqual(self.seg.split_sents(text), [p.strip() for p in parts])

    def test_pagination(self):
        paragraphs = ["책을 읽었어요.  또 읽었어요.", "「책을？」", "책을 읽었어요."] * 10
        pages = self.seg.split_pages("\r\n\r\n".join(paragraphs), max_chars=45)
        self.assertGreater(len(pages), 1)
        self.assertEqual([p for page in pages for p in self.seg.split_pars(page)], paragraphs)
        for page in pages:
            self.check_text(page)

    def test_round_trip(self):
        for text in ["", "  ", "\t서울\u3000서울\r\n서울.  부산.\n",
                     "한글과 العربية, 漢字.\u00a0다음!", "가" * 12000,
                     "읽어요. " * 500]:
            self.check_text(text)

    @unittest.skipUnless(os.getenv("KOREAN_PUD"), "optional Korean PUD file")
    def test_pud(self):
        samples = [line.removeprefix("# text = ") for line in
                   Path(os.environ["KOREAN_PUD"]).read_text().splitlines()
                   if line.startswith("# text = ")]
        self.assertTrue(samples)
        for first, second in zip(samples, samples[1:]):
            if first.endswith((".", "?", "!")):
                self.assertEqual(self.seg.split_sents(first + " " + second), [first, second])
        for text in samples:
            with self.subTest(text=text):
                self.check_text(text)
                self.assertEqual(self.seg.split_sents(text), [text])
