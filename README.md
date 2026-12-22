# Recoder

Recoder is a local desktop app for inspecting survey and research datasets and creating reproducible recoding rules. It helps analysts review columns and distinct values, document decisions, and save or share the resulting mappings. Dataset processing happens on the user's computer.

## Features

- Open CSV and Excel `.xlsx` datasets.
- Select columns and inspect distinct values and their frequencies.
- Create explicit value mappings and add optional notes for each column.
- Copy or export mappings as JSON or Markdown.
- Save a processed dataset while keeping the source file unchanged.
- See an animated spinner and progress percentage during longer data operations.
- Remember the last opened dataset path between launches.

## Requirements

- Python 3.11 or later
- Windows, macOS, or Linux

## Setup

Create and activate a virtual environment, then install the dependencies:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

## Run

```powershell
python main.py
```

## Run the test suite

```powershell
python -m unittest discover -s tests
```

## Project structure

```text
app/       Application and UI code
assets/    Recoder logo
tests/     Automated tests
exports/   Local mapping exports (ignored by Git)
mappings/  Local mapping files (ignored by Git)
```

## Privacy

Recoder processes datasets locally and does not require an account or send dataset contents to a remote service.

