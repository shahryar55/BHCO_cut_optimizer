#!/usr/bin/env python3
"""
Cut Master-like GUI using PySide6

Tabs: Sheets, Parts, Optimize (placeholder)

Sheets: length, width, thickness, type entries + Save/Load
Parts: length, width, number row where Enter moves right; when number's Enter pressed, if all fields are filled and integers, the part is added to the list and saved. If any field empty, focus returns to it and nothing is saved.
"""
import sys
import traceback
import json
import math
import colorsys
from pathlib import Path
from typing import List, Dict, Tuple, Optional
from datetime import datetime

from PySide6 import QtWidgets, QtCore, QtGui


def notify(message: str) -> None:
    """Lightweight notification helper used throughout the app.
    Shows a message box if a QApplication exists; otherwise prints to stderr.
    """
    try:
        app = QtWidgets.QApplication.instance()
        if app is not None:
            # Use a non-blocking information message box where possible
            try:
                QtWidgets.QMessageBox.information(None, "BHCO", str(message))
                return
            except Exception:
                pass
        # fallback: print
        print(str(message), file=sys.stderr)
    except Exception:
        try:
            print(str(message))
        except Exception:
            pass


# Data directories and small JSON helpers
DATA_DIR = Path.cwd() / "data"
PROJECTS_DIR = DATA_DIR / "projects"
PARTS_FILE = DATA_DIR / "parts.json"
try:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
except Exception:
    pass


def save_json(path: Path, data) -> None:
    try:
        p = Path(path)
        # if given a directory entry name, ensure parent exists
        if not p.parent.exists():
            p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
    except Exception as e:
        print("Failed to save JSON:", e, file=sys.stderr)


def load_json(path: Path, default=None):
    try:
        p = Path(path)
        if not p.exists():
            return default
        with p.open("r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def list_project_files():
    try:
        return sorted([p for p in PROJECTS_DIR.iterdir() if p.suffix == ".json"])
    except Exception:
        return []


def create_project_file():
    # create a new project JSON with a timestamped name
    idx = 1
    while True:
        name = f"project_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{idx}.json"
        p = PROJECTS_DIR / name
        if not p.exists():
            save_json(p, {"sheets": {}, "parts": []})
            return p
        idx += 1

class PartsWidget(QtWidgets.QWidget):
    """Parts entry widget with per-piece rows.

    Provides export() and load_from_list() used by the project save/load.
    Each part is a dict with keys: id, length, width, color, slice_mode, cnc, vacuum, desc, number
    """

    # slice/cut mode sequence — include tape options (no tape, 3-sided, 4-sided) and legacy modes
    SLICE_SEQ = ['no_tape', 'three_sided', 'four_sided', 'up', 'up_down', 'left', 'left_right', 'all']
    # human-friendly labels for slice modes
    SLICE_LABELS = {
        'no_tape': 'No tape',
        'three_sided': '3-sided tape',
        'four_sided': '4-sided tape',
        'up': 'Up',
        'up_down': 'Up/Down',
        'left': 'Left',
        'left_right': 'Left/Right',
        'all': 'All sides'
    }

    def __init__(self, main_window: Optional[QtWidgets.QMainWindow] = None):
        super().__init__(main_window)
        self.main_window = main_window
        self.parts: List[Dict] = []
        self.next_id = 1
        self.next_color = QtGui.QColor('#ff3c3c')

        self._build_ui()

    def _build_ui(self):
        layout = QtWidgets.QVBoxLayout(self)
        form = QtWidgets.QHBoxLayout()
        self.length_edit = QtWidgets.QLineEdit()
        self.length_edit.setPlaceholderText('Length (cm)')
        self.length_edit.setFixedWidth(100)
        self.width_edit = QtWidgets.QLineEdit()
        self.width_edit.setPlaceholderText('Width (cm)')
        self.width_edit.setFixedWidth(100)
        # start with empty inputs per user request; Enter moves left->right
        self.number_edit = QtWidgets.QLineEdit('')
        self.number_edit.setFixedWidth(60)
        self.color_btn = QtWidgets.QPushButton()
        self.color_btn.setFixedWidth(36)
        self.color_btn.setStyleSheet(f'background-color: {self.next_color.name()}')
        self.add_btn = QtWidgets.QPushButton('Add')

        form.addWidget(self.length_edit)
        form.addWidget(self.width_edit)
        form.addWidget(self.number_edit)
        form.addWidget(self.color_btn)
        form.addWidget(self.add_btn)
        layout.addLayout(form)

        # list and controls
        self.list_widget = QtWidgets.QListWidget()
        layout.addWidget(self.list_widget, 1)

        btns = QtWidgets.QHBoxLayout()
        self.delete_selected_btn = QtWidgets.QPushButton('Delete Selected')
        btns.addWidget(self.delete_selected_btn)
        btns.addStretch(1)
        layout.addLayout(btns)

        # connections
        self.add_btn.clicked.connect(self._commit)
        self.color_btn.clicked.connect(self._pick_color)
        # Enter navigation: length -> width -> number -> commit
        self.length_edit.returnPressed.connect(lambda: self.width_edit.setFocus())
        self.width_edit.returnPressed.connect(lambda: self.number_edit.setFocus())
        self.number_edit.returnPressed.connect(self._on_commit_from_number)
        self.delete_selected_btn.clicked.connect(self._delete_selected)

    def _make_part_row_widget(self, part: Dict) -> QtWidgets.QWidget:
        w = QtWidgets.QWidget()
        h = QtWidgets.QHBoxLayout(w)
        h.setContentsMargins(4, 2, 4, 2)
        # id
        id_lbl = QtWidgets.QLabel(str(part.get('id', '')))
        id_lbl.setFixedWidth(28)
        h.addWidget(id_lbl)
        # separator
        sep = QtWidgets.QFrame()
        sep.setFrameShape(QtWidgets.QFrame.VLine)
        h.addWidget(sep)
        # dims
        qty = int(part.get('number', 1)) if part.get('number') is not None else 1
        dims = QtWidgets.QLabel(f"{part.get('length',0)} x {part.get('width',0)} cm")
        dims.setFixedWidth(100)
        h.addWidget(dims)
        # color swatch label
        color_hex = part.get('color', '#ff3c3c')
        sw = QtWidgets.QLabel()
        sw.setFixedSize(20, 14)
        sw.setStyleSheet(f'background-color: {color_hex}; border: 1px solid #333;')
        sw.setToolTip(f"Color: {color_hex}")
        h.addWidget(sw)
        qty_btn = QtWidgets.QPushButton(f"x{qty}")
        qty_btn.setFixedWidth(44)
        qty_btn.setFlat(True)
        qty_btn.setToolTip("Click to edit part (focus Length)")
        h.addWidget(qty_btn)
        # slice mode button
        smode = part.get('slice_mode', 'no_tape')
        slice_btn = QtWidgets.QPushButton(self.SLICE_LABELS.get(smode, str(smode)))
        slice_btn.setFixedWidth(90)
        h.addWidget(slice_btn)
        # CNC checkbox
        cnc_chk = QtWidgets.QCheckBox('CNC')
        cnc_chk.setChecked(bool(part.get('cnc', False)))
        h.addWidget(cnc_chk)
        # Vacuum checkbox
        vac_chk = QtWidgets.QCheckBox('Vac')
        vac_chk.setChecked(bool(part.get('vacuum', False)))
        h.addWidget(vac_chk)
        # desc preview and edit
        desc_lbl = QtWidgets.QLabel(part.get('desc',''))
        desc_lbl.setFixedWidth(180)
        desc_lbl.setWordWrap(False)
        h.addWidget(desc_lbl)
        edit_desc_btn = QtWidgets.QPushButton('...')
        edit_desc_btn.setFixedWidth(28)
        h.addWidget(edit_desc_btn)
        # delete
        del_btn = QtWidgets.QPushButton('Delete')
        del_btn.setFixedWidth(60)
        h.addWidget(del_btn)

        # wire actions
        def cycle_slice():
            seq = self.SLICE_SEQ
            cur = part.get('slice_mode','no_tape')
            try:
                i = seq.index(cur)
                nxt = seq[(i+1) % len(seq)]
            except Exception:
                nxt = 'no_tape'
            part['slice_mode'] = nxt
            slice_btn.setText(self.SLICE_LABELS.get(nxt, str(nxt)))
            self._save()

        slice_btn.clicked.connect(cycle_slice)

        def on_cnc_toggled(checked):
            part['cnc'] = bool(checked)
            self._save()

        cnc_chk.toggled.connect(on_cnc_toggled)

        def on_vac_toggled(checked):
            part['vacuum'] = bool(checked)
            self._save()

        vac_chk.toggled.connect(on_vac_toggled)

        def edit_desc():
            text, ok = QtWidgets.QInputDialog.getText(self, 'Edit description', 'Description (optional)', text=part.get('desc',''))
            if ok:
                part['desc'] = text
                desc_lbl.setText(text)
                self._save()

        edit_desc_btn.clicked.connect(edit_desc)

        def on_delete():
            pid = part.get('id')
            self.parts = [pp for pp in self.parts if pp.get('id') != pid]
            self._refresh_list()
            self._save()

        del_btn.clicked.connect(on_delete)

        # store part id on the widget for quick lookup later (used by Delete Selected)
        try:
            w._part_id = part.get('id')
        except Exception:
            pass

            # clicking the qty button should focus the length field in the input form
            try:
                def on_qty_clicked():
                    try:
                        self.length_edit.setFocus()
                    except Exception:
                        pass
                qty_btn.clicked.connect(on_qty_clicked)
            except Exception:
                pass

        # allow clicking the swatch to change color for this part
        try:
            def on_swatch_clicked():
                try:
                    col = QtWidgets.QColorDialog.getColor(QtGui.QColor(part.get('color', '#ff3c3c')), self, "Select part color")
                    if col.isValid():
                        hexc = col.name()
                        part['color'] = hexc
                        sw.setStyleSheet(f'background-color: {hexc}; border: 1px solid #333;')
                        sw.setToolTip(f"Color: {hexc}")
                        self._save()
                except Exception:
                    pass
            sw.mousePressEvent = lambda ev: on_swatch_clicked()
        except Exception:
            pass
        return w

    def _append_to_list_widget(self, part: Dict):
        lw_item = QtWidgets.QListWidgetItem()
        widget = self._make_part_row_widget(part)
        lw_item.setSizeHint(widget.sizeHint())
        self.list_widget.addItem(lw_item)
        self.list_widget.setItemWidget(lw_item, widget)

    def _refresh_list(self):
        self.list_widget.clear()
        for p in self.parts:
            self._append_to_list_widget(p)

    def _save(self):
        # save into parts.json for convenience and update project if open
        try:
            save_json(PARTS_FILE, self.parts)
        except Exception:
            pass
        try:
            if hasattr(self, 'main_window') and self.main_window is not None:
                self.main_window.save_project()
        except Exception:
            pass

    def export(self) -> List[Dict]:
        return list(self.parts)

    def load_from_list(self, parts: List[Dict]):
        # Support legacy format (with 'number') and new per-piece items
        self.parts = []
        for p in parts or []:
            if 'id' in p:
                # normalize keys and preserve quantity
                np = dict(p)
                np.setdefault('slice_mode', 'no_tape')
                np.setdefault('cnc', False)
                np.setdefault('vacuum', False)
                np.setdefault('desc', '')
                np.setdefault('number', 1)
                self.parts.append(np)
            elif all(k in p for k in ("length", "width")) and 'number' in p:
                # legacy aggregated format: keep as single entry with a 'number' field
                n = int(p.get('number', 1))
                newp = {'id': None, 'length': int(p.get('length', 0)), 'width': int(p.get('width', 0)), 'color': p.get('color', '#ff3c3c'), 'slice_mode': 'no_tape', 'cnc': False, 'vacuum': False, 'desc': '', 'number': n}
                self.parts.append(newp)
            elif all(k in p for k in ("length","width")):
                # fallback: single piece with implicit quantity 1
                newp = {'id': None, 'length': int(p.get('length', 0)), 'width': int(p.get('width', 0)), 'color': p.get('color', '#ff3c3c'), 'slice_mode': 'no_tape', 'cnc': False, 'vacuum': False, 'desc': '', 'number': 1}
                self.parts.append(newp)

        # assign ids to any parts missing them
        for p in self.parts:
            if not p.get('id'):
                p['id'] = self.next_id
                self.next_id += 1
            else:
                try:
                    self.next_id = max(self.next_id, int(p['id'])+1)
                except Exception:
                    pass

        self._refresh_list()

    def _pick_color(self):
        col = QtWidgets.QColorDialog.getColor(self.next_color, self, "Select part color")
        if col.isValid():
            self.next_color = col
            self.color_btn.setStyleSheet(f"background-color: {self.next_color.name()}")

    def _validate_fields(self) -> bool:
        # require length and width; number is optional (defaults to 1)
        fields = [self.length_edit, self.width_edit]
        for w in fields:
            if not w.text().strip():
                w.setFocus()
                return False
        return True

    def _on_commit_from_number(self):
        if not self._validate_fields():
            return
        self._commit()

    def _commit(self):
        if not self._validate_fields():
            return
        try:
            l = int(self.length_edit.text())
            w = int(self.width_edit.text())
            n = int(self.number_edit.text())
        except Exception:
            # move focus to first non-integer and abort
            try:
                if not self.length_edit.text().isdigit():
                    self.length_edit.setFocus()
                elif not self.width_edit.text().isdigit():
                    self.width_edit.setFocus()
                else:
                    self.number_edit.setFocus()
            except Exception:
                pass
            return

        qty = max(1, n)
        part = {"id": self.next_id, "length": l, "width": w, "color": self.next_color.name(), "slice_mode": 'no_tape', "cnc": False, "vacuum": False, "desc": '', "number": qty}
        self.parts.append(part)
        self.next_id += 1
        self._append_to_list_widget(part)

        self._save()
        # clear inputs
        self.length_edit.clear()
        self.width_edit.clear()
        # leave number empty per user's preference
        self.number_edit.setText('')
        # focus back to first input so user can enter the next part quickly
        try:
            self.length_edit.setFocus()
        except Exception:
            pass

    def _delete_selected(self):
        """Delete the currently selected rows in the QListWidget and persist the change."""
        items = self.list_widget.selectedItems()
        if not items:
            notify("No parts selected to delete")
            return
        # collect ids to remove
        ids_to_remove = set()
        for it in items:
            try:
                w = self.list_widget.itemWidget(it)
                if w is not None and hasattr(w, '_part_id'):
                    ids_to_remove.add(w._part_id)
                else:
                    # fallback: try to read first QLabel text inside widget (id label)
                    lbls = w.findChildren(QtWidgets.QLabel) if w is not None else []
                    if lbls:
                        try:
                            ids_to_remove.add(int(lbls[0].text()))
                        except Exception:
                            pass
            except Exception:
                pass

        if not ids_to_remove:
            notify("No identifiable parts selected to delete")
            return

        self.parts = [p for p in self.parts if p.get('id') not in ids_to_remove]
        self._refresh_list()
        self._save()



class OptimizeWidget(QtWidgets.QWidget):
    """Optimize parts placement into sheets and show results; export PDF."""

    def __init__(self, main_window: Optional[QtWidgets.QMainWindow] = None):
        super().__init__(main_window)
        self.main_window = main_window
        self.sheets: List[Dict] = []  # packing results: list of sheets with placements
        self.current_sheet_idx = 0
        self._build_ui()

    def _build_ui(self):
        layout = QtWidgets.QVBoxLayout(self)
        ctl_layout = QtWidgets.QHBoxLayout()
        ctl_layout.addWidget(QtWidgets.QLabel("Blade kerf (cm):"))
        self.kerf_edit = QtWidgets.QLineEdit("0.3")
        self.kerf_edit.setFixedWidth(60)
        ctl_layout.addWidget(self.kerf_edit)

        # rotation checkbox
        self.rotate_chk = QtWidgets.QCheckBox("Allow rotation")
        self.rotate_chk.setChecked(False)
        ctl_layout.addWidget(self.rotate_chk)

        # heuristics: minimize sheets first
        self.min_sheets_chk = QtWidgets.QCheckBox("Minimize sheet count (priority)")
        self.min_sheets_chk.setChecked(True)
        ctl_layout.addWidget(self.min_sheets_chk)

        self.run_btn = QtWidgets.QPushButton("Run Optimize")
        self.prev_btn = QtWidgets.QPushButton("Prev Sheet")
        self.next_btn = QtWidgets.QPushButton("Next Sheet")
        self.export_pdf_btn = QtWidgets.QPushButton("Export PDF")
        self.export_dxf_btn = QtWidgets.QPushButton("Export DXF")

        # manual layout option
        self.manual_layout_chk = QtWidgets.QCheckBox("Manual layout (enable moving parts)")
        self.manual_layout_chk.setChecked(False)
        ctl_layout.addWidget(self.run_btn)
        ctl_layout.addWidget(self.prev_btn)
        ctl_layout.addWidget(self.next_btn)
        ctl_layout.addWidget(self.export_pdf_btn)
        ctl_layout.addWidget(self.export_dxf_btn)
        ctl_layout.addWidget(self.manual_layout_chk)
        # option to include per-piece descriptions on a PDF parts-list page
        self.include_desc_chk = QtWidgets.QCheckBox("Include part descriptions in PDF")
        self.include_desc_chk.setChecked(False)
        ctl_layout.addWidget(self.include_desc_chk)

        # put the control row into a horizontally-scrollable area so buttons don't wrap to new lines
        ctl_container = QtWidgets.QWidget()
        ctl_container.setLayout(ctl_layout)
        ctl_scroll = QtWidgets.QScrollArea()
        ctl_scroll.setWidgetResizable(True)
        ctl_scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAsNeeded)
        ctl_scroll.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        ctl_scroll.setFrameStyle(QtWidgets.QFrame.NoFrame)
        ctl_scroll.setWidget(ctl_container)
        layout.addWidget(ctl_scroll)

        info_layout = QtWidgets.QHBoxLayout()
        self.sheets_label = QtWidgets.QLabel("Sheets: 0")
        self.waste_label = QtWidgets.QLabel("Waste: 0")
        info_layout.addWidget(self.sheets_label)
        info_layout.addWidget(self.waste_label)
        info_layout.addStretch(1)
        layout.addLayout(info_layout)

        # graphics view to show sheet layout (zoomable)
        # small QGraphicsView subclass to support wheel zoom and programmatic zoom
        class ZoomableGraphicsView(QtWidgets.QGraphicsView):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self._zoom = 0
                self.setRenderHints(QtGui.QPainter.Antialiasing | QtGui.QPainter.SmoothPixmapTransform)
                self.setTransformationAnchor(QtWidgets.QGraphicsView.AnchorUnderMouse)
                self.setResizeAnchor(QtWidgets.QGraphicsView.AnchorUnderMouse)

            def wheelEvent(self, event: QtGui.QWheelEvent):
                # zoom in/out with wheel
                delta = event.angleDelta().y()
                if delta > 0:
                    self.zoom_in()
                else:
                    self.zoom_out()

            def zoom_in(self, step: int = 1):
                for _ in range(step):
                    self.scale(1.2, 1.2)
                    self._zoom += 1

            def zoom_out(self, step: int = 1):
                for _ in range(step):
                    self.scale(1 / 1.2, 1 / 1.2)
                    self._zoom -= 1

            def reset_zoom(self):
                # Reset transform to identity
                self.setTransform(QtGui.QTransform())
                self._zoom = 0

            def fit_to_scene(self):
                self.reset_zoom()
                self.fitInView(self.sceneRect(), QtCore.Qt.KeepAspectRatio)

        self.view = ZoomableGraphicsView()
        self.scene = QtWidgets.QGraphicsScene()
        self.view.setScene(self.scene)
        layout.addWidget(self.view, 1)

        # zoom controls
        zoom_layout = QtWidgets.QHBoxLayout()
        self.zoom_in_btn = QtWidgets.QPushButton("Zoom In")
        self.zoom_out_btn = QtWidgets.QPushButton("Zoom Out")
        self.fit_btn = QtWidgets.QPushButton("Fit")
        zoom_layout.addWidget(self.zoom_in_btn)
        zoom_layout.addWidget(self.zoom_out_btn)
        zoom_layout.addWidget(self.fit_btn)
        layout.addLayout(zoom_layout)

        # textual details below the view: sheet placements and summary
        self.details = QtWidgets.QTextEdit()
        self.details.setReadOnly(True)
        self.details.setFixedHeight(140)
        layout.addWidget(self.details)

        # signals
        self.run_btn.clicked.connect(self._run_optimize_safe)
        self.prev_btn.clicked.connect(self.prev_sheet)
        # zoom signals
        try:
            self.zoom_in_btn.clicked.connect(lambda: self.view.zoom_in())
            self.zoom_out_btn.clicked.connect(lambda: self.view.zoom_out())
            self.fit_btn.clicked.connect(lambda: self.view.fit_to_scene())
        except Exception:
            pass
        self.next_btn.clicked.connect(self.next_sheet)
        self.export_pdf_btn.clicked.connect(self.export_pdf)
        # wire additional buttons
        try:
            self.export_dxf_btn.clicked.connect(self.export_dxf)
        except Exception:
            pass
        try:
            self.manual_layout_chk.toggled.connect(lambda _: self._show_sheet(self.current_sheet_idx))
        except Exception:
            pass

        # when kerf is edited, refresh the sheet drawing so line thickness updates
        try:
            self.kerf_edit.editingFinished.connect(lambda: self._show_sheet(self.current_sheet_idx))
        except Exception:
            pass

        # speed-up hints for the graphics view
        try:
            self.view.setViewportUpdateMode(QtWidgets.QGraphicsView.BoundingRectViewportUpdate)
            # reduce render hints slightly for performance when many items are present
            self.view.setRenderHints(QtGui.QPainter.Antialiasing)
        except Exception:
            pass

        self.prev_btn.setEnabled(False)
        self.next_btn.setEnabled(False)

    

    # --- packing algorithm (simple guillotine-like splitter) ---
    def _maxrects_place(self, sheet_w: int, sheet_h: int, rects: List[Tuple[int, int]], kerf: float = 0.0, allow_rotation: bool = False, prioritize_sheets: bool = True) -> Tuple[List[Dict], List[Tuple[int, int]]]:
        """Place as many rects as possible into a single sheet using a simple MaxRects heuristic (best short side fit).
        Returns (placements, remaining_rects)
        Each placement includes inner x/y (where the finished part will be), w,h, ipw, iph, fx,fy,fw,fh, rotated, index
        """
        free_rects: List[Tuple[float, float, float, float]] = [(0.0, 0.0, float(sheet_w), float(sheet_h))]
        placements: List[Dict] = []
        remaining: List[Tuple[int, int]] = []

        def rect_fits_in(rw: float, rh: float, fw: float, fh: float) -> bool:
            return rw <= fw + 1e-9 and rh <= fh + 1e-9

        for idx, item in enumerate(rects):
            # allow rect entries to be (pw,ph), (pw,ph,color) or dicts {w,h,color}
            pcolor = None
            if isinstance(item, (list, tuple)):
                if len(item) >= 2:
                    pw = item[0]
                    ph = item[1]
                    if len(item) >= 3:
                        pcolor = item[2]
                else:
                    continue
            elif isinstance(item, dict):
                pw = item.get("width") or item.get("w") or 0
                ph = item.get("length") or item.get("h") or 0
                pcolor = item.get("color")
            else:
                try:
                    pw, ph = item
                except Exception:
                    continue

            # build orientation candidates (cipw,ciph,rot,realw,realh)
            try:
                k = float(kerf)
            except Exception:
                k = 0.0
            candidates = [(float(pw) + k, float(ph) + k, False, float(pw), float(ph))]
            if allow_rotation and (pw != ph):
                candidates.append((float(ph) + k, float(pw) + k, True, float(ph), float(pw)))

            best_choice = None
            best_score = None
            best_free_idx = -1

            # evaluate each candidate against all free rects
            for cand in candidates:
                cipw, ciph, crot, realw, realh = cand
                for fi, (fx, fy, fw, fh) in enumerate(free_rects):
                    if rect_fits_in(cipw, ciph, fw, fh):
                        short_side = min(fw - cipw, fh - ciph)
                        area_left = fw * fh - cipw * ciph
                        # scoring: if minimizing sheet count, prefer placements that leave minimal leftover area
                        if prioritize_sheets:
                            score = (area_left, short_side)
                        else:
                            score = (short_side, area_left)
                        if best_score is None or score < best_score:
                            best_score = score
                            best_choice = cand
                            best_free_idx = fi

            if best_choice is None:
                remaining.append((pw, ph, pcolor))
                continue

            cipw, ciph, crot, realw, realh = best_choice
            fx, fy, fw, fh = free_rects.pop(best_free_idx)

            # place at fx,fy (inner part centered by half kerf)
            halfk = k / 2.0
            inner_x = fx + halfk
            inner_y = fy + halfk
            placements.append({
                "x": inner_x,
                "y": inner_y,
                "w": realw,
                "h": realh,
                "ipw": cipw,
                "iph": ciph,
                "fx": fx,
                "fy": fy,
                "fw": fw,
                "fh": fh,
                "rotated": bool(crot),
                "index": idx,
                "color": pcolor,
            })

            # split free rect into up to two rects: right and bottom of the placed area
            right_w = fw - cipw
            bottom_h = fh - ciph
            if right_w > 1e-9:
                free_rects.append((fx + cipw, fy, right_w, ciph))
            if bottom_h > 1e-9:
                free_rects.append((fx, fy + ciph, fw, bottom_h))

            # prune any free rects fully contained in another
            pruned: List[Tuple[float, float, float, float]] = []
            for r in free_rects:
                rx, ry, rw, rh = r
                contained = False
                for s in free_rects:
                    if s is r:
                        continue
                    sx, sy, sw, sh = s
                    if rx >= sx - 1e-9 and ry >= sy - 1e-9 and rx + rw <= sx + sw + 1e-9 and ry + rh <= sy + sh + 1e-9:
                        contained = True
                        break
                if not contained:
                    pruned.append(r)
            free_rects = pruned

            # attempt to merge adjacent free rects to reduce fragmentation (helps fill gaps)
            merged = True
            while merged:
                merged = False
                new_free: List[Tuple[float, float, float, float]] = []
                used = [False] * len(free_rects)
                for i, a in enumerate(free_rects):
                    if used[i]:
                        continue
                    ax, ay, aw, ah = a
                    merged_any = False
                    for j, b in enumerate(free_rects):
                        if i == j or used[j]:
                            continue
                        bx, by, bw, bh = b
                        # merge horizontally if same y and height and adjacent
                        if abs(ay - by) < 1e-9 and abs(ah - bh) < 1e-9:
                            # a to left of b
                            if abs(ax + aw - bx) < 1e-9:
                                ax = ax
                                aw = aw + bw
                                used[j] = True
                                merged_any = True
                            # b to left of a
                            elif abs(bx + bw - ax) < 1e-9:
                                ax = bx
                                aw = bw + aw
                                used[j] = True
                                merged_any = True
                        # merge vertically if same x and width and adjacent
                        if abs(ax - bx) < 1e-9 and abs(aw - bw) < 1e-9:
                            if abs(ay + ah - by) < 1e-9:
                                ay = ay
                                ah = ah + bh
                                used[j] = True
                                merged_any = True
                            elif abs(by + bh - ay) < 1e-9:
                                ay = by
                                ah = bh + ah
                                used[j] = True
                                merged_any = True
                    new_free.append((ax, ay, aw, ah))
                    if merged_any:
                        merged = True
                free_rects = new_free

        return placements, remaining

    # --- progress UI helpers ---
    def _start_progress(self, total_items: int):
        """Create a simple modal progress dialog with percent and a small spinning indicator."""
        # build dialog
        dlg = QtWidgets.QDialog(self)
        dlg.setWindowTitle("Optimizing...")
        dlg.setModal(True)
        dlg.setFixedSize(240, 120)
        layout = QtWidgets.QVBoxLayout(dlg)
        self._spinner_label = QtWidgets.QLabel()
        self._spinner_label.setAlignment(QtCore.Qt.AlignCenter)
        self._spinner_chars = ['|', '/', '-', '\\']
        self._spinner_index = 0
        self._percent_label = QtWidgets.QLabel("0%")
        self._percent_label.setAlignment(QtCore.Qt.AlignCenter)
        self._progress_bar = QtWidgets.QProgressBar()
        self._progress_bar.setRange(0, 100)
        layout.addWidget(self._spinner_label)
        layout.addWidget(self._percent_label)
        layout.addWidget(self._progress_bar)
        # timer to animate spinner
        self._progress_timer = QtCore.QTimer(self)
        self._progress_timer.setInterval(80)
        def on_spin():
            self._spinner_index = (self._spinner_index + 1) % len(self._spinner_chars)
            self._spinner_label.setText(self._spinner_chars[self._spinner_index])
        self._progress_timer.timeout.connect(on_spin)
        self._progress_total = max(1, int(total_items))
        self._progress_placed = 0
        self._progress_dialog = dlg
        self._progress_timer.start()
        dlg.show()
        # process events to make sure dialog appears
        QtWidgets.QApplication.processEvents()

    def _update_progress(self, placed: int):
        try:
            self._progress_placed = int(placed)
            pct = int(round(100.0 * self._progress_placed / max(1, self._progress_total)))
            pct = max(0, min(100, pct))
            if hasattr(self, '_progress_bar'):
                self._progress_bar.setValue(pct)
            if hasattr(self, '_percent_label'):
                self._percent_label.setText(f"{pct}%")
            QtWidgets.QApplication.processEvents()
        except Exception:
            pass

    def _finish_progress(self):
        try:
            if hasattr(self, '_progress_timer') and self._progress_timer is not None:
                self._progress_timer.stop()
            if hasattr(self, '_progress_dialog') and self._progress_dialog is not None:
                self._progress_dialog.accept()
        except Exception:
            pass

    def _run_optimize_safe(self):
        """Call run_optimize inside a try/except and log traceback to data/last_optimize_error.log"""
        try:
            self.run_optimize()
        except Exception:
            # ensure progress UI is closed
            try:
                self._finish_progress()
            except Exception:
                pass
            tb = traceback.format_exc()
            logp = DATA_DIR / "last_optimize_error.log"
            try:
                with logp.open("w", encoding="utf-8") as lf:
                    lf.write(tb)
            except Exception:
                pass
            print(tb, file=sys.stderr)
            notify(f"Optimize crashed: see {logp}")

    def run_optimize(self):
        # gather sheets size and parts from main window
        if not self.main_window:
            notify("No main window available for optimize")
            return
        sheets = self.main_window.sheets_widget.export()
        parts = self.main_window.parts_widget.export()
        try:
            sheet_w = int(sheets.get("width") or 0)
            sheet_h = int(sheets.get("length") or 0)
        except Exception:
            notify("Invalid sheet size; set sheet Length and Width first")
            return
        if sheet_w <= 0 or sheet_h <= 0:
            notify("Sheet dimensions must be positive")
            return

        # expand parts by count (include optional color)
        rects: List[Tuple[int, int, Optional[str]]] = []
        for p in parts:
            count = int(p.get("number", 1))
            pw = int(p.get("width", 0))
            ph = int(p.get("length", 0))
            color = p.get("color") or "#ff3c3c"
            for _ in range(count):
                rects.append((pw, ph, color))

        # start progress UI
        total_rects = len(rects)
        try:
            self._start_progress(total_rects)
        except Exception:
            pass

        if not rects:
            notify("No parts to optimize")
            return

        # sort by area descending
        rects.sort(key=lambda r: r[0] * r[1], reverse=True)

        sheets_out: List[Dict] = []

        remaining = rects[:]
    # read kerf value (cm) from UI; default 0 if invalid
        try:
            kerf_val = float(self.kerf_edit.text()) if hasattr(self, "kerf_edit") else 0.0
            if kerf_val < 0:
                kerf_val = 0.0
        except Exception:
            kerf_val = 0.0

        while remaining:
            placements, remaining_after = self._maxrects_place(
                sheet_w,
                sheet_h,
                remaining,
                kerf=kerf_val,
                allow_rotation=(hasattr(self, "rotate_chk") and self.rotate_chk.isChecked()),
                prioritize_sheets=(hasattr(self, "min_sheets_chk") and self.min_sheets_chk.isChecked()),
            )
            if not placements:
                # a single rectangle doesn't fit -> abort with warning
                notify("Some parts are larger than the sheet; cannot place them")
                break
            sheet = {"w": sheet_w, "h": sheet_h, "placements": placements}
            # update progress
            placed_now = total_rects - len(remaining_after)
            try:
                self._update_progress(placed_now)
            except Exception:
                pass

            # do not compute cutting priority or merged cut-lines — keep per-placement outer lines only
            sheet["cut_lines"] = []
            sheet["cut_order"] = []
            sheets_out.append(sheet)
            remaining = remaining_after

        # compute waste per sheet
        for s in sheets_out:
            used_area = sum(p["w"] * p["h"] for p in s["placements"])
            s["used_area"] = used_area
            s["waste"] = s["w"] * s["h"] - used_area

        self.sheets = sheets_out
        self.current_sheet_idx = 0
        self._update_info()
        self._show_sheet(0)
        try:
            self._finish_progress()
        except Exception:
            pass
        # exception logging is handled by _run_optimize_safe wrapper

    def _update_info(self):
        total_sheets = len(self.sheets)
        total_waste = sum(s.get("waste", 0) for s in self.sheets)
        self.sheets_label.setText(f"Sheets: {total_sheets}")
        self.waste_label.setText(f"Waste: {total_waste}")
        self.prev_btn.setEnabled(total_sheets > 1)
        self.next_btn.setEnabled(total_sheets > 1)
        # update textual summary of all sheets
        lines: List[str] = []
        for si, s in enumerate(self.sheets, start=1):
            lines.append(f"Sheet {si}: used={s.get('used_area',0)} waste={s.get('waste',0)} placements={len(s.get('placements',[]))}")
        self.details.setPlainText("\n".join(lines))

    def _show_sheet(self, idx: int):
        self.scene.clear()
        if idx < 0 or idx >= len(self.sheets):
            return
        s = self.sheets[idx]
        W, H = s["w"], s["h"]
        # scale to view
        view_w = max(400, self.view.width() - 20)
        view_h = max(300, self.view.height() - 20)
        scale = min(view_w / W, view_h / H, 1)

        # draw sheet border
        sheet_rect = QtCore.QRectF(0, 0, W * scale, H * scale)
        edge_color = QtGui.QColor("darkred")
        pen = QtGui.QPen(edge_color)
        pen.setWidth(2)
        sheet_item = self.scene.addRect(sheet_rect, pen)
        try:
            sheet_item.setZValue(0)
        except Exception:
            pass

        # preview diagonal hatch inside the sheet only
        try:
            hatch_spacing_mm = 3  # spacing in mm for preview
            spacing_scene = (hatch_spacing_mm / 10.0) * scale  # mm -> cm units used in scene
            hatch_pen = QtGui.QPen(QtGui.QColor(120, 120, 120))
            hatch_pen.setWidthF(0.8)
            # clipping bounds inset by half pen width (scene units)
            try:
                inset = hatch_pen.widthF() / 2.0
            except Exception:
                inset = 0.5
            xmin, ymin = 0.0 + inset, 0.0 + inset
            xmax, ymax = W * scale - inset, H * scale - inset

            def _clip_line_to_rect(x1, y1, x2, y2, xmin, ymin, xmax, ymax):
                dx = x2 - x1
                dy = y2 - y1
                p = [-dx, dx, -dy, dy]
                q = [x1 - xmin, xmax - x1, y1 - ymin, ymax - y1]
                u1, u2 = 0.0, 1.0
                for pi, qi in zip(p, q):
                    if abs(pi) < 1e-12:
                        if qi < 0:
                            return None
                        else:
                            continue
                    t = -qi / pi
                    if pi < 0:
                        if t > u2:
                            return None
                        if t > u1:
                            u1 = t
                    else:
                        if t < u1:
                            return None
                        if t < u2:
                            u2 = t
                nx1 = x1 + u1 * dx
                ny1 = y1 + u1 * dy
                nx2 = x1 + u2 * dx
                ny2 = y1 + u2 * dy
                return (nx1, ny1, nx2, ny2)

            off = -H * scale
            end_off = W * scale
            while off <= end_off:
                x1 = off
                y1 = 0.0
                x2 = off + H * scale
                y2 = H * scale
                clipped = _clip_line_to_rect(x1, y1, x2, y2, xmin, ymin, xmax, ymax)
                if clipped is not None:
                    lx1, ly1, lx2, ly2 = clipped
                    line_item = self.scene.addLine(lx1 + sheet_rect.x(), ly1 + sheet_rect.y(), lx2 + sheet_rect.x(), ly2 + sheet_rect.y(), hatch_pen)
                    try:
                        line_item.setZValue(1)
                    except Exception:
                        pass
                off += spacing_scene
        except Exception:
            pass

        # draw placements with dark red edges and dimension labels in same color
        # draw placements: inner filled bright red, border colored per part (not red), cutting centerlines in dark red
        # highlight index for cut order if available
        current_cut_index = getattr(self, "current_cut_index", 0)
        cut_order = s.get("cut_order", list(range(len(s.get("placements", [])))))

        # Create movable graphics items for placements when manual layout is enabled
        class MovableRect(QtWidgets.QGraphicsRectItem):
            def __init__(self, rect: QtCore.QRectF, placement_index: int):
                super().__init__(rect)
                self.placement_index = placement_index

            # avoid referencing QtGui.QGraphicsSceneMouseEvent directly (not exposed in some PySide6 builds)
            def mouseReleaseEvent(inner_self, event):
                super().mouseReleaseEvent(event)
                try:
                    pos = inner_self.pos()
                    new_x = pos.x() / scale
                    new_y = pos.y() / scale
                    # update model with the new position (no snapping)
                    s['placements'][inner_self.placement_index]['x'] = new_x
                    s['placements'][inner_self.placement_index]['y'] = new_y
                    # persist project if possible
                    try:
                        if hasattr(self, 'main_window') and self.main_window is not None:
                            self.main_window.save_project()
                    except Exception:
                        pass
                except Exception:
                    pass

        for i, p in enumerate(s["placements"]):
            # inner (actual) part
            ix = p["x"] * scale
            iy = p["y"] * scale
            iw = p["w"] * scale
            ih = p["h"] * scale
            # outer/inflated rect (reserved for kerf)
            ofx = p.get("fx", p["x"]) * scale
            ofy = p.get("fy", p["y"]) * scale
            oiw = p.get("ipw", p["w"]) * scale
            oih = p.get("iph", p["h"]) * scale

            # fill inner with part color if provided
            col_hex = p.get("color") or "#ff3c3c"
            try:
                qc = QtGui.QColor(col_hex)
            except Exception:
                qc = QtGui.QColor(255, 60, 60)
            # part border color derived from the fill color
            border_color = qc.darker(120)
            fill_brush = QtGui.QBrush(QtGui.QColor(qc.red(), qc.green(), qc.blue(), 200))
            border_pen = QtGui.QPen(border_color)
            border_pen.setWidth(1)

            # create rect item at (0,0) and position it at ix,iy so moving is simpler
            rect_item = MovableRect(QtCore.QRectF(0, 0, iw, ih), i)
            rect_item.setBrush(fill_brush)
            rect_item.setPen(border_pen)
            rect_item.setPos(ix, iy)
            # use device-coordinate caching for faster redraws
            try:
                rect_item.setCacheMode(QtWidgets.QGraphicsItem.DeviceCoordinateCache)
            except Exception:
                pass
            # enable moving only if manual layout is enabled
            movable = hasattr(self, 'manual_layout_chk') and self.manual_layout_chk.isChecked()
            rect_item.setFlag(QtWidgets.QGraphicsItem.ItemIsMovable, bool(movable))
            rect_item.setFlag(QtWidgets.QGraphicsItem.ItemIsSelectable, True)
            self.scene.addItem(rect_item)

            # dimension text inside, font size proportional to shape size
            dim_text = f"{int(p['w'])} x {int(p['h'])}"
            text_item = QtWidgets.QGraphicsTextItem(dim_text, rect_item)
            text_item.setDefaultTextColor(QtGui.QColor("black"))
            fs = max(6, int(min(iw, ih) / 6))
            f = text_item.font()
            f.setPixelSize(fs)
            text_item.setFont(f)
            # position text inside the rect (local coords)
            tx = max(2, (iw - text_item.boundingRect().width()) / 2)
            ty = max(2, (ih - text_item.boundingRect().height()) / 2)
            text_item.setPos(tx, ty)

            # draw outer/inflated cut centerlines for this placement
            try:
                kerf_val = float(self.kerf_edit.text())
            except Exception:
                kerf_val = 0.0
            cut_pen = QtGui.QPen(edge_color)
            cut_pen.setWidth(max(1, int(round(kerf_val * scale))))
            # Add cut-lines as children of rect_item so they move with it. Coordinates relative to rect origin
            try:
                left_x = ofx - ix
                top_y = ofy - iy
                right_x = left_x + oiw
                bottom_y = top_y + oih
                # left
                l1 = QtWidgets.QGraphicsLineItem(left_x, top_y, left_x, bottom_y, rect_item)
                l1.setPen(cut_pen)
                # right
                l2 = QtWidgets.QGraphicsLineItem(right_x, top_y, right_x, bottom_y, rect_item)
                l2.setPen(cut_pen)
                # top
                l3 = QtWidgets.QGraphicsLineItem(left_x, top_y, right_x, top_y, rect_item)
                l3.setPen(cut_pen)
                # bottom
                l4 = QtWidgets.QGraphicsLineItem(left_x, bottom_y, right_x, bottom_y, rect_item)
                l4.setPen(cut_pen)
            except Exception:
                # fallback to scene lines if parenting fails
                self.scene.addLine(ofx, ofy, ofx, ofy + oih, cut_pen)
                self.scene.addLine(ofx + oiw, ofy, ofx + oiw, ofy + oih, cut_pen)
                self.scene.addLine(ofx, ofy, ofx + oiw, ofy, cut_pen)
                self.scene.addLine(ofx, ofy + oih, ofx + oiw, ofy + oih, cut_pen)

        # update detailed list for this sheet at the bottom (append full listing)
        detail_lines: List[str] = [f"Sheet {idx+1}/{len(self.sheets)} - Used: {s.get('used_area',0)} Waste: {s.get('waste',0)}"]
        for i, p in enumerate(s.get("placements", []), start=1):
            detail_lines.append(f"Part {i}: {p['w']} x {p['h']} @ ({p['x']},{p['y']})")
        # no merged cut-line priority — cuts are shown per-placement above
        # also include the summary of all sheets above (kept in details)
        all_summary = []
        for si, ss in enumerate(self.sheets, start=1):
            all_summary.append(f"Sheet {si}: used={ss.get('used_area',0)} waste={ss.get('waste',0)} placements={len(ss.get('placements',[]))}")
        self.details.setPlainText("\n".join(detail_lines + ["", "All sheets summary:"] + all_summary))

    def prev_sheet(self):
        if self.current_sheet_idx <= 0:
            return
        self.current_sheet_idx -= 1
        self._show_sheet(self.current_sheet_idx)

    def next_sheet(self):
        if self.current_sheet_idx + 1 >= len(self.sheets):
            return
        self.current_sheet_idx += 1
        self._show_sheet(self.current_sheet_idx)

    # --- cut order navigation ---
    def keyPressEvent(self, event: QtGui.QKeyEvent) -> None:
        # handle left/right arrows to move within cut order for current sheet
        if event.key() == QtCore.Qt.Key_Right:
            self.next_cut()
            event.accept()
            return
        if event.key() == QtCore.Qt.Key_Left:
            self.prev_cut()
            event.accept()
            return
        super().keyPressEvent(event)

    def next_cut(self):
        if not self.sheets:
            return
        s = self.sheets[self.current_sheet_idx]
        order = s.get("cut_order", list(range(len(s.get("placements", [])))))
        if not hasattr(self, "current_cut_index"):
            self.current_cut_index = 0
        if self.current_cut_index + 1 < len(order):
            self.current_cut_index += 1
            self._show_sheet(self.current_sheet_idx)

    def prev_cut(self):
        if not self.sheets:
            return
        if not hasattr(self, "current_cut_index"):
            self.current_cut_index = 0
        if self.current_cut_index > 0:
            self.current_cut_index -= 1
            self._show_sheet(self.current_sheet_idx)

    def export_pdf(self):
        if not self.sheets:
            notify("Nothing to export")
            return
        try:
            from reportlab.pdfgen import canvas
            from reportlab.lib.units import mm
        except Exception:
            notify("reportlab is required for PDF export (pip install reportlab)")
            return

        # ask file path
        fn, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Save PDF", str(DATA_DIR / "layout.pdf"), "PDF Files (*.pdf)")
        if not fn:
            return

        c = canvas.Canvas(fn)

        # Attempt to register a TTF font that supports Persian (Arabic script).
        # We'll search common font directories for candidates and register the first found.
        # No arabic_reshaper/python-bidi integration — keep a passthrough fixer
        def _fix_rtl(s: str) -> str:
            return s

    # prepare parts details pages (separate from maps)
        parts = self.main_window.parts_widget.export() if hasattr(self.main_window, "parts_widget") else []
        # compute total area for percentage
        total_area = 0
        parts_norm: List[Dict] = []
        for p in parts:
            try:
                L = int(p.get('length', 0))
                Wp = int(p.get('width', 0))
                n = int(p.get('number', 1))
            except Exception:
                L = int(p.get('length', 0) or 0)
                Wp = int(p.get('width', 0) or 0)
                n = int(p.get('number', 1) or 1)
            area = L * Wp * max(1, n)
            total_area += area
            pn = dict(p)
            pn['__area'] = area
            pn['__L'] = L
            pn['__W'] = Wp
            pn['__n'] = max(1, n)
            parts_norm.append(pn)

        # before parts details: include any Notes (from Notes tab) as a standalone page
        try:
            notes_widget = getattr(self.main_window, 'notes_widget', None)
            notes_text = notes_widget.export() if notes_widget is not None else ''
        except Exception:
            notes_text = ''
        left = 12 * mm
        right = 198 * mm
        if notes_text:
            c.setFont('Helvetica-Bold', 14)
            c.drawString(left, 287 * mm, 'Notes')
            # use font that supports Persian if available
            try:
                c.setFont(pdf_font_name, 10)
            except Exception:
                c.setFont('Helvetica', 10)
            ny = 275 * mm
            for line in notes_text.splitlines():
                if ny < 20 * mm:
                    c.showPage()
                    ny = 287 * mm
                    try:
                        c.setFont(pdf_font_name, 10)
                    except Exception:
                        c.setFont('Helvetica', 10)
                try:
                    out_line = _fix_rtl(line)
                except Exception:
                    out_line = line
                c.drawString(left, ny, out_line)
                ny -= 7 * mm
            c.showPage()

        # parts details table layout
        left = 12 * mm
        right = 198 * mm
        y = 287 * mm
        line_h = 7 * mm
        c.setFont('Helvetica-Bold', 12)
        # Optional project header (minimal, not branding)
        project_name = getattr(self.main_window, 'current_project_path', None)
        project_name = project_name.name if project_name is not None else '(untitled)'
        c.drawString(left, y, f"Project: {project_name}")
        y -= 8 * mm
        c.setFont('Helvetica-Bold', 10)
        # table header
        headers = ['#', 'ID', 'L(cm)', 'W(cm)', 'Qty', 'Area', '%', 'Color', 'CNC', 'Vac', 'Tape', 'Description']
        col_x = [left, left+12*mm, left+26*mm, left+40*mm, left+54*mm, left+68*mm, left+86*mm, left+98*mm, left+110*mm, left+122*mm, left+134*mm, left+150*mm]
        for hi, htxt in enumerate(headers):
            c.drawString(col_x[hi], y, htxt)
        y -= line_h
        try:
            c.setFont(pdf_font_name, 9)
        except Exception:
            c.setFont('Helvetica', 9)
        idx = 0
        for p in parts_norm:
            idx += 1
            if y < 20 * mm:
                c.showPage()
                y = 277 * mm
                c.setFont('Helvetica-Bold', 10)
                for hi, htxt in enumerate(headers):
                    c.drawString(col_x[hi], y, htxt)
                y -= line_h
                c.setFont('Helvetica', 9)

            area = p.get('__area', 0)
            pct = (area / total_area * 100.0) if total_area > 0 else 0.0
            # draw color swatch
            try:
                col_hex = p.get('color', '#ff3c3c')
                rcol = int(col_hex[1:3], 16) / 255.0
                gcol = int(col_hex[3:5], 16) / 255.0
                bcol = int(col_hex[5:7], 16) / 255.0
            except Exception:
                rcol, gcol, bcol = (1, 0.2, 0.2)

            c.drawString(col_x[0], y, str(idx))
            c.drawString(col_x[1], y, str(p.get('id', '')))
            c.drawString(col_x[2], y, str(p.get('__L', '')))
            c.drawString(col_x[3], y, str(p.get('__W', '')))
            c.drawString(col_x[4], y, str(p.get('__n', 1)))
            c.drawString(col_x[5], y, str(int(area)))
            c.drawString(col_x[6], y, f"{pct:.1f}%")
            # color swatch box
            sw_x = col_x[7]
            sw_y = y - 3 * mm
            sw_size = 5 * mm
            c.setFillColorRGB(rcol, gcol, bcol)
            c.rect(sw_x, sw_y, sw_size, sw_size, stroke=0, fill=1)
            # CNC, Vac, Tape, Desc
            c.setFillColorRGB(0, 0, 0)
            c.drawString(col_x[8], y, 'Y' if p.get('cnc') else 'N')
            c.drawString(col_x[9], y, 'Y' if p.get('vacuum') else 'N')
            c.drawString(col_x[10], y, str(self.main_window.parts_widget.SLICE_LABELS.get(p.get('slice_mode','no_tape'), p.get('slice_mode',''))))
            # description may be long — clamp width
            desc = str(p.get('desc',''))
            max_desc_chars = 40
            if len(desc) > max_desc_chars:
                desc = desc[:max_desc_chars-3] + '...'
            try:
                desc_out = _fix_rtl(desc)
            except Exception:
                desc_out = desc
            c.drawString(col_x[11], y, desc_out)
            y -= line_h

        c.showPage()

        # Map pages: only the map (sheet and parts + cut lines), no headers, logos or parts lists
        import colorsys
        darkr = (139 / 255.0, 0, 0)
        for si, s in enumerate(self.sheets, start=1):
            W, H = s['w'], s['h']
            page_w, page_h = 210 * mm, 297 * mm
            margin = 10 * mm
            scale = min((page_w - 2 * margin) / W, (page_h - 2 * margin) / H)
            x0 = margin
            y0 = page_h - margin - H * scale
            c.setLineWidth(1)
            c.setStrokeColorRGB(0, 0, 0)
            # draw sheet rect only
            c.rect(x0, y0, W * scale, H * scale)

            # draw diagonal hatch for waste (will be under part drawings)
            try:
                hatch_spacing_mm = 2  # spacing between hatch lines in millimeters
                spacing_pts = hatch_spacing_mm * mm
                c.setStrokeColorRGB(0.8, 0.8, 0.8)
                c.setLineWidth(1)
                # offsets run from -height to width to cover the whole rect diagonally
                start_off = -H * scale
                end_off = W * scale
                off = start_off
                while off <= end_off:
                    x1 = x0 + off
                    y1 = y0
                    x2 = x0 + off + H * scale
                    y2 = y0 + H * scale
                    c.line(x1, y1, x2, y2)
                    off += spacing_pts
            except Exception:
                pass

            for i, p in enumerate(s['placements']):
                ix = x0 + p['x'] * scale
                iy = y0 + (H - p['y'] - p['h']) * scale
                iw = p['w'] * scale
                ih = p['h'] * scale
                ofx = x0 + p.get('fx', p['x']) * scale
                ofy = y0 + (H - p.get('fy', p['y']) - p.get('iph', p['h'])) * scale
                oiw = p.get('ipw', p['w']) * scale
                oih = p.get('iph', p.get('h', 0)) * scale

                try:
                    col_hex = p.get('color', '#ff3c3c')
                    rcol = int(col_hex[1:3], 16) / 255.0
                    gcol = int(col_hex[3:5], 16) / 255.0
                    bcol = int(col_hex[5:7], 16) / 255.0
                except Exception:
                    rcol, gcol, bcol = (1, 0.2, 0.2)
                c.setFillColorRGB(rcol, gcol, bcol)
                c.rect(ix, iy, iw, ih, stroke=0, fill=1)

                # border
                hue = (i * 53 + 60) % 360
                r, g, b = colorsys.hsv_to_rgb(hue / 360.0, 0.8, 0.8)
                c.setStrokeColorRGB(r, g, b)
                c.setLineWidth(1)
                c.rect(ix, iy, iw, ih, stroke=1, fill=0)

                # draw cutting centerlines outer
                c.setStrokeColorRGB(*darkr)
                try:
                    kerf_val = float(self.kerf_edit.text())
                except Exception:
                    kerf_val = 0.0
                c.setLineWidth(max(0.5, kerf_val * scale / 2.0))
                c.line(ofx, ofy + oih, ofx + oiw, ofy + oih)
                c.line(ofx, ofy, ofx + oiw, ofy)
                c.line(ofx, ofy, ofx, ofy + oih)
                c.line(ofx + oiw, ofy, ofx + oiw, ofy + oih)

                # draw dimension label inside the rectangle (with contrast)
                try:
                    label = f"{int(p['w'])} x {int(p['h'])} cm"
                except Exception:
                    label = f"{p.get('w','')} x {p.get('h','')}"
                fontsize = max(6, int(min(iw, ih) / 6))
                c.setFont('Helvetica', fontsize)
                try:
                    # compute fill color from placement (if any)
                    col_hex = p.get('color', '#ff3c3c')
                    rcol = int(col_hex[1:3], 16) / 255.0
                    gcol = int(col_hex[3:5], 16) / 255.0
                    bcol = int(col_hex[5:7], 16) / 255.0
                except Exception:
                    rcol, gcol, bcol = (1, 0.2, 0.2)
                lum = 0.299 * rcol + 0.587 * gcol + 0.114 * bcol
                if lum < 0.5:
                    txt_r, txt_g, txt_b = (1, 1, 1)
                else:
                    txt_r, txt_g, txt_b = (0, 0, 0)
                c.setFillColorRGB(txt_r, txt_g, txt_b)
                tw = c.stringWidth(label, 'Helvetica', fontsize)
                if tw + 4 > iw:
                    # rotate text if it doesn't fit horizontally
                    cx = ix + iw / 2
                    cy = iy + ih / 2
                    c.saveState()
                    c.translate(cx, cy)
                    c.rotate(90)
                    c.drawString(-tw / 2, -fontsize / 2, label)
                    c.restoreState()
                else:
                    c.drawString(ix + 2, iy + 2, label)

            # draw merged cut lines if present
            cut_lines = s.get('cut_lines', [])
            if cut_lines:
                c.setStrokeColorRGB(*darkr)
                try:
                    kerf_val = float(self.kerf_edit.text())
                except Exception:
                    kerf_val = 0.0
                c.setLineWidth(max(0.5, kerf_val * scale / 2.0))
                for seg in cut_lines:
                    sx1 = float(seg.get('x1', 0))
                    sy1 = float(seg.get('y1', 0))
                    sx2 = float(seg.get('x2', 0))
                    sy2 = float(seg.get('y2', 0))
                    dx = sx2 - sx1
                    dy = sy2 - sy1
                    intersections = []
                    if abs(dx) > 1e-12:
                        t = (0.0 - sx1) / dx
                        yv = sy1 + t * dy
                        if 0.0 <= yv <= H:
                            intersections.append((t, 0.0, yv))
                        t = (W - sx1) / dx
                        yv = sy1 + t * dy
                        if 0.0 <= yv <= H:
                            intersections.append((t, W, yv))
                    if abs(dy) > 1e-12:
                        t = (0.0 - sy1) / dy
                        xv = sx1 + t * dx
                        if 0.0 <= xv <= W:
                            intersections.append((t, xv, 0.0))
                        t = (H - sy1) / dy
                        xv = sx1 + t * dx
                        if 0.0 <= xv <= W:
                            intersections.append((t, xv, H))
                    if len(intersections) >= 2:
                        intersections.sort(key=lambda x: x[0])
                        _, ex1, ey1 = intersections[0]
                        _, ex2, ey2 = intersections[-1]
                    else:
                        ex1 = min(max(sx1, 0.0), W)
                        ey1 = min(max(sy1, 0.0), H)
                        ex2 = min(max(sx2, 0.0), W)
                        ey2 = min(max(sy2, 0.0), H)
                    px1 = x0 + ex1 * scale
                    py1 = y0 + (H - ey1) * scale
                    px2 = x0 + ex2 * scale
                    py2 = y0 + (H - ey2) * scale
                    c.line(px1, py1, px2, py2)

            c.showPage()

            # Additionally create a small legend and sheet usage summary on a separate small page
            # Legend page (simple): colors, counts, and sheet usage percentages
            c.setFont('Helvetica-Bold', 12)
            c.drawString(12 * mm, 287 * mm, f"Sheet {si} - Usage Summary")
            # compute usage
            used_area = sum((pp.get('w', 0) * pp.get('h', 0)) for pp in s.get('placements', []))
            sheet_area = W * H
            waste_area = max(0, sheet_area - used_area)
            used_pct = (used_area / sheet_area * 100.0) if sheet_area > 0 else 0.0
            waste_pct = (waste_area / sheet_area * 100.0) if sheet_area > 0 else 0.0
            c.setFont('Helvetica', 10)
            c.drawString(12 * mm, 275 * mm, f"Sheet area: {int(sheet_area)} cm^2")
            c.drawString(12 * mm, 267 * mm, f"Used area: {int(used_area)} cm^2 ({used_pct:.1f}%)")
            c.drawString(12 * mm, 259 * mm, f"Waste area: {int(waste_area)} cm^2 ({waste_pct:.1f}%)")

            # color legend: list unique colors and counts
            color_counts = {}
            for pp in s.get('placements', []):
                key = (pp.get('color') or '#ff3c3c')
                color_counts[key] = color_counts.get(key, 0) + 1

            cy = 245 * mm
            sw = 6 * mm
            c.setFont('Helvetica', 9)
            for col_hex, cnt in color_counts.items():
                try:
                    rcol = int(col_hex[1:3], 16) / 255.0
                    gcol = int(col_hex[3:5], 16) / 255.0
                    bcol = int(col_hex[5:7], 16) / 255.0
                except Exception:
                    rcol, gcol, bcol = (1, 0.2, 0.2)
                c.setFillColorRGB(rcol, gcol, bcol)
                c.rect(12 * mm, cy - sw / 2, sw, sw, stroke=0, fill=1)
                c.setFillColorRGB(0, 0, 0)
                c.drawString(12 * mm + sw + 4, cy - sw / 4, f"{col_hex}  x{cnt}")
                cy -= 8 * mm

            c.showPage()

        c.save()
        notify(f"PDF exported: {fn}")
    def export_dxf(self):
        """Export current sheet layouts to a DXF file (requires ezdxf)."""
        try:
            import ezdxf
        except Exception:
            notify("ezdxf is required for DXF export (pip install ezdxf)")
            return

        fn, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Save DXF", str(DATA_DIR / "layout.dxf"), "DXF Files (*.dxf)")
        if not fn:
            return

        doc = ezdxf.new(dxfversion='R2010')
        msp = doc.modelspace()
        # write sheets and parts as rectangles (units: cm)
        for si, s in enumerate(self.sheets, start=1):
            W, H = s['w'], s['h']
            # draw sheet rectangle at origin
            msp.add_lwpolyline([(0, 0), (W, 0), (W, H), (0, H), (0, 0)], close=True)
            for p in s.get('placements', []):
                x = float(p.get('x', 0))
                y = float(p.get('y', 0))
                w = float(p.get('w', 0))
                h = float(p.get('h', 0))
                # rectangle points
                pts = [(x, y), (x + w, y), (x + w, y + h), (x, y + h), (x, y)]
                msp.add_lwpolyline(pts, close=True)
        try:
            doc.saveas(fn)
            notify(f"DXF exported: {fn}")
        except Exception as e:
            notify(f"Failed to save DXF: {e}")
class NotesWidget(QtWidgets.QWidget):
    """A large notes area that is saved into the project and can be included in PDF exports."""
    def __init__(self, main_window: Optional[QtWidgets.QMainWindow] = None):
        super().__init__(main_window)
        self.main_window = main_window
        layout = QtWidgets.QVBoxLayout(self)
        self.notes = QtWidgets.QTextEdit()
        self.notes.setPlaceholderText("Enter project notes here. These will be included in PDF exports.")
        layout.addWidget(self.notes)
        btn_layout = QtWidgets.QHBoxLayout()
        self.save_btn = QtWidgets.QPushButton("Save Notes")
        self.clear_btn = QtWidgets.QPushButton("Clear Notes")
        btn_layout.addWidget(self.save_btn)
        btn_layout.addWidget(self.clear_btn)
        btn_layout.addStretch(1)
        layout.addLayout(btn_layout)

        self.save_btn.clicked.connect(self._on_save)
        self.clear_btn.clicked.connect(lambda: self.notes.clear())

    def _on_save(self):
        # Persist via main window project save if available
        try:
            if hasattr(self, 'main_window') and self.main_window is not None:
                self.main_window.save_project()
                notify("Notes saved to project")
        except Exception:
            pass

    def export(self) -> str:
        return self.notes.toPlainText()

    def load_from_text(self, text: str):
        try:
            self.notes.setPlainText(text or "")
        except Exception:
            pass


class CalculatorWidget(QtWidgets.QWidget):
    """A small but professional calculator implemented safely using AST evaluation for expressions."""
    def __init__(self, parent: Optional[QtWidgets.QWidget] = None):
        super().__init__(parent)
        layout = QtWidgets.QVBoxLayout(self)
        self.display = QtWidgets.QLineEdit()
        self.display.setReadOnly(False)
        self.display.setAlignment(QtCore.Qt.AlignRight)
        self.display.setFixedHeight(36)
        layout.addWidget(self.display)

        grid = QtWidgets.QGridLayout()
    # keep buttons laid out as before but reduce gaps so keys sit close together
        grid.setSpacing(1)
        grid.setHorizontalSpacing(1)
        grid.setVerticalSpacing(1)
        grid.setContentsMargins(1, 1, 1, 1)
        buttons = [
            ('7', 0, 0), ('8', 0, 1), ('9', 0, 2), ('/', 0, 3),
            ('4', 1, 0), ('5', 1, 1), ('6', 1, 2), ('*', 1, 3),
            ('1', 2, 0), ('2', 2, 1), ('3', 2, 2), ('-', 2, 3),
            ('0', 3, 0), ('.', 3, 1), ('C', 3, 2), ('+', 3, 3),
            ('<-', 4, 0), ('(', 4, 1), (')', 4, 2), ('=', 4, 3),
        ]
        for (txt, r, c) in buttons:
            btn = QtWidgets.QPushButton(txt)
            btn.setFixedSize(48, 36)
            # glue keys together visually
            try:
                # minimal padding so buttons appear close but still clickable
                btn.setStyleSheet('margin:0px; padding:1px; border-radius:4px;')
            except Exception:
                pass
            grid.addWidget(btn, r, c)
            if txt == 'C':
                btn.clicked.connect(lambda _, b=btn: self.display.clear())
            elif txt == '<-':
                btn.clicked.connect(self._backspace)
            elif txt == '=':
                btn.clicked.connect(self._evaluate)
            else:
                btn.clicked.connect(lambda _, ch=txt: self._append(ch))

        layout.addLayout(grid)

    def _append(self, ch: str):
        self.display.insert(ch)

    def _backspace(self):
        txt = self.display.text()
        self.display.setText(txt[:-1])

    def _evaluate(self):
        expr = self.display.text()
        try:
            res = self._safe_eval(expr)
            self.display.setText(str(res))
        except Exception:
            notify("Invalid expression")

    def _safe_eval(self, expr: str):
        import ast

        allowed_ops = {
            ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Mod, ast.Pow,
            ast.UAdd, ast.USub
        }

        def _eval(node):
            if isinstance(node, ast.Expression):
                return _eval(node.body)
            if isinstance(node, ast.Constant):
                return node.value
            if isinstance(node, ast.Num):
                return node.n
            if isinstance(node, ast.BinOp):
                if type(node.op) not in allowed_ops:
                    raise ValueError("Operator not allowed")
                left = _eval(node.left)
                right = _eval(node.right)
                if isinstance(node.op, ast.Add):
                    return left + right
                if isinstance(node.op, ast.Sub):
                    return left - right
                if isinstance(node.op, ast.Mult):
                    return left * right
                if isinstance(node.op, ast.Div):
                    return left / right
                if isinstance(node.op, ast.Mod):
                    return left % right
                if isinstance(node.op, ast.Pow):
                    return left ** right
            if isinstance(node, ast.UnaryOp):
                if type(node.op) not in allowed_ops:
                    raise ValueError("Unary operator not allowed")
                val = _eval(node.operand)
                if isinstance(node.op, ast.UAdd):
                    return +val
                if isinstance(node.op, ast.USub):
                    return -val
            if isinstance(node, ast.Call):
                # disallow function calls for safety
                raise ValueError("Function calls not allowed")
            raise ValueError(f"Unsupported expression: {type(node)}")

        node = ast.parse(expr, mode='eval')
        return _eval(node)
class SheetsWidget(QtWidgets.QWidget):
    """Minimal Sheets widget providing length, width and thickness fields and simple export/load API."""
    def __init__(self, main_window: Optional[QtWidgets.QMainWindow] = None):
        super().__init__(main_window)
        self.main_window = main_window
        layout = QtWidgets.QFormLayout(self)
        self.length_edit = QtWidgets.QLineEdit("")
        self.width_edit = QtWidgets.QLineEdit("")
        self.thickness_edit = QtWidgets.QLineEdit("")
        self.length_edit.setFixedWidth(100)
        self.width_edit.setFixedWidth(100)
        self.thickness_edit.setFixedWidth(100)
        layout.addRow(QtWidgets.QLabel("Length (cm):"), self.length_edit)
        layout.addRow(QtWidgets.QLabel("Width (cm):"), self.width_edit)
        layout.addRow(QtWidgets.QLabel("Thickness (mm):"), self.thickness_edit)
        self.save_btn = QtWidgets.QPushButton("Save Sheet")
        layout.addRow(self.save_btn)
        self.save_btn.clicked.connect(self._save)

    def export(self) -> Dict[str, str]:
        return {"length": self.length_edit.text(), "width": self.width_edit.text(), "thickness": self.thickness_edit.text()}

    def load_from_dict(self, data: Dict):
        try:
            self.length_edit.setText(str(data.get("length", "")))
            self.width_edit.setText(str(data.get("width", "")))
            self.thickness_edit.setText(str(data.get("thickness", "")))
        except Exception:
            pass

    def _save(self):
        if hasattr(self, "main_window") and self.main_window is not None:
            try:
                self.main_window.save_project()
            except Exception:
                pass
class MainWindow(QtWidgets.QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Cut Master - PySide6 (Demo)")
        self.resize(700, 400)
        # create a status bar for non-modal feedback (used by notify)
        self.statusBar()

        # toolbar: project selector and new project button
        tb = QtWidgets.QToolBar("Projects")
        self.addToolBar(tb)
        tb.addWidget(QtWidgets.QLabel("Project: "))
        self.project_combo = QtWidgets.QComboBox()
        tb.addWidget(self.project_combo)
        self.new_proj_btn = QtWidgets.QPushButton("New Project")
        tb.addWidget(self.new_proj_btn)
        # editable project name and rename/save-as
        tb.addWidget(QtWidgets.QLabel("Name:"))
        self.project_name_edit = QtWidgets.QLineEdit()
        self.project_name_edit.setFixedWidth(200)
        tb.addWidget(self.project_name_edit)
        self.rename_proj_btn = QtWidgets.QPushButton("Rename/Save As")
        tb.addWidget(self.rename_proj_btn)
        self.refresh_btn = QtWidgets.QPushButton("Refresh")
        tb.addWidget(self.refresh_btn)
        # direct open project file button
        self.open_proj_btn = QtWidgets.QPushButton("Open Project...")
        tb.addWidget(self.open_proj_btn)

        # tabs
        tabs = QtWidgets.QTabWidget()
        self.sheets_widget = SheetsWidget(self)
        self.parts_widget = PartsWidget(self)
        self.optimize_widget = self._optimize_tab()
        # additional tabs: Notes and Calculator
        self.notes_widget = NotesWidget(self)
        self.calc_widget = CalculatorWidget(self)
        tabs.addTab(self.sheets_widget, "Sheets")
        tabs.addTab(self.parts_widget, "Parts")
        tabs.addTab(self.optimize_widget, "Optimize")
        tabs.addTab(self.notes_widget, "Notes")
        tabs.addTab(self.calc_widget, "Calculator")
        self.setCentralWidget(tabs)

        # wire toolbar
        self.new_proj_btn.clicked.connect(self.new_project)
        self.refresh_btn.clicked.connect(self._populate_project_list)
        self.open_proj_btn.clicked.connect(self.open_project_file)
        self.project_combo.currentIndexChanged.connect(self._on_project_selected)
        self.rename_proj_btn.clicked.connect(self.rename_project)

        # initial project: create a new one and select it
        self.current_project_path: Path | None = None
        self._populate_project_list()
        self.new_project()

    def _populate_project_list(self):
        self.project_combo.blockSignals(True)
        self.project_combo.clear()
        for p in list_project_files():
            self.project_combo.addItem(p.name, str(p))
        self.project_combo.blockSignals(False)
        # update project_name_edit for current project if set
        if self.current_project_path is not None:
            self.project_name_edit.setText(self.current_project_path.stem)

    def _on_project_selected(self, index: int):
        if index < 0:
            return
        path_str = self.project_combo.itemData(index)
        if not path_str:
            return
        path = Path(path_str)
        if path.exists():
            self.load_project(path)

    def new_project(self):
        path = create_project_file()
        self._populate_project_list()
        # select the newly created project in the combo
        idx = self.project_combo.findText(path.name)
        if idx >= 0:
            self.project_combo.setCurrentIndex(idx)
        else:
            # fallback: set current and load
            self.load_project(path)
        # set the editable name field
        self.project_name_edit.setText(path.stem)

    def save_project(self):
        """Collect data from widgets and write to the current project file."""
        if self.current_project_path is None:
            # silently ignore saves when no project is selected
            return
        # collect data
        sheets = self.sheets_widget.export() if hasattr(self.sheets_widget, "export") else {}
        parts = self.parts_widget.export() if hasattr(self.parts_widget, "export") else []
        notes = ''
        try:
            if hasattr(self, 'notes_widget') and self.notes_widget is not None:
                notes = self.notes_widget.export()
        except Exception:
            notes = ''
        # write
        save_json(self.current_project_path, {"sheets": sheets, "parts": parts, "notes": notes})

    def load_project(self, path: Path):
        data = load_json(path, {"sheets": {}, "parts": []})
        self.current_project_path = path
        # populate widgets
        if hasattr(self.sheets_widget, "load_from_dict"):
            self.sheets_widget.load_from_dict(data.get("sheets", {}))
        if hasattr(self.parts_widget, "load_from_list"):
            self.parts_widget.load_from_list(data.get("parts", []))
        # notes
        try:
            if hasattr(self, 'notes_widget') and self.notes_widget is not None:
                self.notes_widget.load_from_text(data.get('notes', ''))
        except Exception:
            pass
        # set the editable project name
        try:
            self.project_name_edit.setText(path.stem)
        except Exception:
            pass
        # load completed silently (no notification)

    def rename_project(self):
        """Rename (Save As) the current project to the name in project_name_edit."""
        name = self.project_name_edit.text().strip()
        if not name:
            notify("Project name cannot be empty")
            return
        # sanitize simple cases
        if name.endswith('.json'):
            name = name[:-5]
        new_path = PROJECTS_DIR / f"{name}.json"
        # collect data and write
        sheets = self.sheets_widget.export() if hasattr(self.sheets_widget, "export") else {}
        parts = self.parts_widget.export() if hasattr(self.parts_widget, "export") else []
        save_json(new_path, {"sheets": sheets, "parts": parts})
        self.current_project_path = new_path
        # refresh list and select new
        self._populate_project_list()
        idx = self.project_combo.findText(new_path.name)
        if idx >= 0:
            self.project_combo.setCurrentIndex(idx)
        notify(f"Project saved as: {new_path.name}")

    def open_project_file(self):
        """Allow the user to pick any project JSON file and load it directly."""
        fn, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Open Project File", str(PROJECTS_DIR), "JSON Files (*.json);;All Files (*)")
        if not fn:
            return
        p = Path(fn)
        if not p.exists():
            notify("Selected file does not exist")
            return
        # load the project file (do not copy into projects dir automatically)
        try:
            self.load_project(p)
        except Exception:
            notify("Failed to load project file")

    def _optimize_tab(self):
        return OptimizeWidget(self)


def main(argv=None):
    app = QtWidgets.QApplication([])
    win = MainWindow()
    win.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
