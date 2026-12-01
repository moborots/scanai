# Mobo ScanAI

**Mobo ScanAI** is a Windows desktop application for multilingual document and image understanding: OCR, handwriting recognition, layout/table extraction, signature-region detection, review, and Excel export.

## Project status

The repository is being built incrementally. The first implementation milestone establishes a safe, portable backup/restore subsystem before connecting OCR engines and the desktop UI.

## Backup & Restore (implemented foundation)

- ZIP-based portable backups with a JSON manifest and SHA-256 checksums.
- Recursive backup of application data (database, settings, imported documents and generated assets).
- Excludes backup output folders and transient cache/temp folders.
- Validates archive paths, manifest version, file sizes and checksums before restoring.
- Creates a safety backup before restore by default.
- Restores through a staged directory swap with rollback on failure.
- Includes unit tests for backup/restore and tamper detection.

## Requirements

- Python 3.11 or 3.12 recommended for broad third-party package compatibility.
- Python 3.15 support will be verified separately as OCR/UI dependencies publish compatible wheels.

## Development

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
```

## Desktop application (initial shell)

Install dependencies and launch the initial PySide6 shell:

```powershell
python -m pip install -r requirements.txt
python -m scanai.app
```

The first desktop milestone currently contains the Backup & Restore tab. OCR, document preview and Excel export are not implemented yet.

## Backup API

```python
from pathlib import Path
from scanai.core.backup_manager import create_backup, restore_backup

backup = create_backup(
    app_data_dir=Path.home() / "AppData" / "Local" / "MoboScanAI",
    output_path=Path.home() / "Documents" / "ScanAI-Backup.zip",
)
restore_backup(backup, Path.home() / "AppData" / "Local" / "MoboScanAI")
```

See [Persian backup/restore guide](docs/backup-restore-fa.md).

## Planned milestones

1. Backup/restore foundation and tests.
2. PySide6 desktop shell with file queue and document preview.
3. Multilingual printed OCR and PDF/image ingestion.
4. Handwriting recognition, including Persian where model quality permits.
5. Layout analysis, tables, key-value extraction and signature-region detection.
6. Review workflow, Excel/CSV/JSON/PDF export and batch processing.

**Accuracy note:** OCR and handwriting recognition are probabilistic. Low-confidence fields must be highlighted for human review. Signature-region detection does not identify or authenticate the signer.
