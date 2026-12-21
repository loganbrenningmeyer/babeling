"""Resolve the API and worker to the same deployment without replacing the student."""
import os

PILOT_CATALOG_GPUS = 8

READER_MODE = os.getenv("BINARYALIGN_READER_MODEL", "student")
ALIGN_APP = {
    "student": "babeling-align-student-t4",
    "pilot-06": "babeling-align-pilot-06-251-t4",
}[READER_MODE]

# Stage a separate worker without overwriting the production Pilot deployment.
READER_BETA_APP = "babeling-align-reader-beta-251-t4"
if os.getenv("BABELING_READER_BETA_WORKER") == "1":
    if READER_MODE != "pilot-06":
        raise ValueError("Reader beta worker requires Pilot 06")
    ALIGN_APP = READER_BETA_APP
