"""Resolve the API and worker to the same deployment without replacing the student."""
import os

PILOT_CATALOG_GPUS = 8

READER_MODE = os.getenv("BINARYALIGN_READER_MODEL", "student")
ALIGN_APP = {
    "student": "babeling-align-student-t4",
    "pilot-06": "babeling-align-pilot-06-251-t4",
}[READER_MODE]
