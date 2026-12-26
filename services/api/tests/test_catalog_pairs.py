import json
import os
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from fastapi import HTTPException
from api.services import catalog_storage
from api.services.catalog_pairs import require_release, translated_page, saved_pair
from api.services.catalog_payloads import IN_RELEASE, database_alignment


class PairTests(unittest.TestCase):
    def setUp(self):
        self.row = SimpleNamespace(book_id="b", catalog_release=None, build_signature="old",
                                   document_id=1, page_id=2, page_number=3, original_lang="en")
        self.db = Mock()
        self.db.execute.return_value.one_or_none.return_value = self.row
        pins = {"b": dict(release=None, build="old", key="k", sha256="hash")}
        env = patch.dict(os.environ, CATALOG_BUCKET_RELEASES=json.dumps(pins))
        env.start()
        self.addCleanup(env.stop)
        lookup = patch.object(catalog_storage, "_release")
        self.release = lookup.start().return_value
        self.addCleanup(lookup.stop)
        self.page = dict(document=dict(document_id=1, original_lang="en", pages=[dict(id=2)]),
                         alignment={"readerAlignmentVersion":5}, reference="Bonjour")
        self.release.page.return_value = self.page

    def test_guest_saved_and_image(self):
        self.assertIs(translated_page(self.row,"en","de","fr"),self.page)
        self.assertIs(saved_pair(self.db,2,"de","fr"),self.page)
        self.page.update(alignment=None,reference="")
        self.assertIs(saved_pair(self.db,2,"de","fr"),self.page)

    def test_original_and_unpublished(self):
        self.assertIsNone(translated_page(self.row,"en","fr","en"))
        self.db.execute.return_value.one_or_none.return_value = None
        self.assertIsNone(saved_pair(self.db,2,"de","fr"))
        self.release.page.assert_not_called()

    def test_missing_or_stale_does_not_trigger_translation(self):
        self.row.page_id = 9
        with self.assertRaises(HTTPException) as exc:
            saved_pair(self.db,9,"de","fr")
        self.assertEqual(exc.exception.status_code,503)
        self.release.page.side_effect = KeyError
        with self.assertRaises(HTTPException):
            saved_pair(self.db,2,"de","fr")


class ReleaseLinksTest(unittest.TestCase):
    """Rows and pairs whose word links exist only in a release object."""

    def database(self, marked):
        db = Mock()
        db.execute.return_value.first.return_value = (1,) if marked else None
        return db

    def test_a_marked_row_is_unavailable_without_its_release(self):
        row = SimpleNamespace(catalog_payload_id=None, alignment_data=dict(IN_RELEASE))
        with self.assertRaises(HTTPException) as exc:
            database_alignment(Mock(), row)
        self.assertEqual(exc.exception.status_code, 503)

    def test_a_pair_without_a_row_fails_only_on_a_published_page(self):
        with self.assertRaises(HTTPException) as exc:
            require_release(self.database(True), 2, "ja", "de")
        self.assertEqual(exc.exception.status_code, 503)
        require_release(self.database(False), 2, "ja", "de")  # Blank or unpublished.
        earlier = self.database(True)
        require_release(earlier, 2, "fr", "de")
        earlier.execute.assert_not_called()
