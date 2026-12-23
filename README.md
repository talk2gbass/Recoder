# Recoder

Recoder is a desktop app for inspecting survey and research datasets, creating reproducible recoding rules, and exporting a processed copy. It helps analysts review columns and distinct values, record decisions, and reuse mapping rules in downstream workflows. Dataset processing happens locally on your computer. It speeds up your workflow wether you use R, Python, Excel, Sheet, or PowerBI, etc

## Features

- Open CSV and Excel `.xlsx` datasets.
- Select columns and inspect distinct values and their frequencies.
- Create explicit value mappings and add optional notes for each column.
- Copy or export mappings as JSON or Markdown.
- Save a processed dataset while keeping the source file unchanged.
- Show a progress spinner and percentage during longer operations.
- Remember the last opened dataset path between launches.

## Screenshots

### Welcome

![Recoder welcome screen](docs/screenshots/01-welcome-screen.png)

### Select columns

![Column selection screen](docs/screenshots/02-column-selection.png)

### Create mappings

![Mapping setup for state values](docs/screenshots/03-create-mappings-state.png)

![Mapping setup for sex values](docs/screenshots/04-create-mappings-sex.png)

### Review and export mappings

![Mapping review and format selection](docs/screenshots/05-export-mapping-format.png)

## Requirements

- Python 3.11 or later for running from source
- Windows, macOS, or Linux for running from source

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

## Windows tester build

Download `Recoder.exe` from the [latest GitHub Release](https://github.com/talk2gbass/Recoder/releases/latest). The sample JSON and Markdown mappings are in the [`examples/`](examples/) folder.

## License

See [LICENSE](LICENSE).
