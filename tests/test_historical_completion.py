import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import MagicMock, patch

from backend.ingestion.siata.historical import HistoricalLakeManager


class HistoricalCompletionTests(unittest.TestCase):
    def test_incomplete_archives_are_never_marked_completed(self):
        cases = [([], 4), (["one.xls", "two.xls"], 1), (["invalid.xls"], 4)]
        for names, limit in cases:
            with self.subTest(names=names), tempfile.TemporaryDirectory() as directory:
                archive = Path(directory) / "DatosValidados_test.zip"
                with zipfile.ZipFile(archive, "w") as zipped:
                    for name in names:
                        zipped.writestr(name, b"invalid workbook")
                repo = MagicMock()
                repo.is_file_processed.return_value = False
                manager = HistoricalLakeManager()
                try:
                    with patch("backend.ingestion.siata.historical.RAW_LAKE_DIR", directory), patch(
                        "backend.ingestion.siata.historical.EnvironmentalRepository", return_value=repo
                    ):
                        with self.assertRaises(ValueError):
                            manager.ingest_archive(archive.name, MagicMock(), max_xls_files=limit)
                    repo.bulk_insert_observations.assert_not_called()
                    repo.record_ingestion_run.assert_not_called()
                finally:
                    manager.close()


if __name__ == "__main__":
    unittest.main()
