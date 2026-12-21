import unittest
from itertools import permutations

from audit_catalog_translations import LANG, scan


class TranslationAuditTest(unittest.TestCase):
    def test_all_directions_accept_plain_text(self):
        words = dict(ar='مرحبا.', ja='こんにちは。', ko='안녕하세요.', en='Hello.', de='Hallo.', it='Ciao.', fr='Bonjour.', es='Hola.')
        for a, b in permutations(LANG, 2):
            self.assertEqual(list(scan([words[a]], [words[b]], a, b)), [])

    def test_eyes_and_dialogue(self):
        src = ['»Sie hatte große Augen.', 'Die hätten Sie sehen sollen.', 'Wie schön!«']
        tgt = ['«Aveva occhi grandi.', 'Avrebbe dovuto vederla.»', 'Che belli!']
        self.assertEqual({finding[1] for finding in scan(src, tgt, 'de', 'it')},
                         {'Possible pronoun number change', 'Possible early dialogue close'})
        tgt[1:] = ['Avrebbe dovuto vederli.', 'Che belli!»']
        self.assertEqual(list(scan(src, tgt, 'de', 'it')), [])

    def test_scope_and_morphology(self):
        src = ['Nicht alle gingen.', 'Nur zwei gingen.', 'Fast aufgehört.']
        tgt = ['Nobody left.', 'Two left.', 'He stopped.']
        self.assertEqual([row[1] for row in scan(src, tgt, 'de', 'en')],
                         ['Negation scope', 'Possible dropped only', 'Almost versus completed action'])
        self.assertEqual(list(scan(['Nur zwei gingen.'], ['Just two left.'], 'de', 'en')), [])
        for bad in ('vollimo', 'vollemmo'):
            self.assertEqual(list(scan(['No quisimos.'], ['Non '+bad+'.'], 'es', 'it'))[0][1], 'Italian verb form')
        self.assertFalse(list(scan(['No quisimos.'], ['Non volemmo.'], 'es', 'it')))

    def test_repetition_and_source_exceptions(self):
        sentence = 'Le voyageur prit son chapeau puis ouvrit la porte avant de sortir.'
        sources = ['He was troubled by her story.', 'She had already disappeared.']
        def issues(src, tgt):
            return [row[1] for row in scan(src, tgt, 'en', 'fr')]
        self.assertIn('Repeated translation across sentences', issues(sources, [sentence, sentence.upper()]))
        self.assertIn('Shared passage across translations', issues(sources, [sentence, sentence+' Enfin.']))
        self.assertIn('Repeated passage within sentence', issues(sources[:1], [sentence+' '+sentence]))
        self.assertEqual(issues(sources[:1]*2, [sentence]*2), [])
        self.assertEqual(issues(['Yes.', 'Of course.'], ['Oui.', 'Oui.']),
                         ['Repeated translation across sentences'])
        self.assertEqual(issues(sources[:1], ['…']), ['Empty translation'])
        copied = ['She had never seen a place so quiet.']
        self.assertEqual(issues(copied, copied), ['Source copied verbatim'])

    def test_paragraph_coverage_and_displaced_anchors(self):
        src = ['In Paris Alice wrote down everything she had seen that morning in 1897.', 'Really?']
        tgt = ['—', 'Vraiment ? À Paris Alice a décrit tout ce qu’elle avait vu ce matin-là en 1897.']
        issues = {label for _, label, _ in scan(src, tgt, 'en', 'fr')}
        self.assertIn('Possible content in neighboring slot', issues)
        self.assertIn('Anchors moved to another slot', issues)
        self.assertNotIn('Source year absent in paragraph', issues)
        labels = {label for _, label, _ in scan(['May 1897'], ['Mai 1898'], 'en', 'fr')}
        self.assertEqual(labels, {'Source year absent in paragraph', 'New year in translation'})

    def test_nonadjacent_and_artifact_detection(self):
        phrase = 'Il avait enfin compris pourquoi personne ne lui avait jamais répondu auparavant.'
        issues = {label for _, label, _ in scan(['He left.', 'Wait.', 'She ran.'],
                      [phrase, 'Attendez.', phrase+' [translation here]'], 'en', 'fr')}
        self.assertIn('Nonadjacent repeated passage', issues)
        self.assertIn('Introduced template placeholder', issues)
        self.assertEqual(list(scan(['A �'], ['Un �'], 'en', 'fr')), [])
        for artifact, label in [('�', 'Introduced encoding damage'), ('<p>', 'Introduced output markup')]:
            self.assertIn(label, [row[1] for row in scan(['Hello'], ['Bonjour '+artifact], 'en', 'fr')])

    def test_whole_paragraph_and_nonlexical_source(self):
        long = 'one two three four five six seven eight nine ten ' * 5
        for src, tgt, label in [([long], ['Oui.'], 'Possible paragraph omission'),
                                (['Yes.'], [long], 'Possible paragraph expansion'),
                                (['—'], ['Here are the words'], 'Words assigned to punctuation-only source')]:
            self.assertIn(label, [row[1] for row in scan(src, tgt, 'en', 'fr')])

    def test_equivalent_roman_date(self):
        self.assertEqual(list(scan(['en MDCCCXCV'], ['in 1895'], 'fr', 'en')), [])
