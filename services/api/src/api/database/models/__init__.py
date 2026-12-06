"""Register the mapped tables on the shared SQLAlchemy metadata."""

from .app_user import AppUser
from .catalog import CatalogBook, CatalogEdition, CatalogLanguagePair
from .document import Document
from .editorial_cover import EditorialCover
from .document_image import DocumentImage
from .document_page import DocumentPage
from .document_page_block import DocumentPageBlock
from .document_read_progress import DocumentReadProgress
from .document_section import DocumentSection
from .glossary_item import GlossaryItem
from .page_translation import PageTranslation
from .user_documents import UserDocuments
from .user_preferences import UserPreferences

__all__ = [
    "AppUser",
    "CatalogBook",
    "CatalogEdition",
    "CatalogLanguagePair",
    "Document",
    "DocumentImage",
    "EditorialCover",
    "DocumentPage",
    "DocumentPageBlock",
    "DocumentReadProgress",
    "DocumentSection",
    "GlossaryItem",
    "PageTranslation",
    "UserDocuments",
    "UserPreferences",
]
