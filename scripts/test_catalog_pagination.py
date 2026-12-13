"""Offline EPUB → keyed Luna request → reader page tests."""
from io import BytesIO
import json
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile

import build_catalog as build
from catalog_pagination import explicit_targets, link_references
from ebooklib import epub


class HybridTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/'story.epub'

    def make(self, body, nav=''):
        book = epub.EpubBook()
        book.set_identifier('pagination-test')
        book.set_language('en')
        book.set_title('Story')
        chapter = epub.EpubHtml(title='Story', file_name='story.xhtml', lang='en')
        chapter.content = '<html><body>'+body+'</body></html>'
        book.add_item(chapter)
        book.spine = [chapter]
        book.toc = [chapter]
        book.add_item(epub.EpubNcx())
        book.add_item(epub.EpubNav())
        epub.write_epub(self.path, book)
        if nav:
            with ZipFile(self.path, 'a') as z:
                z.writestr('EPUB/print.xhtml', nav)
        pages, layout, _ = build.load_input(self.path, 'en')
        reqs = [build.build_translation_request(t, 'en') for t in pages]
        link_references(layout, reqs)
        marks = [m for row in layout['pagination']['sections'].values() for m in row]
        return pages, marks, reqs, layout

    def test_touching_initial_preserves_real_spaces(self):
        pages, _, _, _ = self.make(
            '<p><span class="dropcap">M</span>RS. Lynde.</p>'
            '<p><span class="drop-cap">A</span> new day.</p>')
        self.assertIn("MRS. Lynde", "".join(pages))
        self.assertIn("A new day", "".join(pages))

    def test_editorial_line_markers(self):
        pages, marks, _, _ = self.make(
            '<p>Before <span class="linenum">103-15</span> after 104-16 '
            '<span class="linenum">Verse 25</span> remains.</p>')
        self.assertFalse(marks)
        self.assertNotIn("103-15", "".join(pages))
        self.assertIn("104-16", "".join(pages))
        self.assertIn("Verse 25", "".join(pages))

    def test_formal_sources(self):
        data = BytesIO()
        with ZipFile(data,'w') as z:
            z.writestr('OEBPS/toc.ncx','<ncx><pageList><pageTarget><navLabel><text>[7]</text></navLabel>'
                       '<content src="ch.xhtml#s"/></pageTarget></pageList></ncx>')
            z.writestr('OEBPS/map.xml','<page-map><page href="ch.xhtml#q" name="8"/></page-map>')
        self.assertEqual(explicit_targets(data.getvalue()),{('OEBPS/ch.xhtml','s'):'7', ('OEBPS/ch.xhtml','q'):'8'})

    def test_map_priority_and_crossing(self):
        pages, marks, requests, layout = self.make(
            '<p><a id="page1"></a>Her <i>red</i> coat was <span id="page2" class="pageNum">[12]</span>'
            'warm. She left.</p>',
            '<nav xmlns:epub="http://www.idpf.org/2007/ops" epub:type="page-list">'
            '<a href="story.xhtml#page1">11</a><a href="story.xhtml#page2">12</a></nav>')
        self.assertEqual(pages, ['Her red coat was warm.', 'She left.'])
        self.assertEqual([m['label'] for m in marks], ['11','12'])
        self.assertEqual([m['kind'] for m in marks], ['map','map'])
        self.assertEqual(marks[1]['within'], len('Herredcoatwas'))
        self.assertTrue(layout['pages'][0]['blocks'][0]['display']['runs'][1]['italic'])
        data = build.translation_batch(requests, {'fr':'Translate'}, [(0,'fr'),(1,'fr')],0)
        self.assertEqual(json.loads(json.loads(data.splitlines()[0])['body']['input']),
                         [{'p1s1': 'Her red coat was warm.'}])
        self.assertNotIn(b'[12]',data)
        result=build.luna_translation.decode(requests[0],dict(status='completed',output=[dict(
            content=[dict(type='output_text',text=json.dumps({'p1s1':'Son manteau rouge était chaud.'}))])]))
        self.assertFalse(build.alignment_issue(requests[0],result))

    def test_anchor_inside_word_and_real_number(self):
        pages, marks, _, _ = self.make('<p><a id="Page_4"></a>She came to<a id="Page_5"></a>day. He was 5.</p>')
        self.assertEqual(pages, ['She came today.', 'He was 5.'])
        self.assertEqual(marks[-1]['within'],len('Shecameto'))

    def test_explicit_break_and_footnote(self):
        pages, marks, _, _ = self.make('<p>We saw him.</p><span role="doc-pagebreak" aria-label="7">[7]</span>'
                                      '<p>We counted 7 books.<sup>[7]</sup></p>')
        self.assertEqual(len(pages),2)
        self.assertEqual(marks[0]['page'],2)
        self.assertEqual(' '.join(pages).count('[7]'),1)

    def test_fallback(self):
        pages, marks, _, _ = self.make('<p>'+'A word. '*170+'</p><p>'+'More. '*160+'</p>')
        self.assertFalse(marks)
        self.assertEqual(len(pages),2)

    def test_scans(self):
        import hashlib
        raw='<p>It is warm. She left.</p>'
        self.make(raw)
        path=self.path.with_suffix('.pagination.json')
        path.write_text(json.dumps(dict(epub_sha256=hashlib.sha256(self.path.read_bytes()).hexdigest(),
            maps={}, scans={'story.xhtml':dict(text_hash=hashlib.sha256(b'Itiswarm.Sheleft.').hexdigest(),
                marks=[dict(offset=0,label='1',scan='7'),dict(offset=4,label='2',scan='8')])})))
        pages,layout,_=build.load_input(self.path,'en')
        self.assertEqual(pages,['It is warm.', 'She left.'])
        path.write_text('{"epub_sha256":"stale"}')
        with self.assertRaisesRegex(ValueError,'another EPUB'):
            build.load_input(self.path,'en')

    def test_attribution_crossing_and_multiple_markers(self):
        from api.parsing.epub import EpubDocument, EpubSection, EpubBlock
        from catalog_pagination import paginate
        sentences = ['„Lächerliche Zeremonien!“', 'brummte er noch.', 'Er ging fort.']
        block = EpubBlock('text', tag='p', text=' '.join(sentences))
        section = EpubSection('Story','s.xhtml',None,'id',(block,))
        doc = EpubDocument('Story',None,'de', sections=[section])
        pages = paginate(doc, {section.key:[{'offset':4},{'offset':7}]}, lambda _:sentences, 1800)
        self.assertEqual([p.get_page_text() for p in pages], [' '.join(sentences[:2]),sentences[2]])

    def test_duplicate_and_backward_anchors(self):
        pages, marks, _, _ = self.make(
            '<p><a id="Page_1"></a>Start.</p><p><a id="page_2"></a>Later.</p>'
            '<p><a id="pb2"></a>Also later.</p><p><a id="pb1"></a>The end.</p>')
        self.assertEqual([m['label'] for m in marks], ['1','2'])
        self.assertEqual(len(pages),2)
