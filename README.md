# Cut Master-like demo (PySide6)

This small demo implements a GUI similar to a simple cut optimizer input tool using PySide6.

Tabs:
- Sheets: enter length, width, thickness (integers) and a type (text). Save/load persisted to `data/sheets.json`.
- Parts: enter length, width, number (integers). Press Enter to move left-to-right; pressing Enter on the number field will commit the row to the list below and save to `data/parts.json`. Empty fields prevent saving and return focus to the first empty.
- Optimize: placeholder tab.

Projects and Optimize
- Projects: the app creates projects under `data/projects/`. A toolbar lets you create a new project and switch between projects; each project stores the sheet and parts together in a single JSON file.
- Optimize: runs a simple packing heuristic that arranges parts into sheets, computes waste and number of sheets, shows sheet-by-sheet placements, and can export a PDF with layouts. PDF export requires `reportlab`.

Run:

Make sure you have the dependency installed in your environment (you said prerequisites are installed). If not:

```bash
pip install -r requirements.txt
```

Then run:

```bash
python main.py
```

Files created at runtime:
- `data/sheets.json`
- `data/parts.json`
- `data/projects/<project>.json`
