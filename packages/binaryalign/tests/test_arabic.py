"""Reader policy examples. | marks a sentence start, including with no gap."""

import unittest

from binaryalign.tokenization.arabic import ArabicSurface

SENTENCES = [
    "هَلْ قَرَأْتَ كِتابًا؟ |نعم، قرأتُه؛ وكان رائعًا. |ثم أعدته.",
    "قالت: «هل وصلت؟» |ثم ابتسمت.",
    "قرأتُه،وأعجبني؛فهل قرأتَه؟|نعم!",
    "وصل د. سمير إلى القاهرة. |ثم غادر.",
    "السعر ١٬٢٣٤٫٥٠ ر.س. اليوم.",
    "في 2026، يعمل New York Times على iOS 18.2. |ممتاز!",
    "ذهبَ\tإلى  البيت.",
    "في الساعة ١٢:٣٠، اشتريتُ ٣٫٥ كغ.",
    "الكتابُ\u00a0جديدٌ، والكتابُ قديمٌ.",
    "لماذا؟! |لأنها قالت: «انتظر… قليلاً».",
    "اقرأ الفصل [١، ٢] ثم أجب.",
    "زارَتْ ليلى باريس. |رجعَتْ مساءً.",
    'انتهى الدرس. |"هل فهمت؟" |"نعم!"',
    'قال "كفى!" |ثم خرج.',
    "«أين هو؟»، سأل الطفل. |لم يجبه أحد.",
    "قالت: «أحقًا؟»؛ ثم ضحكت.",
    "سألني (هل أنت جاد؟) قبل الرحيل. |لم أجبه.",
    "قرأت الكتاب (يا للعجب!) مرتين.",
    "ذهبوا (!) إلى المكان نفسه.",
    "«قالت: “لماذا؟”» |ثم سكت.",
    "حقًّا؟.. |نعم، بالتأكيد!",
    "انتظر . . . قليلاً. |لا تتعجل.",
    "لم يصل بعد.. |ثم اتصل بنا.",
    "وبينما كنت... أفكر، دخل أبي.",
    "قال: «لا أدري…» |ثم رحل.",
    "— أين تذهب؟\n|— إلى السوق.",
    "العنوان\n\n|لم تكن هناك شمس.\r\n\r\n|نهاية الفصل",
    "الطريق طويل\nومتعرج. |لكننا وصلنا.",
    "١. افتح الكتاب.\n|٢. اقرأ الدرس.",
    "1. المقدمة\n|2. الخاتمة",
    "كان عمره ١٢. |ثم سافر.",
    "سمعت أ.د. منى تتحدث. |أين د.سامي؟",
    "راجع ص. ٢٥، ج. ٣. |ثم انظر ص ٢٦.",
    "قرأنا عن ج. ر. ر. تولكين. |وكتبنا تقريرًا.",
    "استقبلنا Dr. Smith أمس.",
    "وصل الخبر من U.S.A. اليوم.",
    "المسافة ٣٫٥ كم. |سنمشيها.",
    "راسل a.b+news@example.org. |سنرد اليوم.",
    "افتح https://example.org/a?q=7&b=9. |ثم أغلقه.",
    "زر example.com؟|نعم.",
    "جرب (www.example.org). |ثم عد.",
    "استخدم report.pdf. |أرسله.",
    "أجاب بنعم.[١٢] |ثم تراجع.",
    "أحسنت! 😊 |تابع.",
    "هل وصل؟\u200f |قال نعم.",
    "أجل۔ |كلا۔",
    "سؤال؟ |«أين؟» |هنا.",
    "كتب: ﴿ما هذا؟﴾ |ثم توقّف.",
    "النتيجة ٣:٢، لا ٢:١. |ممتاز.",
    "في عام ٢٠٢٠م. |ثم تغير الوضع.",
    "بدأ العام ١٤٤٥هـ. |أهلاً به.",
    "هذا هو BBLMATH12X. |ما قيمته؟",
    "نعم！ |هل تقصدني？ |ربما。",
    "   فقط كلمات  ",
    "   \n ",
    "",
]
WORDS = [
    ("وبكتابها فسيعطيك كِتَابًا مُهِمًّا", "وبكتابها فسيعطيك كِتَابًا مُهِمًّا"),
    ("قــال: «أَلَّا نذهب؟»", "قــال : « أَلَّا نذهب ؟ »"),
    ("قرأتُه،وأعجبني؛فهل قرأتَه؟نعم!", "قرأتُه ، وأعجبني ؛ فهل قرأتَه ؟ نعم !"),
    ("١٬٢٣٤٫٥٠ 12:45:00 ٣/٤ ۲۰۲۶", "١٬٢٣٤٫٥٠ 12:45:00 ٣/٤ ۲۰۲۶"),
    ("ارتفع ٥٪ وانخفض 4.5%", "ارتفع ٥ ٪ وانخفض 4.5 %"),
    ("في 2024-01-31 من ٥-٧", "في 2024-01-31 من ٥ - ٧"),
    ("ب٣٫٥٠ و٢٥ ال١٠٠", "ب ٣٫٥٠ و ٢٥ ال ١٠٠"),
    ("٣٠كم ٢٠٢٠م ١٤٤٥هـ", "٣٠ كم ٢٠٢٠ م ١٤٤٥ هـ"),
    ("أرض-أرض وCOVID-19", "أرض - أرض وCOVID-19"),
    ("e-mail O’Neil l’été iOS18 1.2.3", "e-mail O’Neil l’été iOS18 1.2.3"),
    ("د.ليلى أ.د. سامر ر.س.", "د. ليلى أ.د. سامر ر.س."),
    ("مرحبا\u200cبكم س\u200dلام", "مرحبا\u200cبكم س\u200dلام"),
    ("أحب 👩🏽‍💻 و🇪🇬 و1️⃣!", "أحب 👩🏽‍💻 و 🇪🇬 و 1️⃣ !"),
    ("تواصل: a.b+1@site.co.uk.", "تواصل : a.b+1@site.co.uk ."),
    ("زر https://example.com/p?q=1، الآن", "زر https://example.com/p?q=1 ، الآن"),
    ("#تعلم_العربية @reader_22", "#تعلم_العربية @reader_22"),
    ("سعره ٣٫٩٩$ فقط.", "سعره ٣٫٩٩ $ فقط ."),
    ("BBLMATH123X،[١٢]", "BBLMATH123X ، [ ١٢ ]"),
    ("﷽ اللَّهُ أَكْبَرُ", "﷽ اللَّهُ أَكْبَرُ"),
    ("ا\u0654حبُّك\u00a0جدًا", "ا\u0654حبُّك جدًا"),
    ("٠١٢،٣٤٥،٦٧٨", "٠١٢ ، ٣٤٥ ، ٦٧٨"),
    ("نعم... لا..", "نعم ... لا .."),
    ("٣:٤٥،ومساءً", "٣:٤٥ ، ومساءً"),
    ("\tأنا  هنا\n", "أنا هنا"),
    ("", ""),
]


def assess(seg):
    bad = []
    for s in SENTENCES:
        expected = [p.strip() for p in s.split("|") if p.strip()]
        actual = seg.split_sents(s.replace("|", ""))
        if expected != actual:
            bad.append((s, actual))
    for s, w in WORDS:
        actual = seg.split_words(s)
        if actual != w.split():
            bad.append((s, actual))
    return bad


class ArabicTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.seg = ArabicSurface()

    def test_policy(self):
        self.assertEqual(assess(self.seg), [])

    def test_second_pass(self):
        for case in [
            "قال: «هل عدت؟» |ثم ابتسم.",
            "«هل عدت؟» سألت أمي. |أجبت بنعم.",
            "تقدم أ. سامر و م. أحمد. |ثم بدأت الجلسة.",
            "السعر ٣ ر.س. |ثم تغير.",
            "أحسنت👏🏽!\n|💡 فكرة؟",
            "انتهت الحكاية. •••",
            "وصلنا.[١، ٢–٤] |ثم عدنا.",
            "العنوان\u2029|النص",
            "قال د. سامر: «أنتظر… لحظة!» |ثم خرج.",
            "يوم ١٢/٣/٢٠٢٤ كان جميلًا. |ثم هطل المطر.",
            "النهاية.\n|— بداية أخرى",
            'قال: "نعم!" |"لماذا؟"',
            "القسم الأول\r\n\r\n|الثاني",
            "هذا كتابٌ.\n|١) اقرأه\n|٢) لخّصه",
        ]:
            self.assertEqual(
                self.seg.split_sents(case.replace("|", "")),
                [s.strip() for s in case.split("|")],
            )
        self.assertEqual(
            self.seg.split_words("https://مثال.إختبار/صفحة؟"),
            ["https://مثال.إختبار/صفحة", "؟"],
        )

    def verify_text(self, text):
        seg = self.seg
        for layer in (seg.token_surface(text), seg.sentence_surface(text)):
            words, gaps = layer.arrays()
            self.assertEqual(
                layer.leading + "".join(w + g for w, g in zip(words, gaps)), text
            )
            self.assertFalse(layer.leading.strip())
            self.assertTrue(all(not g.strip() for g in gaps))
        words = seg.split_words(text)
        sents = seg.split_sents(text)
        self.assertEqual(seg.split_sents_punct(text), sents)
        self.assertEqual([w for s in sents for w in seg.split_words(s)], words, text)
        doc = seg.nlp(text)
        self.assertEqual(doc.text, text)
        self.assertEqual([t.text for t in doc if not t.is_space], words)
        self.assertEqual([s.text.strip() for s in doc.sents if s.text.strip()], sents)

    def test_round_trip(self):
        for text in (
            [s.replace("|", "") for s in SENTENCES]
            + [s for s, _ in WORDS]
            + ["د.\n\nأحمد", "  \t\r\n", "  س؟نعم!  \r\n\r\n\tهنا  "]
        ):
            self.verify_text(text)
        self.assertEqual(
            self.seg.split_par_sents("س؟نعم!\r\n\r\nممتاز۔"),
            [["س؟", "نعم!"], ["ممتاز۔"]],
        )

    def test_random_inputs(self):
        import random

        r = random.Random(4)
        alphabet = [
            "  ",
            "د.",
            "أ.",
            "س",
            "🇪🇬",
            "!",
            "\u200f",
            "١.",
            "؟",
            "...",
            "\t",
            "\r",
            "\n",
            "\n\n",
            "ﷺ",
            "é",
            "أ",
            "😊",
            "٣٫٤",
            "،",
            "؛",
            ".",
            ")",
            "(",
            '"',
            "—",
            "\u200c",
            "a",
            "\u064b",
            "ع",
            "ٱ",
            "\u06dd",
            "ُ",
            "\u200b",
            "[12]",
        ]
        for _ in range(4000):
            self.verify_text("".join(r.choices(alphabet, k=r.randrange(1, 30))))

    def test_long_inputs(self):
        for s in (
            "ك" * 40000,
            "." * 40000,
            "1." * 12000,
            "أهلا؟" * 2000,
            "-" * 10000,
            "\t" * 40000,
        ):
            self.verify_text(s)

    def test_eras_and_initials(self):
        for text in [
            "عام ٤٤ ق.م اغتيل قيصر.",
            "في القرن الخامس ق. م تقريبًا.",
            "عام ٥٠٠ ق.م. تقريبًا.",
            "جاء خالد ز. علي إلى الاجتماع.",
        ]:
            self.assertEqual(self.seg.split_sents(text), [text])
        self.assertEqual(
            self.seg.split_sents("عام ٥٠٠ ق.م. ثم غادروا."),
            ["عام ٥٠٠ ق.م.", "ثم غادروا."],
        )

    def test_quoted_speech_and_stage_directions(self):
        for t in [
            "قال لي: «أين أنت؟» |قال ذلك وهو يضحك.",
            "«أين أنت؟» قال أبي.",
            "قف! ... |لا تتحرك ... |(يدخل الحارس) ... |أمسكه.",
            "قال ... (بعد صمت) إنه آسف.",
        ]:
            self.assertEqual(
                self.seg.split_sents(t.replace("|", "")),
                [s.strip() for s in t.split("|")],
            )

    def test_ellipsis(self):
        for case in [
            "لقد غاب طويلًا ... |فمتى يعود؟",
            "انتظرت… |هل تأخر؟",
            "تساءلت... لماذا غاب.",
            "لم أعرف ... كيف أجيب، هل تعرف أنت؟",
            "أريد أن ... أقول شيئًا.",
        ]:
            self.assertEqual(
                self.seg.split_sents(case.replace("|", "")),
                [s.strip() for s in case.split("|")],
            )

    def test_transliterated_letters(self):
        for text in [
            "قالت سي.إن.إن اليوم.",
            "محطة بي. بي. سي تعمل.",
            "ذكرت وكالتا أسوشيتد برس وسي.بي.إس ذلك.",
        ]:
            self.assertEqual(self.seg.split_sents(text), [text])
        self.assertEqual(
            self.seg.split_sents("غادر علي. بيته قريب."), ["غادر علي.", "بيته قريب."]
        )
