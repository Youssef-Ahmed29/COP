from __future__ import annotations

import contextlib
import importlib
import io
import sys
from dataclasses import dataclass

from PyQt5.QtCore import QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import (
    QColor, QFont, QFontMetrics, QKeySequence, QPainter, QPainterPath, QPalette, QPen,
    QTextCharFormat, QTextCursor
)
from PyQt5.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QFileDialog, QFormLayout, QFrame,
    QGridLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QMainWindow, QMessageBox,
    QPushButton, QScrollArea, QShortcut, QSpinBox, QSplitter, QStatusBar, QTabWidget,
    QTableWidget, QTableWidgetItem, QTextEdit, QVBoxLayout, QWidget
)


def _load_module(names, needs):
    """Import the first module in `names` that has every attribute in `needs` (None if there is none)."""
    for name in names:
        try:
            module = importlib.import_module(name)
        except ImportError:
            continue
        if all(hasattr(module, attr) for attr in needs):
            return module
    return None


# the Lexer compiler (phases 1-6) is required, the Hybrid compiler (phases 1-4) is optional
_c = _load_module(("Lexer", "lexer"), ("SemanticAnalyzer", "display_tree", "TACGenerator", "ALL_FAS"))
if _c is None:
    raise ImportError("Put the new lexer.py (the finite-automata version with phases 1-6) "
                      "in the same folder as GUI.py")
_h = _load_module(("Hybrid", "hybrid", "hybrid_compiler"), ("direct_execute", "v_ids", "to_hybrid"))

SINGLE_CHAR_TOKENS = _c.SINGLE_CHAR_TOKENS
Lexer, Node, ParseError, Parser = _c.Lexer, _c.Node, _c.ParseError, _c.Parser
display_type, draw_tree, identifier_ids = _c.display_type, _c.draw_tree, _c.identifier_ids
print_stream, print_symbol_table = _c.print_stream, _c.print_symbol_table
print_syntax_tree, print_tokens = _c.print_syntax_tree, _c.print_tokens
# phases 3-6
SemanticAnalyzer, TACGenerator = _c.SemanticAnalyzer, _c.TACGenerator
Optimizer, CodeGenerator = _c.Optimizer, _c.CodeGenerator
RunError, run_tac, run_asm = _c.RunError, _c.run_tac, _c.run_asm
display_tree, is_number, fmt_value = _c.display_tree, _c.is_number, _c.fmt_value
phase_header, print_semantic = _c.phase_header, _c.print_semantic
print_code, print_asm = _c.print_code, _c.print_asm
# phase 1 finite automata (one FA per token)
ALL_FAS, FA_ERROR = _c.ALL_FAS, _c.ERROR
print_fas, print_fa_trace = _c.print_fas, _c.print_fa_trace


# ─────────────────────────────────────────────────────────────
# Style
# ─────────────────────────────────────────────────────────────

DARK_STYLE = """
QMainWindow, QWidget {
    background-color: #0f0f1a;
    color: #e0e0f0;
    font-family: 'Segoe UI', 'Ubuntu', sans-serif;
}
QTabWidget::pane {
    border: 1px solid #2a2a4a;
    background-color: #12121f;
    border-radius: 4px;
}
QTabBar::tab {
    background: #1a1a2e;
    color: #888899;
    padding: 8px 11px;
    border: 1px solid #2a2a4a;
    border-bottom: none;
    font-size: 12px;
    font-weight: 500;
}
QTabBar::tab:selected {
    background: #12121f;
    color: #00ff88;
    border-top: 2px solid #00ff88;
}
QTabBar::tab:hover {
    color: #ccccee;
    background: #1e1e35;
}
QTabWidget#mainTabs::pane {
    border: none;
    border-top: 1px solid #2a2a4a;
    background-color: transparent;
}
QTabBar#mainTabBar::tab {
    padding: 9px 34px;
    font-size: 14px;
    font-weight: 700;
    min-width: 70px;
}
QTabBar#mainTabBar::tab:selected {
    background: #12121f;
    color: #00ff88;
    border-top: 3px solid #00ff88;
}
QPushButton {
    background-color: #1e1e35;
    color: #00ff88;
    border: 1px solid #00ff88;
    border-radius: 5px;
    padding: 8px 18px;
    font-size: 12px;
    font-weight: 600;
}
QPushButton:hover {
    background-color: #00ff88;
    color: #0f0f1a;
}
QPushButton:pressed {
    background-color: #00cc66;
}
QPushButton#danger {
    color: #ff4444;
    border-color: #ff4444;
}
QPushButton#danger:hover {
    background-color: #ff4444;
    color: white;
}
QPushButton#secondary {
    color: #8888ff;
    border-color: #8888ff;
}
QPushButton#secondary:hover {
    background-color: #8888ff;
    color: white;
}
QTextEdit {
    background-color: #1a1a2e;
    color: #e0e0f0;
    border: 1px solid #2a2a4a;
    border-radius: 4px;
    padding: 6px;
    font-family: 'Courier New', monospace;
    font-size: 13px;
    selection-background-color: #00ff88;
    selection-color: #0f0f1a;
}
QTextEdit:focus {
    border: 1px solid #00ff88;
}
QLabel {
    color: #c0c0d0;
}
QLabel#header {
    font-size: 14px;
    font-weight: 700;
    color: #00ff88;
    padding: 4px 0;
}
QLabel#section {
    font-size: 11px;
    color: #888899;
    font-weight: 600;
}
QCheckBox {
    color: #c0c0d0;
    spacing: 8px;
}
QCheckBox::indicator {
    width: 14px;
    height: 14px;
    border: 1px solid #2a2a4a;
    border-radius: 3px;
    background: #1a1a2e;
}
QCheckBox::indicator:checked {
    background: #00ff88;
    border: 1px solid #00ff88;
}
QTableWidget {
    background-color: #12121f;
    color: #e0e0f0;
    border: 1px solid #2a2a4a;
    gridline-color: #2a2a4a;
    selection-background-color: #1e3a1e;
    font-family: 'Courier New', monospace;
    font-size: 12px;
}
QTableWidget::item:selected {
    background-color: #1e3a1e;
}
QHeaderView::section {
    background-color: #1a1a2e;
    color: #00ff88;
    border: 1px solid #2a2a4a;
    padding: 5px;
    font-weight: 600;
    font-size: 11px;
}
QScrollBar:vertical {
    background: #12121f;
    width: 8px;
}
QScrollBar::handle:vertical {
    background: #2a2a4a;
    border-radius: 4px;
}
QScrollBar::handle:vertical:hover {
    background: #00ff88;
}
QScrollBar:horizontal {
    background: #12121f;
    height: 8px;
}
QScrollBar::handle:horizontal {
    background: #2a2a4a;
    border-radius: 4px;
}
QScrollBar::add-line, QScrollBar::sub-line {
    width: 0px;
    height: 0px;
}
QStatusBar {
    background: #0a0a15;
    color: #888899;
    border-top: 1px solid #2a2a4a;
    font-size: 11px;
}
QSplitter::handle {
    background: #2a2a4a;
}
QLineEdit, QSpinBox {
    background-color: #1a1a2e;
    color: #e0e0f0;
    border: 1px solid #2a2a4a;
    border-radius: 4px;
    padding: 4px 6px;
    font-family: 'Courier New', monospace;
    font-size: 13px;
    selection-background-color: #00ff88;
    selection-color: #0f0f1a;
}
QLineEdit:focus, QSpinBox:focus {
    border: 1px solid #00ff88;
}
QGroupBox {
    border: 1px solid #2a2a4a;
    border-radius: 4px;
    margin-top: 12px;
    padding: 10px 6px 6px 6px;
    color: #00ff88;
    font-weight: 600;
    font-size: 12px;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 10px;
    padding: 0 4px;
}
"""

# colours used for the "Token type" column
COLOR_RESERVED = "#00ff88"
COLOR_IDENT = "#8888ff"
COLOR_NUMBER = "#ffcc66"
COLOR_OTHER = "#e0e0f0"
RESERVED_ORDER = ["if", "then", "else", "end", "repeat", "until", "read", "write"]
RESERVED_TYPES = {w.upper() for w in RESERVED_ORDER}


def type_color(token_type: str) -> str:
    if token_type in RESERVED_TYPES:
        return COLOR_RESERVED
    if token_type == "IDENTIFIER":
        return COLOR_IDENT
    if token_type in ("INT_NUM", "FLOAT_NUM"):
        return COLOR_NUMBER
    return COLOR_OTHER


LEXER_EXAMPLES = [
    ("Project example", "y=x*2.0+z*3.0*r"),
    ("Int -> float", "position = initial + rate * 60"),
    ("Assignment :=", "x := 5;\ny := x + 2.5;"),
    ("Comments", "x := 1;  %% line comment\n{ block\n  comment }\ny := 2;"),
    ("Parentheses", "a := (b + 2) * (b - 2) / 4"),
    ("Several lines", "a := x * 2 + 3;\nb := a - x / 2;\nc := a * b"),
    ("Optimizer demo", "a := 2 + 3 * 4;\nb := x*2.0 + x*2.0;\nc := x*2.0;\nd := a * 1 + 0"),
    ("Lexical errors", "a = 3abc + 2. @ b : c"),
    ("Syntax error", "x = 2 + * 3"),
]


# ─────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────

def make_table(headers, widths=()):
    table = QTableWidget(0, len(headers))
    table.setHorizontalHeaderLabels(headers)
    table.verticalHeader().setVisible(False)
    table.setEditTriggers(QAbstractItemView.NoEditTriggers)
    table.setSelectionBehavior(QAbstractItemView.SelectRows)
    table.setSelectionMode(QAbstractItemView.SingleSelection)
    table.horizontalHeader().setStretchLastSection(True)
    table.verticalHeader().setDefaultSectionSize(26)
    for i, w in enumerate(widths):
        table.setColumnWidth(i, w)
    return table


def add_row(table, values, span=None, colors=None):
    r = table.rowCount()
    table.insertRow(r)
    for c, value in enumerate(values):
        item = QTableWidgetItem(str(value))
        if colors and c in colors:
            item.setForeground(QColor(colors[c]))
        if span is not None and c == 0:
            item.setData(Qt.UserRole, list(span))
        table.setItem(r, c, item)


def titled(title: str, widget: QWidget) -> QWidget:
    """Wrap a widget with a green header label, like the other panels."""
    box = QWidget()
    lay = QVBoxLayout(box)
    label = QLabel(title)
    label.setObjectName("header")
    lay.addWidget(label)
    lay.addWidget(widget)
    return box


def make_text() -> QTextEdit:
    """Read-only monospace text box without wrapping (used for code listings)."""
    box = QTextEdit()
    box.setReadOnly(True)
    box.setLineWrapMode(QTextEdit.NoWrap)
    box.setFont(QFont("Courier New", 13))
    return box


def code_text(code) -> str:
    """Numbered listing of three-address code."""
    lines = [f"{n:>3}  {ins}" for n, ins in enumerate(code, 1)]
    return "\n".join(lines) if lines else "(empty)"


def asm_notes(pipe, is_float: bool) -> tuple[str, str]:
    """(register / operand note, instruction-set note) shown under the assembly listing."""
    regs = (f"R1..R{pipe.regs} hold temporaries, R{pipe.regs + 1}/R{pipe.regs + 2} are scratch "
            f"registers  ·  #n = immediate constant, idN = memory variable")
    if pipe.spilled:
        regs += f"  ·  spilled to memory: {', '.join(pipe.spilled)}"
    if is_float:
        isa = ("Instruction set: LDF, STRF, ADDF, SUBF, MULF, DIVF, HALT.  There is no inttofloat and "
               "no move instruction:  LDF converts an int variable to float while loading it, an int "
               "literal is converted by the compiler (60 → #60.0), and a register copy is "
               "ADDF Rd, Rs, #0.0")
    else:
        isa = "Instruction set: LD, STR, ADD, SUB, MUL, DIV, HALT  (integer operations)"
    return regs, isa


@dataclass
class Pipeline:
    """Everything phases 4-6 produced for one program."""
    sem: object
    tac: list
    optimized: list
    opt_log: list
    asm: list
    spilled: list
    regs: int
    runs: dict          # "intermediate code" / "optimized code" / "assembly" -> {id: value} | RunError


def build_pipeline(sem, regs: int) -> Pipeline:
    is_float = sem.prog_type == "float"
    gen = TACGenerator(sem.root, sem.symbols)
    tac = gen.generate()
    opt = Optimizer(tac, gen.temps, is_float)
    optimized = opt.run()
    cg = CodeGenerator(optimized, gen.temps, is_float, regs)
    asm = cg.generate()

    runs = {}
    for name, fn in (
        ("intermediate code", lambda: run_tac(tac, sem.entered, is_float)),
        ("optimized code", lambda: run_tac(optimized, sem.entered, is_float, implicit_float=is_float)),
        ("assembly", lambda: run_asm(asm, sem.entered, is_float)),
    ):
        try:
            runs[name] = fn()
        except Exception as exc:        # RunError, but never let the GUI crash
            runs[name] = exc if isinstance(exc, RunError) else RunError(str(exc))
    return Pipeline(sem, tac, optimized, opt.log, asm, cg.spilled, regs, runs)


def run_report(sem, runs) -> tuple[bool, list[str]]:
    """(all three versions agree, text lines) for the Run tab and the saved report."""
    first = runs["intermediate code"]
    if isinstance(first, RunError):
        return False, [f"Run-time error: {first}"]
    lines = ["Final values:   " + ", ".join(f"{n} = {fmt_value(first[n])}"
                                            for n in sem.symbols if n in first)]

    def view(result):
        return {n: result[n] for n in sem.symbols if n in result}

    problems = []
    for name, result in runs.items():
        if isinstance(result, RunError):
            problems.append(f"{name}: {result}")
        elif view(result) != view(first):
            problems.append(f"{name}: result differs from the intermediate code")
    if problems:
        return False, lines + ["", "Check FAILED:"] + [f"  {p}" for p in problems]
    return True, lines + ["", "Check OK: intermediate code, optimized code and assembly "
                              "give the same result."]


def split_log(entry: str) -> tuple[str, str]:
    """Optimizer log line -> (pass name, 'before  ->  after')."""
    return entry[:12].strip(), entry[12:].replace("   =>   ", "   →   ")


HYBRID_EXAMPLES = [
    ("Project example", "y=x*2.0+z*3.0*r"),
    ("Int -> float", "position = initial + rate * 60"),
    ("Assignment :=", "x := 5;\ny := x + 2.5;"),
    ("Value history", "a := 2;\na := a * 3;\na := a + 4;\nb := a / 5"),
    ("Parentheses", "a := (b + 2) * (b - 2) / 4"),
    ("Comments", "x := 1;  %% line comment\n{ block\n  comment }\ny := 2;"),
    ("Division by 0", "a := 10;\nb := a / (a - 10)"),
    ("Lexical errors", "a = 3abc + 2. @ b : c"),
    ("Syntax error", "x = 2 + * 3"),
]


def hybrid_node_color(label: str) -> str:
    """Node colours for the Hybrid trees: V1, V2 ... are identifiers, 'is' / inttofloat are keywords."""
    if label in ("is", "inttofloat"):
        return COLOR_RESERVED
    if _h.is_number(label):
        return COLOR_NUMBER
    if label[:1] == "V" and label[1:2].isdigit():      # V1, V2(float), ...
        return COLOR_IDENT
    return COLOR_OTHER


def fill_token_reference(table, single_chars, ident_label, rename=None):
    """Rows of the 'Token Table' tab. Both compilers share the list; only the token names differ
    (`rename` maps a token name to the name shown, e.g. EQUAL -> IS in the Hybrid tab)."""
    rename = rename or {}
    for w in RESERVED_ORDER:
        add_row(table, ("Reserved word", w, w.upper()), colors={2: COLOR_RESERVED})
    for ch, name in single_chars.items():
        add_row(table, ("Special symbol", ch, rename.get(name, name)))
    add_row(table, ("Special symbol", ":=", rename.get("ASSIGN", "ASSIGN")))
    add_row(table, ("Number", "digit+", "INT_NUM"), colors={2: COLOR_NUMBER})
    add_row(table, ("Number", "digit+ . digit+", "FLOAT_NUM"), colors={2: COLOR_NUMBER})
    add_row(table, ("Identifier", "letter (letter|digit|_)*", ident_label), colors={2: COLOR_IDENT})
    add_row(table, ("Comment", "%% … end of line", "(skipped)"), colors={2: "#888899"})
    add_row(table, ("Comment", "{ … }", "(skipped)"), colors={2: "#888899"})


class _StatusProxy:
    """Lets a page keep writing `self.status.showMessage(...)`: the text is remembered and sent to
    the main window's status bar, which shows the message of the tab that is currently open."""

    def __init__(self, page):
        self.page = page

    def showMessage(self, text: str):
        self.page.status_text = text
        self.page.status_changed.emit(text)


# ─────────────────────────────────────────────────────────────
# Syntax tree diagram
# ─────────────────────────────────────────────────────────────

def node_color(label: str) -> str:
    if label == "inttofloat":
        return COLOR_RESERVED  # the conversion node of the semantic tree
    if label[:1].isdigit():
        return COLOR_NUMBER
    if label[:1].isalpha() or label[:1] == "_":
        return COLOR_IDENT
    return COLOR_OTHER  # operators, ':=' and the ';' sequence node


def error_span(tokens, err: ParseError) -> tuple[int, int, int]:
    """(line, col, length) of the token a syntax error points at."""
    for t in tokens:
        if t.line == err.line and t.col == err.col:
            return (err.line, err.col, len(t.lexeme))
    return (err.line, err.col, 1)


class TreeDiagram(QWidget):
    """Draws a syntax tree (the Node tree built by the Parser of either compiler) with QPainter."""

    NODE_H, V_GAP, H_GAP, PAD = 34, 46, 16, 28

    BG = QColor("#12121f")
    EDGE = QColor("#8888ff")
    FILL = QColor("#1a1a2e")
    HINT = QColor("#888899")

    def __init__(self, color_fn=None, fit=False):
        super().__init__()
        self.color_fn = color_fn or node_color      # label -> colour (Lexer and Hybrid differ)
        self.fit = fit        # True: shrink the whole tree to the pane (no scrollbars) instead of scrolling
        self.root: Node | None = None
        self.message = "Analyze some source code to see its syntax tree."
        self._w: dict[int, int] = {}      # id(node) -> width of its box
        self._sub: dict[int, int] = {}    # id(node) -> width of its whole subtree
        self._pos: dict[int, tuple[float, float]] = {}  # id(node) -> centre (x, y)
        self._nodes: list[Node] = []
        self._max_depth = 0
        self._size = (300, 200)
        self.setMinimumSize(*((120, 90) if fit else (300, 200)))

    @staticmethod
    def _font() -> QFont:
        font = QFont("Courier New")
        font.setPixelSize(16)
        font.setBold(True)
        return font

    # ── layout ───────────────────────────────────────────────
    def set_tree(self, root: Node | None, message: str = ""):
        self.root = root
        if message:
            self.message = message
        self._w.clear()
        self._sub.clear()
        self._pos.clear()
        self._nodes = []
        self._max_depth = 0
        if root is None:
            self._size = (300, 200)
        else:
            self._metrics = QFontMetrics(self._font())
            self._measure(root)
            self._place(root, 0, 0)
            width = int(self._sub[id(root)] + 2 * self.PAD)
            height = int(2 * self.PAD + (self._max_depth + 1) * self.NODE_H
                         + self._max_depth * self.V_GAP)
            self._size = (width, height)
        if not self.fit:
            self.setMinimumSize(*self._size)
        self.update()

    def _measure(self, node: Node) -> int:
        box = max(40, self._metrics.width(node.label) + 24)
        self._w[id(node)] = box
        total = sum(self._measure(c) for c in node.children)
        total += self.H_GAP * max(0, len(node.children) - 1)
        self._sub[id(node)] = max(box, total)
        return self._sub[id(node)]

    def _place(self, node: Node, left: float, depth: int):
        self._nodes.append(node)
        self._max_depth = max(self._max_depth, depth)
        sub = self._sub[id(node)]
        if not node.children:
            cx = left + sub / 2
        else:
            total = sum(self._sub[id(c)] for c in node.children)
            total += self.H_GAP * (len(node.children) - 1)
            x = left + (sub - total) / 2
            centers = []
            for c in node.children:
                self._place(c, x, depth + 1)
                centers.append(self._pos[id(c)][0])
                x += self._sub[id(c)] + self.H_GAP
            cx = (centers[0] + centers[-1]) / 2
        cy = self.PAD + self.NODE_H / 2 + depth * (self.NODE_H + self.V_GAP)
        self._pos[id(node)] = (cx, cy)

    # ── drawing ──────────────────────────────────────────────
    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        p.fillRect(self.rect(), self.BG)
        p.setFont(self._font())

        if self.root is None:
            p.setPen(self.HINT)
            p.drawText(self.rect().adjusted(20, 20, -20, -20),
                       Qt.AlignCenter | Qt.TextWordWrap, self.message)
            return

        # centre the tree horizontally when the pane is wider than the tree
        if self.fit:    # scale the whole tree down so that it fits the pane, centred
            sw, sh = self._size
            k = min(1.0, self.width() / sw, self.height() / sh)
            p.translate((self.width() - sw * k) / 2 + self.PAD * k, max(0, (self.height() - sh * k) / 2))
            p.scale(k, k)
        else:
            p.translate(max(0, (self.width() - self._size[0]) / 2) + self.PAD, 0)
        half = self.NODE_H / 2

        p.setPen(QPen(self.EDGE, 2))
        for node in self._nodes:
            px, py = self._pos[id(node)]
            for c in node.children:
                cx, cy = self._pos[id(c)]
                p.drawLine(QPointF(px, py + half), QPointF(cx, cy - half))

        for node in self._nodes:
            cx, cy = self._pos[id(node)]
            w = self._w[id(node)]
            rect = QRectF(cx - w / 2, cy - half, w, self.NODE_H)
            color = QColor(self.color_fn(node.label))
            p.setPen(QPen(color, 2))
            p.setBrush(self.FILL)
            p.drawRoundedRect(rect, 8, 8)
            p.setPen(color)
            p.drawText(rect, Qt.AlignCenter, node.label)


# ─────────────────────────────────────────────────────────────
# Finite automaton diagram  (drawn like the handwritten notes)
# ─────────────────────────────────────────────────────────────

def fa_by_name() -> dict:
    """FA name (as stored in Token.fa) -> FA object."""
    return {fa.name: fa for fa in ALL_FAS}


def fa_walk(fa, lexeme: str, path: str = "") -> list[str]:
    """States the FA goes through while reading a token: [1, 2, ..., final].
    Taken from the token's recorded path ('1 -i-> 2 -f-> 3') when there is one: the scanner
    resumes the parentheses FA in state 2 for a ')', so that path is just '2 -)-> 3'."""
    if path:
        return [part for part in path.split() if not part.startswith("-")]
    states = [fa.start]
    for ch in lexeme:
        states.append(fa.step(states[-1], ch))
    return states


def fa_other_label(fa, state: str) -> str:
    """Label of the 'everything else' arrow of a state (same text as the Transitions tab):
    all, ~x, ~(x|y), or ~{(, )} when the labels contain brackets."""
    return fa.other_label(state)


class FADiagram(QWidget):
    """Draws one FA: states 1, 2, 3 ... in a row (final state = double circle), the error state underneath looping on 'all'.

    Arrows between neighbouring states carry the character they read. An arrow that jumps over
    a state (1 --)--> 3 in the parentheses FA) is drawn as an arc above the row, so it never runs
    through the state in between. Every 'anything else' arrow goes down to the error state,
    labelled ~x (any character except x). The path a token took is green."""

    R, GAP, PAD = 24, 130, 40
    BG = QColor("#12121f")
    EDGE = QColor("#8888ff")
    PATH = QColor("#00ff88")
    ERR = QColor("#ff6666")
    TEXT = QColor("#e0e0f0")
    FILL = QColor("#1a1a2e")
    HINT = QColor("#888899")
    ERR_W, ERR_H = 96, 40

    def __init__(self):
        super().__init__()
        self.fa = None
        self.walk: list[str] = []
        self.message = "Pick a finite automaton (or a token) to draw it."
        self.setMinimumSize(400, 330)

    @staticmethod
    def _font(size=14, bold=True) -> QFont:
        font = QFont("Courier New")
        font.setPixelSize(size)
        font.setBold(bold)
        return font

    def set_fa(self, fa, walk=None, message: str = ""):
        self.fa = fa
        self.walk = list(walk or [])
        if message:
            self.message = message
        if fa is not None:
            states = fa.states()
            self._states = states
            self._pos = {}
            y = self.PAD + 135
            for k, st in enumerate(states):
                self._pos[st] = QPointF(self.PAD + 70 + self.R + k * self.GAP, y)
            first, last = self._pos[states[0]].x(), self._pos[states[-1]].x()
            self._err = QPointF((first + last) / 2, y + 175)
            width = int(last + self.R + 140)
            self.setMinimumSize(max(400, width), int(self._err.y() + 110))
        self.update()

    # ── geometry helpers ─────────────────────────────────────
    @staticmethod
    def _unit(a: QPointF, b: QPointF) -> QPointF:
        dx, dy = b.x() - a.x(), b.y() - a.y()
        n = max((dx * dx + dy * dy) ** 0.5, 1e-6)
        return QPointF(dx / n, dy / n)

    def _err_edge(self, u: QPointF) -> QPointF:
        """Point on the error ellipse boundary in direction -u from its centre."""
        a, b = self.ERR_W / 2, self.ERR_H / 2
        t = 1 / max(((u.x() / a) ** 2 + (u.y() / b) ** 2) ** 0.5, 1e-6)
        return QPointF(self._err.x() - u.x() * t, self._err.y() - u.y() * t)

    def _arrow_head(self, p: QPainter, tip: QPointF, u: QPointF, color: QColor):
        size, wide = 11, 6
        back = QPointF(tip.x() - u.x() * size, tip.y() - u.y() * size)
        n = QPointF(-u.y(), u.x())
        path = QPainterPath(tip)
        path.lineTo(back.x() + n.x() * wide, back.y() + n.y() * wide)
        path.lineTo(back.x() - n.x() * wide, back.y() - n.y() * wide)
        path.closeSubpath()
        p.setPen(Qt.NoPen)
        p.setBrush(color)
        p.drawPath(path)
        p.setBrush(Qt.NoBrush)

    def _label(self, p: QPainter, center: QPointF, text: str, color: QColor):
        fm = QFontMetrics(p.font())
        w, h = fm.width(text) + 10, fm.height() + 2
        rect = QRectF(center.x() - w / 2, center.y() - h / 2, w, h)
        p.setPen(Qt.NoPen)
        p.setBrush(self.BG)
        p.drawRect(rect)
        p.setBrush(Qt.NoBrush)
        p.setPen(color)
        p.drawText(rect, Qt.AlignCenter, text)

    def _loop(self, p: QPainter, c: QPointF, text: str, color: QColor, below=False):
        """Self-loop above (or below) a state."""
        s = 1 if below else -1
        r = self.R if not below else self.ERR_H / 2
        start = QPointF(c.x() - 12, c.y() + s * (r - 3))
        end = QPointF(c.x() + 12, c.y() + s * (r - 3))
        path = QPainterPath(start)
        path.cubicTo(c.x() - 45, c.y() + s * (r + 55), c.x() + 45, c.y() + s * (r + 55), end.x(), end.y())
        p.setPen(QPen(color, 2))
        p.drawPath(path)
        self._arrow_head(p, end, self._unit(QPointF(c.x() + 30, c.y() + s * (r + 30)), end), color)
        self._label(p, QPointF(c.x(), c.y() + s * (r + 52)), text, color)

    def _arc(self, p: QPainter, c: QPointF, d: QPointF, text: str, color: QColor):
        """Arrow from state c to a state further along the row, as an arc above the row."""
        R = self.R
        start = QPointF(c.x() + R * 0.5, c.y() - R * 0.87)
        end = QPointF(d.x() - R * 0.5, d.y() - R * 0.87)
        lift = c.y() - R - 85
        c1 = QPointF(start.x() + 20, lift)
        c2 = QPointF(end.x() - 20, lift)
        path = QPainterPath(start)
        path.cubicTo(c1, c2, end)
        p.setPen(QPen(color, 2))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)
        self._arrow_head(p, end, self._unit(c2, end), color)
        p.setFont(self._font())
        self._label(p, QPointF((start.x() + end.x()) / 2, 0.25 * start.y() + 0.75 * lift), text, color)

    # ── drawing ──────────────────────────────────────────────
    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        p.fillRect(self.rect(), self.BG)
        p.setFont(self._font())

        if self.fa is None:
            p.setPen(self.HINT)
            p.drawText(self.rect().adjusted(20, 20, -20, -20), Qt.AlignCenter | Qt.TextWordWrap, self.message)
            return

        fa, pos, R = self.fa, self._pos, self.R
        used = set(zip(self.walk, self.walk[1:]))          # (from, to) arrows on the token's path
        visited = set(self.walk)

        # title
        p.setPen(self.TEXT)
        p.setFont(self._font(15))
        p.drawText(QPointF(self.PAD, self.PAD), f"FA for {fa.name}   →   token {fa.token}")
        p.setFont(self._font(13, False))
        p.setPen(self.HINT)
        p.drawText(QPointF(self.PAD, self.PAD + 22), "all = any character,  ~x = any character except x")
        p.setFont(self._font())

        # start arrow into state 1
        s1 = pos[fa.start]
        col = self.PATH if self.walk else self.EDGE
        p.setPen(QPen(col, 2))
        p.drawLine(QPointF(s1.x() - R - 45, s1.y()), QPointF(s1.x() - R, s1.y()))
        self._arrow_head(p, QPointF(s1.x() - R, s1.y()), QPointF(1, 0), col)

        for st in self._states:
            c = pos[st]
            loops = []
            for label, _, nxt in fa.trans.get(st, []):
                color = self.PATH if (st, nxt) in used else self.EDGE
                if nxt == st:
                    loops.append((label, color))
                elif nxt == FA_ERROR:
                    self._to_error(p, c, label, self.ERR)
                elif nxt in pos:
                    d = pos[nxt]
                    if abs(self._states.index(nxt) - self._states.index(st)) > 1:
                        self._arc(p, c, d, label, color)    # jumps over a state: arc above the row
                        continue
                    u = self._unit(c, d)
                    a = QPointF(c.x() + u.x() * R, c.y() + u.y() * R)
                    b = QPointF(d.x() - u.x() * R, d.y() - u.y() * R)
                    p.setPen(QPen(color, 2))
                    p.drawLine(a, b)
                    self._arrow_head(p, b, u, color)
                    self._label(p, QPointF((a.x() + b.x()) / 2, (a.y() + b.y()) / 2 - 14), label, color)
            other = fa.other.get(st, FA_ERROR)
            if other == st:
                loops.append((fa_other_label(fa, st), self.PATH if (st, st) in used else self.EDGE))
            elif other == FA_ERROR:
                self._to_error(p, c, fa_other_label(fa, st), self.ERR)
            if loops:
                color = self.PATH if any(cl == self.PATH for _, cl in loops) else self.EDGE
                self._loop(p, c, ", ".join(l for l, _ in loops), color)

        # states (drawn last so arrows end on their border)
        for st in self._states:
            c = pos[st]
            color = self.PATH if st in visited else self.EDGE
            p.setPen(QPen(color, 2))
            p.setBrush(self.FILL)
            p.drawEllipse(c, R, R)
            if st in fa.finals:
                p.drawEllipse(c, R - 5, R - 5)
            p.setBrush(Qt.NoBrush)
            p.setPen(color if st in visited else self.TEXT)
            p.drawText(QRectF(c.x() - R, c.y() - R, 2 * R, 2 * R), Qt.AlignCenter, st)

        # error state with its loop on 'all'
        e = self._err
        rect = QRectF(e.x() - self.ERR_W / 2, e.y() - self.ERR_H / 2, self.ERR_W, self.ERR_H)
        self._loop(p, e, "all", self.ERR, below=True)
        p.setPen(QPen(self.ERR, 2))
        p.setBrush(self.FILL)
        p.drawEllipse(rect)
        p.setBrush(Qt.NoBrush)
        p.drawText(rect, Qt.AlignCenter, "error")

    def _to_error(self, p: QPainter, c: QPointF, text: str, color: QColor):
        u = self._unit(c, self._err)
        a = QPointF(c.x() + u.x() * self.R, c.y() + u.y() * self.R)
        b = self._err_edge(u)
        pen = QPen(color, 1.6, Qt.DashLine)
        p.setPen(pen)
        p.drawLine(a, b)
        self._arrow_head(p, b, u, color)
        # label a third of the way down, pushed outward so neighbouring labels do not overlap
        t = 0.33
        p.setFont(self._font(13))
        at = QPointF(a.x() + (b.x() - a.x()) * t, a.y() + (b.y() - a.y()) * t)
        half = QFontMetrics(p.font()).width(text) / 2 + 8
        if u.x() > 0.05:        # line goes down-right: label on its left
            at = QPointF(at.x() - half, at.y())
        elif u.x() < -0.05:     # line goes down-left: label on its right
            at = QPointF(at.x() + half, at.y())
        self._label(p, at, text, color)
        p.setFont(self._font())


# ─────────────────────────────────────────────────────────────
# Results Panel
# ─────────────────────────────────────────────────────────────

class ResultsPanel(QWidget):
    """Phases 1-3 (tokens ... semantic analysis), the same for both compilers.

    A subclass adds the tabs of the last phase(s) (_add_phase_tabs / show_extra) and says how
    identifiers, trees and tokens are named (the hooks below)."""

    span_selected = pyqtSignal(int, int, int)  # line, col, length

    LEGEND_ID = "id3"                          # example identifier used in the legend of the semantic tree

    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        self.tabs = QTabWidget()

        self.tok_table = make_table(["#", "Lexeme", "Token type", "Line:Col"], [60, 220, 220])
        self.stream_output = QTextEdit()
        self.stream_output.setReadOnly(True)
        self.stream_output.setFont(QFont("Courier New", 13))
        self.sym_table = make_table(["ID", "Identifier", "First seen (Line:Col)", "Occurrences"],
                                    [60, 260, 200])
        self.com_table = make_table(["Line:Col", "Comment  (newlines shown as \\n)"], [100])
        self.err_table = make_table(["Line:Col", "Message"], [100])

        # syntax tree: drawn diagram + the same tree as plain text
        self.tree_diagram = TreeDiagram(self.label_color)
        tree_scroll = QScrollArea()
        tree_scroll.setWidgetResizable(True)
        tree_scroll.setWidget(self.tree_diagram)
        self.tree_text = QTextEdit()
        self.tree_text.setReadOnly(True)
        self.tree_text.setLineWrapMode(QTextEdit.NoWrap)
        self.tree_text.setFont(QFont("Courier New", 13))
        tree_tabs = QTabWidget()
        tree_tabs.addTab(tree_scroll, "Diagram")
        tree_tabs.addTab(self.tree_text, "Text")

        self.p_tokens = titled("Token List", self.tok_table)
        self.p_stream = titled("Token Stream", self.stream_output)
        self.p_symbols = titled("Symbol Table", self.sym_table)
        self.p_comments = titled("Comments (ignored by the scanner)", self.com_table)
        self.p_errors = titled("Errors (lexical, syntax and semantic)", self.err_table)
        self.p_tree = titled("Syntax Tree", tree_tabs)
        self.tabs.addTab(self.p_tokens, "⬡  Tokens")
        self.tabs.addTab(self.p_stream, "≡  Stream")
        self.tabs.addTab(self.p_symbols, "𝑆  Symbols")
        self.tabs.addTab(self.p_comments, "//  Comments")
        self.tabs.addTab(self.p_errors, "⚠  Errors")
        self.tabs.addTab(self.p_tree, "🌳  Syntax Tree")

        # phase 3: semantic analysis (summary, typed symbol table, typed tree)
        self.sem_summary = make_text()
        self.sem_table = make_table(["ID", "Variable", "Role", "Entered", "Converted", "Type"],
                                    [60, 120, 150, 90, 90])
        self.sem_diagram = TreeDiagram(self.label_color)
        self.sem_diagram.set_tree(None, "No semantic tree yet.")
        sem_scroll = QScrollArea()
        sem_scroll.setWidgetResizable(True)
        sem_scroll.setWidget(self.sem_diagram)
        legend = QLabel("inttofloat = an int converted to float  (float on top, original int below: "
                        "60.0 / 60, " + self.LEGEND_ID + "(float) / " + self.LEGEND_ID + "(int))")
        legend.setObjectName("section")
        typed_page = QWidget()
        tp = QVBoxLayout(typed_page)
        tp.setContentsMargins(0, 4, 0, 0)
        tp.addWidget(legend)
        tp.addWidget(sem_scroll)
        sem_tabs = QTabWidget()
        sem_tabs.addTab(self.sem_summary, "Summary")
        sem_tabs.addTab(self.sem_table, "Variables")
        sem_tabs.addTab(typed_page, "Semantic tree")
        self.p_sem = titled("Semantic Analysis", sem_tabs)
        self.tabs.addTab(self.p_sem, "⚙  Semantic")

        self._add_phase_tabs()          # the last phase(s): different in each tab

        layout.addWidget(self.tabs)

        for table in (self.tok_table, self.sym_table, self.com_table, self.err_table):
            table.itemSelectionChanged.connect(lambda t=table: self._row_selected(t))

    def set_tab(self, page, text: str):
        """Change the text of the tab that holds `page` (tabs are found by page, not by position)."""
        self.tabs.setTabText(self.tabs.indexOf(page), text)

    # ── what differs between the compilers (see LexerResultsPanel / HybridResultsPanel) ──
    def _add_phase_tabs(self):                      # tabs of the last phase(s)
        raise NotImplementedError

    def show_extra(self, extra, sem):               # fill them (extra = Pipeline / Execution, or None)
        raise NotImplementedError

    def ids_of(self, tokens) -> dict:               # identifier name -> id shown from the tokens on
        raise NotImplementedError

    def type_text(self, token, ids) -> str:         # "Token type" column
        raise NotImplementedError

    def stream_of(self, tokens, ids) -> str:        # the Stream tab
        raise NotImplementedError

    def syntax_tree(self, root):                    # tree as drawn in the Syntax Tree tab
        raise NotImplementedError

    def sem_tree(self, sem_root):                   # tree as drawn in the Semantic tab
        raise NotImplementedError

    def render_tree(self, node) -> str:             # a tree as text
        raise NotImplementedError

    def label_color(self, label) -> str:            # node colour in the diagrams
        raise NotImplementedError

    def _row_selected(self, table):
        rows = table.selectionModel().selectedRows()
        if not rows:
            return
        item = table.item(rows[0].row(), 0)
        span = item.data(Qt.UserRole) if item else None
        if span:
            self.span_selected.emit(int(span[0]), int(span[1]), int(span[2]))

    def show_results(self, lexer, root=None,
                     parse_error=None, sem=None, pipe=None,
                     sem_errors=(), missing=(), invalid=()):
        tokens = lexer.tokens
        self._tokens = tokens
        ids = self.ids_of(tokens)  # identifier name -> id1 / V1, ...

        for table in (self.tok_table, self.sym_table, self.com_table, self.err_table):
            table.setRowCount(0)

        # tokens (identifiers are shown as id1, id2, ...)
        for i, t in enumerate(tokens, 1):
            add_row(self.tok_table, (i, t.lexeme, self.type_text(t, ids), f"{t.line}:{t.col}"),
                    span=(t.line, t.col, len(t.lexeme)), colors={2: type_color(t.type)})

        # token stream (compact, source-like display)
        self.stream_output.setPlainText(self.stream_of(tokens, ids))

        # symbol table (first appearance order)
        symbols: dict[str, list] = {}
        for t in tokens:
            if t.type == "IDENTIFIER":
                entry = symbols.setdefault(t.lexeme, [t, 0])
                entry[1] += 1
        for name, (first, count) in symbols.items():
            add_row(self.sym_table, (ids[name], name, f"{first.line}:{first.col}", count),
                    span=(first.line, first.col, len(name)),
                    colors={0: COLOR_IDENT, 1: COLOR_IDENT})

        # comments
        for c in lexer.comments:
            add_row(self.com_table, (f"{c.line}:{c.col}", c.lexeme.replace("\n", "\\n")),
                    span=(c.line, c.col, len(c.lexeme)), colors={1: "#888899"})

        # errors (lexical ones first, then the syntax error if there is one)
        for e in lexer.errors:
            add_row(self.err_table, (f"{e.line}:{e.col}", e.message),
                    span=(e.line, e.col, e.length), colors={1: "#ff6666"})
        if parse_error is not None:
            add_row(self.err_table,
                    (f"{parse_error.line}:{parse_error.col}", f"Syntax error: {parse_error.message}"),
                    span=error_span(tokens, parse_error), colors={1: "#ff6666"})
        for e in sem_errors:
            add_row(self.err_table, (f"{e.line}:{e.col}", f"Semantic error: {e.message}"),
                    span=error_span(tokens, e), colors={1: "#ff6666"})

        # syntax tree
        if root is not None:
            shown = self.syntax_tree(root)
            self.tree_diagram.set_tree(shown)
            self.tree_text.setPlainText(self.render_tree(shown))
        else:
            if lexer.errors:
                msg = "No syntax tree yet: fix the lexical errors first."
            elif parse_error is not None:
                msg = (f"No syntax tree: syntax error at {parse_error.line}:{parse_error.col}\n\n"
                       f"{parse_error.message}")
            else:
                msg = "Analyze some source code to see its syntax tree."
            self.tree_diagram.set_tree(None, msg)
            self.tree_text.setPlainText(msg)

        self.set_tab(self.p_tokens, f"⬡  Tokens ({len(tokens)})")
        self.set_tab(self.p_symbols, f"𝑆  Symbols ({len(symbols)})")
        self.set_tab(self.p_comments, f"//  Comments ({len(lexer.comments)})")
        n_errors = len(lexer.errors) + (parse_error is not None) + len(sem_errors)
        self.set_tab(self.p_errors, f"⚠  Errors ({n_errors})")

        self.show_semantic(tokens, root, sem, sem_errors, missing, invalid)
        self.show_extra(pipe, sem)

    # ── phase 3 ──────────────────────────────────────────────
    def show_semantic(self, tokens, root, sem, sem_errors, missing, invalid):
        self.sem_table.setRowCount(0)
        ok = sem is not None and not sem.errors

        if root is None or sem is None:
            msg = "No semantic analysis yet: the program needs a valid syntax tree first."
            self.sem_summary.setPlainText(msg)
            self.sem_diagram.set_tree(None, msg)
            self.set_tab(self.p_sem, "⚙  Semantic")
            return

        lines = []
        for e in sem_errors:
            lines.append(f"Semantic error at {e.line}:{e.col}: {e.message}")
        if missing:
            lines.append("Waiting for input values: " + ", ".join(missing))
            lines.append("  -> type them in the 'Input values' box on the left "
                         "(an int like 5, or a float like 2.5).")
        if invalid:
            lines.append("Not a valid number (digits with an optional '.'): " + ", ".join(invalid))

        if ok:
            lines.append(f"Program type: {sem.prog_type}")
            lines.append("")
            lines.append("Float check:")
            if sem.float_sources:
                lines += [f"  float found: {s}" for s in sem.float_sources]
                lines.append("  -> at least one float exists, so the WHOLE program is float")
            else:
                lines.append("  no float found -> the program is int")
            if sem.conversions:
                lines.append("")
                lines.append("Conversions to float:")
                lines += [f"  {c}" for c in sem.conversions]
            ids = self.ids_of(tokens)
            names = {i: n for n, i in ids.items()}  # id -> identifier name
            if sem.entered:
                lines.append("")
                lines.append("Input values:")
                lines += [f"  {i} ({names.get(i, i)}) = {t}"
                          + (f"  ->  {sem.final_inputs[i]}" if sem.final_inputs[i] != t else "")
                          for i, t in sem.entered.items()]

            type_color_ = COLOR_NUMBER if sem.prog_type == "float" else COLOR_RESERVED
            for ident, t in sem.symbols.items():
                add_row(self.sem_table,
                        (ident, names.get(ident, "?"), sem.roles[ident], sem.entered.get(ident, "-"),
                         sem.final_inputs.get(ident, "-"), t),
                        colors={0: COLOR_IDENT, 1: COLOR_IDENT, 5: type_color_})
            self.sem_diagram.set_tree(self.sem_tree(sem.root))
            self.set_tab(self.p_sem, f"⚙  Semantic ({sem.prog_type})")
        else:
            self.sem_diagram.set_tree(None, "No semantic tree: see the Summary tab.")
            self.set_tab(self.p_sem, "⚙  Semantic")
        self.sem_summary.setPlainText("\n".join(lines))


class LexerResultsPanel(ResultsPanel):
    """Results of the Lexer tab: phases 1-3 plus intermediate code, optimizer, assembly and run."""

    regs_changed = pyqtSignal()                # the register count of the code generator changed

    def _add_phase_tabs(self):
        # phase 4: three-address code
        self.tac_text = make_text()
        self.p_tac = titled("Intermediate Code (three-address code)", self.tac_text)
        self.tabs.addTab(self.p_tac, "⇄  Intermediate")

        # phase 5: optimizer (before / after + what was done)
        self.opt_before = make_text()
        self.opt_after = make_text()
        self.opt_log = make_table(["#", "Pass", "Change"], [50, 110])
        self.opt_summary = QLabel("")
        self.opt_summary.setObjectName("section")
        code_split = QSplitter(Qt.Horizontal)
        code_split.addWidget(titled("Before", self.opt_before))
        code_split.addWidget(titled("After (optimized)", self.opt_after))
        opt_split = QSplitter(Qt.Vertical)
        opt_split.addWidget(code_split)
        opt_split.addWidget(titled("Optimizations applied", self.opt_log))
        opt_split.setSizes([300, 260])
        opt_page = QWidget()
        op = QVBoxLayout(opt_page)
        op.setContentsMargins(0, 0, 0, 0)
        op.addWidget(self.opt_summary)
        op.addWidget(opt_split, 1)
        self.p_opt = titled("Code Optimizer", opt_page)
        self.tabs.addTab(self.p_opt, "⚡  Optimizer")

        # phase 6: assembly
        self.asm_text = make_text()
        self.asm_note = QLabel("")
        self.asm_note.setObjectName("section")
        self.asm_note.setWordWrap(True)
        self.asm_isa = QLabel("")           # instruction set / how inttofloat is handled
        self.asm_isa.setObjectName("section")
        self.asm_isa.setWordWrap(True)
        self.regs_spin = QSpinBox()
        self.regs_spin.setRange(1, 12)
        self.regs_spin.setValue(6)
        self.regs_spin.setToolTip("Registers available for temporaries; temporaries that do not fit are spilled to memory")
        self.regs_spin.valueChanged.connect(lambda _v: self.regs_changed.emit())
        asm_page = QWidget()
        ap = QVBoxLayout(asm_page)
        ap.setContentsMargins(0, 0, 0, 0)
        regs_row = QHBoxLayout()
        regs_row.addWidget(QLabel("Registers for temporaries:"))
        regs_row.addWidget(self.regs_spin)
        regs_row.addStretch()
        ap.addLayout(regs_row)
        ap.addWidget(self.asm_text, 1)
        ap.addWidget(self.asm_note)
        ap.addWidget(self.asm_isa)
        self.p_asm = titled("Code Generator (assembly)", asm_page)
        self.tabs.addTab(self.p_asm, "▤  Assembly")

        # execution check
        self.run_status = QLabel("")
        self.run_status.setObjectName("header")
        self.run_text = make_text()
        run_page = QWidget()
        rp = QVBoxLayout(run_page)
        rp.setContentsMargins(0, 0, 0, 0)
        rp.addWidget(self.run_status)
        rp.addWidget(self.run_text, 1)
        self.p_run = titled("Execution check (with the input values)", run_page)
        self.tabs.addTab(self.p_run, "▶  Run")

        # phase 1: finite automata, placed right after the Tokens tab
        self._add_fa_tab()


    # ── phase 1: finite automata ─────────────────────────────
    def _add_fa_tab(self):
        self._fa_index = fa_by_name()
        self._fa_tokens = []                        # tokens in the order of the trace table

        self.fa_trace = make_table(["#", "Lexeme", "Accepted by FA", "Path through the FA"],
                                   [50, 140, 210])
        self.fa_list = make_table(["Finite automaton", "Token"], [190])
        for fa in ALL_FAS:
            color = type_color(fa.token) if fa.token not in ("COMMENT", "WHITESPACE") else "#888899"
            add_row(self.fa_list, (fa.name, fa.token), colors={1: color})

        self.fa_title = QLabel("Click a token to see the FA that accepted it, "
                               "or pick any FA from the list.")
        self.fa_title.setObjectName("section")
        self.fa_title.setWordWrap(True)
        self.fa_diagram = FADiagram()
        fa_scroll = QScrollArea()
        fa_scroll.setWidgetResizable(True)
        fa_scroll.setWidget(self.fa_diagram)
        self.fa_text = make_text()

        view_tabs = QTabWidget()
        view_tabs.addTab(fa_scroll, "Diagram")
        view_tabs.addTab(self.fa_text, "Transitions")
        view_page = QWidget()
        vp = QVBoxLayout(view_page)
        vp.setContentsMargins(0, 0, 0, 0)
        vp.addWidget(self.fa_title)
        vp.addWidget(view_tabs, 1)

        bottom = QSplitter(Qt.Horizontal)
        bottom.addWidget(titled("All automata (one per token)", self.fa_list))
        bottom.addWidget(view_page)
        bottom.setSizes([300, 700])

        split = QSplitter(Qt.Vertical)
        split.addWidget(titled("Tokens and the FA that accepted each one", self.fa_trace))
        split.addWidget(bottom)
        split.setSizes([220, 480])

        self.p_fa = titled("Finite Automata (start state 1, final state = double circle, error loops on all)", split)
        self.tabs.insertTab(self.tabs.indexOf(self.p_tokens) + 1, self.p_fa, "⟳  Automata")

        self.fa_trace.itemSelectionChanged.connect(lambda: self._row_selected(self.fa_trace))
        self.fa_trace.itemSelectionChanged.connect(self._fa_token_selected)
        self.fa_list.itemSelectionChanged.connect(self._fa_list_selected)
        self._draw_fa(ALL_FAS[0])

    def _draw_fa(self, fa, token=None):
        if token is None:
            self.fa_diagram.set_fa(fa)
            self.fa_title.setText(f"FA for {fa.name}  →  token {fa.token}")
        else:
            walk = fa_walk(fa, token.lexeme, token.path)
            self.fa_diagram.set_fa(fa, walk)
            self.fa_title.setText(f"'{token.lexeme}'  (line {token.line}, col {token.col})  accepted by the "
                                  f"FA for {fa.name}:   {token.path}")
        self.fa_text.setPlainText("\n".join(fa.describe()))

    def _fa_token_selected(self):
        rows = self.fa_trace.selectionModel().selectedRows()
        if not rows or rows[0].row() >= len(self._fa_tokens):
            return
        tok = self._fa_tokens[rows[0].row()]
        fa = self._fa_index.get(getattr(tok, "fa", ""))
        if fa is None:
            return
        self.fa_list.blockSignals(True)
        self.fa_list.selectRow(ALL_FAS.index(fa))
        self.fa_list.blockSignals(False)
        self._draw_fa(fa, tok)

    def _fa_list_selected(self):
        rows = self.fa_list.selectionModel().selectedRows()
        if rows:
            self._draw_fa(ALL_FAS[rows[0].row()])

    def show_fa(self, tokens):
        rows = self.fa_trace.selectionModel().selectedRows()
        previous = rows[0].row() if rows else -1    # keep the selected token while the user types
        self.fa_trace.blockSignals(True)
        self.fa_trace.setRowCount(0)
        self._fa_tokens = list(tokens)
        for i, t in enumerate(tokens, 1):
            add_row(self.fa_trace, (i, t.lexeme, getattr(t, "fa", ""), getattr(t, "path", "")),
                    span=(t.line, t.col, len(t.lexeme)),
                    colors={1: type_color(t.type), 2: type_color(t.type), 3: "#00ff88"})
        if 0 <= previous < len(tokens):
            self.fa_trace.selectRow(previous)
        self.fa_trace.blockSignals(False)
        if 0 <= previous < len(tokens):
            self._fa_token_selected()
        self.set_tab(self.p_fa, f"⟳  Automata ({len(tokens)})")

    # ── what differs from the Hybrid panel ───────────────────
    def ids_of(self, tokens):
        return identifier_ids(tokens)              # identifier name -> id1, id2, ...

    def type_text(self, t, ids):
        return display_type(t, ids)

    def stream_of(self, tokens, ids):
        return "".join(ids[t.lexeme] if t.type == "IDENTIFIER" else t.lexeme for t in tokens)

    def syntax_tree(self, root):
        return root

    def sem_tree(self, root):
        return display_tree(root)

    def render_tree(self, node):
        return draw_tree(node)

    def label_color(self, label):
        return node_color(label)

    def regs(self) -> int:
        return self.regs_spin.value()

    def show_extra(self, extra, sem):
        self.show_fa(self._tokens)
        self.show_codegen(extra, sem)

    # ── phases 4-6 and the execution check ───────────────────
    def show_codegen(self, pipe, sem):
        if pipe is None:
            if sem is None:
                msg = "Nothing to generate yet: the program needs a valid syntax tree first."
            else:
                msg = ("Nothing to generate yet: finish the semantic analysis first\n"
                       "(see the Semantic tab - input values or errors).")
            for box in (self.tac_text, self.opt_before, self.opt_after, self.asm_text, self.run_text):
                box.setPlainText(msg)
            self.opt_log.setRowCount(0)
            self.opt_summary.setText("")
            self.asm_note.setText("")
            self.asm_isa.setText("")
            self.run_status.setText("")
            self.set_tab(self.p_tac, "⇄  Intermediate")
            self.set_tab(self.p_opt, "⚡  Optimizer")
            self.set_tab(self.p_asm, "▤  Assembly")
            self.set_tab(self.p_run, "▶  Run")
            return

        is_float = sem.prog_type == "float"
        n_tac, n_opt = len(pipe.tac), len(pipe.optimized)

        self.tac_text.setPlainText(code_text(pipe.tac))

        self.opt_before.setPlainText(code_text(pipe.tac))
        self.opt_after.setPlainText(code_text(pipe.optimized))
        self.opt_log.setRowCount(0)
        for n, entry in enumerate(pipe.opt_log, 1):
            kind, change = split_log(entry)
            add_row(self.opt_log, (n, kind, change), colors={1: COLOR_RESERVED})
        self.opt_summary.setText(f"{n_tac} → {n_opt} instructions  ·  "
                                 f"{len(pipe.opt_log)} change(s) applied"
                                 + ("  ·  no inttofloat in the optimized code (int literals folded, "
                                    "int variables converted when loaded)" if is_float else ""))

        self.asm_text.setPlainText("\n".join(_c.format_asm(a) for a in pipe.asm))
        regs_note, isa_note = asm_notes(pipe, is_float)
        self.asm_note.setText(regs_note)
        self.asm_isa.setText(isa_note)

        ok, lines = run_report(sem, pipe.runs)
        self.run_status.setText("✓  All three versions give the same result" if ok
                                else "✗  " + lines[0] if lines[0].startswith("Run-time")
                                else "✗  The versions disagree")
        self.run_status.setStyleSheet(f"color: {'#00ff88' if ok else '#ff6666'};")
        self.run_text.setPlainText("\n".join(lines))

        self.set_tab(self.p_tac, f"⇄  Intermediate ({n_tac})")
        self.set_tab(self.p_opt, f"⚡  Optimizer ({n_tac}→{n_opt})")
        self.set_tab(self.p_asm, f"▤  Assembly ({len(pipe.asm)})")
        self.set_tab(self.p_run, "▶  Run")

class HybridResultsPanel(ResultsPanel):

    LEGEND_ID = "V3"

    # ── what differs from the Lexer panel ────────────────────
    def ids_of(self, tokens):
        return _h.v_ids(tokens)                    # identifier name -> V1, V2, ...

    def type_text(self, t, ids):
        return _h.token_label(t, ids)              # V1 for identifiers, IS for '=' and ':='

    def stream_of(self, tokens, ids):
        return _h.stream_text(tokens, ids)

    def syntax_tree(self, root):
        return _h.to_hybrid(root)                  # '=' / ':=' drawn as 'is'

    def sem_tree(self, root):
        return _h.to_hybrid(_h.display_tree(root))

    def render_tree(self, node):
        return _h.draw_tree(node)

    def label_color(self, label):
        return hybrid_node_color(label)

    # ── phase 4: direct execution ────────────────────────────
    def _add_phase_tabs(self):
        self._steps = []                            # the Step objects, in the order of the table
        self.run_status = QLabel("")
        self.run_status.setObjectName("header")

        self.steps_table = make_table(["#", "Statement", "Result"], [32, 160])
        self.step_title = QLabel("")
        self.step_title.setObjectName("section")
        self.step_title.setWordWrap(True)
        self.step_tree = TreeDiagram(self.label_color, fit=True)    # fits the pane: no scrolling
        self.step_tree.set_tree(None, "Nothing executed yet.")
        self.val_table = make_table(["ID", "Variable", "Type", "Value", "History"],
                                    [70, 140, 130, 130])

        detail_page = QWidget()
        dl = QVBoxLayout(detail_page)
        dl.setContentsMargins(0, 0, 0, 0)
        dl.addWidget(self.step_title)
        dl.addWidget(self.step_tree, 1)

        top = QSplitter(Qt.Horizontal)
        top.addWidget(titled("Statements", self.steps_table))
        top.addWidget(detail_page)
        top.setSizes([250, 610])

        body = QSplitter(Qt.Vertical)
        body.addWidget(top)
        body.addWidget(titled("Symbol table (identifiers and their values)", self.val_table))
        body.setSizes([330, 300])

        run_page = QWidget()
        rp = QVBoxLayout(run_page)
        rp.setContentsMargins(0, 0, 0, 0)
        rp.addWidget(self.run_status)
        rp.addWidget(body, 1)
        self.p_exec = titled("Direct Execution (no intermediate code)", run_page)
        self.tabs.addTab(self.p_exec, "▶  Execution")

        for table in (self.steps_table, self.val_table):
            table.itemSelectionChanged.connect(lambda t=table: self._row_selected(t))
        self.steps_table.itemSelectionChanged.connect(self._step_selected)

    def _step_selected(self):
        rows = self.steps_table.selectionModel().selectedRows()
        if rows:
            self._fill_step(rows[0].row())

    def _fill_step(self, index: int):
        if not 0 <= index < len(self._steps):
            return
        step = self._steps[index]
        if step.error:
            self.step_title.setText(f"Step {step.n}:  {step.text}    →    error: {step.error}")
            self.step_tree.set_tree(step.before)
        else:
            self.step_title.setText(f"Step {step.n}:  {step.text}    →    "
                                    f"{step.target} = {_h.fmt_value(step.value)}")
            # one tree: the statement with the real values, and the result under the assigned variable
            target, expr = step.before.children
            self.step_tree.set_tree(_h.Node("is", [step.after, expr]))

    def show_extra(self, ex, sem):
        rows = self.steps_table.selectionModel().selectedRows()
        previous = rows[0].row() if rows else -1    # keep the selected step while the user types
        self.steps_table.setRowCount(0)
        self.val_table.setRowCount(0)
        self._steps = []

        if ex is None:
            if sem is None:
                msg = "Nothing to execute yet: the program needs a valid syntax tree first."
            else:
                msg = ("Nothing to execute yet: finish the semantic analysis first\n"
                       "(see the Semantic tab - input values or errors).")
            self.step_tree.set_tree(None, msg)
            self.step_title.setText("")
            self.run_status.setText("")
            self.set_tab(self.p_exec, "▶  Execution")
            return

        # statements
        self._steps = list(ex.steps)
        for step in ex.steps:
            if step.error:
                add_row(self.steps_table, (step.n, step.text, "error"),
                        span=step.span, colors={2: "#ff6666"})
            else:
                add_row(self.steps_table, (step.n, step.text, f"{step.target} = {_h.fmt_value(step.value)}"),
                        span=step.span, colors={2: COLOR_NUMBER})

        # symbol table with the values (identifier, name, type, final value, history)
        names = {i: n for n, i in self.ids_of(self._tokens).items()}
        first = {}
        for t in self._tokens:
            if t.type == "IDENTIFIER":
                first.setdefault(t.lexeme, t)
        type_color_ = COLOR_NUMBER if sem.prog_type == "float" else COLOR_RESERVED
        for ident, typ in sem.symbols.items():
            name = names.get(ident, "?")
            tok = first.get(name)
            value = _h.fmt_value(ex.final[ident]) if ident in ex.final else "-"
            add_row(self.val_table, (ident, name, typ, value, _h.history_text(ex, ident)),
                    span=(tok.line, tok.col, len(name)) if tok else None,
                    colors={0: COLOR_IDENT, 1: COLOR_IDENT, 2: type_color_, 3: COLOR_NUMBER})

        # show a step (the failing one if the run stopped) without moving the cursor in the source
        if ex.steps:
            if ex.error:
                row = len(ex.steps) - 1
            else:
                row = previous if 0 <= previous < len(ex.steps) else 0
            self.steps_table.blockSignals(True)
            self.steps_table.selectRow(row)
            self.steps_table.blockSignals(False)
            self._fill_step(row)
        else:
            self.step_tree.set_tree(None, ex.error or "Nothing was executed.")
            self.step_title.setText("")

        if ex.error:
            self.run_status.setText(f"✗  Run-time error: {ex.error}")
            self.run_status.setStyleSheet("color: #ff6666;")
        else:
            self.run_status.setText(f"✓  Executed {len(ex.steps)} statement(s)")
            self.run_status.setStyleSheet("color: #00ff88;")
        self.set_tab(self.p_exec, f"▶  Execution ({len(ex.steps)})")


class CompilerPage(QWidget):
    """One compiler tab: the input panel on the left, the results of every phase on the right.

    Both tabs use this layout. A subclass chooses the engine module (`mod`), the examples and the
    results panel, and says how the last phase is run (`build_extra`) and reported."""

    status_changed = pyqtSignal(str)        # new status-bar message (shown by the main window)

    mod = None                              # the engine module: Lexer.py or Hybrid.py
    EXAMPLES: list = []                     # (button label, source code)
    SUBTITLE = ""                           # phases listed in the window header
    SAVE_NAME = "compiler_output.txt"
    LATER_PHASES = "3-6"                    # phases that wait for the input values

    def __init__(self):
        super().__init__()
        self.lexer = None
        self.tree_root: Node | None = None
        self.parse_error = None
        self.error_spans: list[tuple[int, int, int]] = []
        self.hl_span: tuple[int, int, int] | None = None
        self._line_starts = [0]
        self.sem = None                              # SemanticResult of the last analysis
        self.pipeline = None                         # output of the last phase (Pipeline / Execution)
        self.input_edits: dict[str, QLineEdit] = {}  # one box per input variable, keyed by its name
        self._input_pairs: list[tuple[str, str]] = []  # (name, id) of the boxes currently shown
        self._remembered: dict[str, str] = {}        # last value typed for each variable name

        self.status_text = "Ready — enter source code to begin."
        self.status = _StatusProxy(self)

        self.live_timer = QTimer(self)
        self.live_timer.setSingleShot(True)
        self.live_timer.setInterval(300)
        self.live_timer.timeout.connect(lambda: self.analyze(auto_tab=False))

        self._build_ui()

        self.source_edit.setPlainText(self.EXAMPLES[0][1])
        self.analyze()

    # ── what a compiler tab has to provide ───────────────────
    def make_results(self):
        raise NotImplementedError

    def fill_reference(self, table):
        raise NotImplementedError

    def build_extra(self, sem, names):
        """Run the last phase(s) for a program with a valid semantic result."""
        raise NotImplementedError

    def done_message(self, n_tok, n_sym, sem, extra) -> str:
        raise NotImplementedError

    def report_text(self) -> str:
        raise NotImplementedError

    def extra_error_spans(self, extra) -> list:
        """Source spans to underline because of the last phase (run-time errors)."""
        return []

    # ── UI ───────────────────────────────────────────────────
    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 6, 0, 0)

        splitter = QSplitter(Qt.Horizontal)

        # ── left panel: input ──
        left = QWidget()
        left.setMaximumWidth(440)
        left.setMinimumWidth(340)
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 4, 0)

        input_label = QLabel("INPUT")
        input_label.setObjectName("section")
        left_layout.addWidget(input_label)

        self.input_tabs = QTabWidget()

        # source tab
        src_tab = QWidget()
        st = QVBoxLayout(src_tab)
        st.setSpacing(8)
        sl = QLabel("Source Code")
        sl.setObjectName("header")
        st.addWidget(sl)
        st.addWidget(QLabel("Enter the equation / program to scan:"))

        self.source_edit = QTextEdit()
        self.source_edit.setAcceptRichText(False)
        self.source_edit.setFont(QFont("Courier New", 14))
        self.source_edit.setPlaceholderText("e.g.  y=x*2.0+z*3.0*r")
        self.source_edit.setMinimumHeight(90)
        self.source_edit.textChanged.connect(self._on_text_changed)
        st.addWidget(self.source_edit, 1)

        ex_label = QLabel("Quick Examples:")
        ex_label.setObjectName("section")
        st.addWidget(ex_label)
        grid = QGridLayout()
        grid.setSpacing(4)
        for i, (name, code) in enumerate(self.EXAMPLES):
            btn = QPushButton(name)
            btn.setObjectName("secondary")
            btn.setFont(QFont("Segoe UI", 10))
            btn.setMinimumHeight(30)
            btn.setStyleSheet("padding: 4px 6px;")
            btn.clicked.connect(lambda checked, c=code: self._load_example(c))
            grid.addWidget(btn, i // 3, i % 3)
        st.addLayout(grid)

        # input values for the variables the program uses before assigning them
        self.inputs_box = QGroupBox("Input values")
        box_lay = QVBoxLayout(self.inputs_box)
        box_lay.setSpacing(4)
        hint = QLabel("Variables used before being assigned. "
                      "One float makes the whole program float.")
        hint.setObjectName("section")
        hint.setWordWrap(True)
        box_lay.addWidget(hint)
        inputs_scroll = QScrollArea()
        inputs_scroll.setWidgetResizable(True)
        inputs_scroll.setFrameShape(QFrame.NoFrame)
        inputs_scroll.setMinimumHeight(80)
        inputs_scroll.setMaximumHeight(150)
        inputs_holder = QWidget()
        self.inputs_form = QFormLayout(inputs_holder)
        self.inputs_form.setContentsMargins(0, 0, 0, 0)
        inputs_scroll.setWidget(inputs_holder)
        box_lay.addWidget(inputs_scroll)
        self.inputs_box.setVisible(False)
        st.addWidget(self.inputs_box)

        live_row = QHBoxLayout()
        self.live_check = QCheckBox("Live analysis (re-scan as you type)")
        self.live_check.setChecked(True)
        live_row.addWidget(self.live_check)
        live_row.addStretch()
        st.addLayout(live_row)

        analyze_btn = QPushButton("Analyze  →")
        analyze_btn.setFont(QFont("Segoe UI", 13, QFont.Bold))
        analyze_btn.setMinimumHeight(40)
        analyze_btn.setToolTip("Ctrl+Enter")
        analyze_btn.clicked.connect(lambda: self.analyze())
        st.addWidget(analyze_btn)

        btn_row = QHBoxLayout()
        open_btn = QPushButton("Open file…")
        open_btn.setObjectName("secondary")
        open_btn.clicked.connect(self.open_file)
        save_btn = QPushButton("Save results…")
        save_btn.setObjectName("secondary")
        save_btn.clicked.connect(self.save_results)
        clear_btn = QPushButton("Clear")
        clear_btn.setObjectName("danger")
        clear_btn.clicked.connect(self.clear)
        btn_row.addWidget(open_btn)
        btn_row.addWidget(save_btn)
        btn_row.addStretch()
        btn_row.addWidget(clear_btn)
        st.addLayout(btn_row)

        # reference tab
        ref_table = make_table(["Class", "Lexeme / pattern", "Token"], [110, 150])
        self.fill_reference(ref_table)
        ref_table.setSelectionMode(QAbstractItemView.NoSelection)
        ref_tab = QWidget()
        rt = QVBoxLayout(ref_tab)
        rt.addWidget(titled("Token Reference", ref_table))

        self.input_tabs.addTab(src_tab, "Source")
        self.input_tabs.addTab(ref_tab, "Token Table")
        left_layout.addWidget(self.input_tabs)

        # ── right panel: results ──
        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(4, 0, 0, 0)

        out_label = QLabel("OUTPUT")
        out_label.setObjectName("section")
        right_layout.addWidget(out_label)

        self.results = self.make_results()
        self.results.span_selected.connect(self._highlight)
        right_layout.addWidget(self.results)

        splitter.addWidget(left)
        splitter.addWidget(right)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([400, 840])
        root.addWidget(splitter, 1)

    # ── source handling ──────────────────────────────────────
    def _load_example(self, code: str):
        self.source_edit.setPlainText(code)
        self.analyze()
        self.source_edit.setFocus()

    def clear(self):
        self.source_edit.clear()
        self.analyze()
        self.source_edit.setFocus()

    def open_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Open source file", "", "Text files (*.txt *.src *.tiny);;All files (*)")
        if not path:
            return
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                self.source_edit.setPlainText(f.read())
        except OSError as exc:
            QMessageBox.critical(self, "Open file", f"Could not read the file:\n{exc}")
            return
        self.analyze()

    def _on_text_changed(self):
        if self.live_check.isChecked():
            self.live_timer.start()
        else:
            # the old error marks no longer line up with the text
            self.live_timer.stop()
            self.error_spans = []
            self.hl_span = None
            self.source_edit.setExtraSelections([])

    # ── input values of the program's variables ──────────────
    def _remember(self):
        for name, edit in self.input_edits.items():
            self._remembered[name] = edit.text()

    def _on_inputs_changed(self):
        if self.live_check.isChecked():
            self.live_timer.start()

    def _sync_inputs(self, pairs: list[tuple[str, str]]):
        """Make the input boxes match the program's input variables, given as (name, id)
        pairs (keeps typed values; each box is labelled 'name (id) =')."""
        self._remember()
        if self._input_pairs != pairs:
            while self.inputs_form.rowCount():
                self.inputs_form.removeRow(0)
            self.input_edits = {}
            for name, ident in pairs:
                edit = QLineEdit(self._remembered.get(name, ""))
                edit.setPlaceholderText("int or float")
                edit.textChanged.connect(self._on_inputs_changed)
                self.inputs_form.addRow(f"{name} ({ident}) =", edit)
                self.input_edits[name] = edit
            self._input_pairs = list(pairs)
        self.inputs_box.setVisible(bool(pairs))
        # amber = still empty, red = not a number
        for edit in self.input_edits.values():
            text = edit.text().strip()
            if not text:
                edit.setStyleSheet("border: 1px solid #ffcc66; border-radius: 4px;")
            elif not is_number(text):
                edit.setStyleSheet("border: 1px solid #ff4444; border-radius: 4px;")
            else:
                edit.setStyleSheet("")

    # ── analysis ─────────────────────────────────────────────
    def analyze(self, auto_tab: bool = True):
        self.live_timer.stop()
        m = self.mod                              # the engine of this tab

        src = self.source_edit.toPlainText()
        lexer = m.Lexer(src)
        tokens = lexer.tokenize()
        self.lexer = lexer

        # phase 2: parse only when the scanner found no lexical errors
        ids = self.results.ids_of(tokens)         # identifier name -> id1, id2, ... / V1, V2, ...
        names = {i: n for n, i in ids.items()}    # id -> identifier name
        root, parse_error = None, None
        if tokens and not lexer.errors:
            try:
                root = m.Parser(tokens, (lexer.line, lexer.col), ids).parse()
            except m.ParseError as exc:
                parse_error = exc
        self.tree_root, self.parse_error = root, parse_error

        # phases 3-6: need a syntax tree and a value for every input variable
        sem = pipe = None
        sem_errors, missing, invalid = [], [], []
        self._remember()
        if root is not None:
            by_name = {n: v.strip() for n, v in self._remembered.items() if v.strip()}
            provided = {ids[n]: v for n, v in by_name.items() if n in ids}   # the analyzer works on ids
            analyzer = m.SemanticAnalyzer(root, provided, None, names)
            sem = analyzer.analyze()
            pairs = [(names[i], i) for i in analyzer.inputs]
            self._sync_inputs(pairs)
            sem_errors = [e for e in sem.errors if e.line]       # line 0 = missing / bad input value
            if not sem_errors:
                missing = [f"{n} ({i})" for n, i in pairs if not by_name.get(n)]
                invalid = [f"{n} ({i})" for n, i in pairs
                           if by_name.get(n) and not m.is_number(by_name[n])]
            if not sem.errors:
                pipe = self.build_extra(sem, names)
        elif not tokens:
            self._sync_inputs([])
        self.sem, self.pipeline = sem, pipe

        self._line_starts = [0] + [i + 1 for i, ch in enumerate(src) if ch == "\n"]
        self.error_spans = [(e.line, e.col, e.length) for e in lexer.errors]
        if parse_error is not None:
            self.error_spans.append(error_span(tokens, parse_error))
        for e in sem_errors:
            self.error_spans.append(error_span(tokens, e))
        if pipe is not None:
            self.error_spans += self.extra_error_spans(pipe)
        self.hl_span = None
        self.results.show_results(lexer, root, parse_error, sem, pipe, sem_errors, missing, invalid)
        self._refresh_selections()

        n_tok, n_err = len(tokens), len(lexer.errors)
        n_sym = len({t.lexeme for t in tokens if t.type == "IDENTIFIER"})
        if n_err:
            self.status.showMessage(
                f"✗  {n_err} lexical error(s)  |  {n_tok} tokens — see the Errors tab")
            if auto_tab:
                self.results.tabs.setCurrentWidget(self.results.p_errors)
        elif parse_error is not None:
            self.status.showMessage(
                f"✗  Syntax error at {parse_error.line}:{parse_error.col} — {parse_error.message}")
            if auto_tab:
                self.results.tabs.setCurrentWidget(self.results.p_errors)
        elif sem_errors:
            e = sem_errors[0]
            self.status.showMessage(f"✗  Semantic error at {e.line}:{e.col} — {e.message}")
            if auto_tab:
                self.results.tabs.setCurrentWidget(self.results.p_errors)
        elif n_tok == 0:
            self.status.showMessage("Ready — enter source code to begin.")
        elif pipe is None:
            waiting = ", ".join(missing + invalid)
            self.status.showMessage(
                f"✓  Syntax tree built  |  enter a valid value for {waiting} "
                f"(Input values box, left) to continue with phases {self.LATER_PHASES}")
            if auto_tab and self.results.tabs.currentWidget() is self.results.p_errors:
                self.results.tabs.setCurrentWidget(self.results.p_tree)
        else:
            self.status.showMessage(self.done_message(n_tok, n_sym, sem, pipe))
            if auto_tab and self.results.tabs.currentWidget() is self.results.p_errors:
                self.results.tabs.setCurrentWidget(self.results.p_tree)

    # ── highlighting in the source ───────────────────────────
    def _offset(self, line: int, col: int) -> int:
        line = max(1, min(line, len(self._line_starts)))
        return self._line_starts[line - 1] + col - 1

    def _selection(self, span, fmt):
        line, col, length = span
        doc = self.source_edit.document()
        end_limit = max(doc.characterCount() - 1, 0)
        start = min(self._offset(line, col), end_limit)
        end = min(start + max(length, 1), end_limit)
        cursor = QTextCursor(doc)
        cursor.setPosition(start)
        cursor.setPosition(end, QTextCursor.KeepAnchor)
        sel = QTextEdit.ExtraSelection()
        sel.cursor = cursor
        sel.format = fmt
        return sel

    def _refresh_selections(self):
        err_fmt = QTextCharFormat()
        err_fmt.setBackground(QColor("#3a1a22"))
        err_fmt.setForeground(QColor("#ff8888"))
        err_fmt.setUnderlineStyle(QTextCharFormat.WaveUnderline)
        err_fmt.setUnderlineColor(QColor("#ff4444"))

        hl_fmt = QTextCharFormat()
        hl_fmt.setBackground(QColor("#00ff88"))
        hl_fmt.setForeground(QColor("#0f0f1a"))

        selections = [self._selection(s, err_fmt) for s in self.error_spans]
        if self.hl_span:
            selections.append(self._selection(self.hl_span, hl_fmt))
        self.source_edit.setExtraSelections(selections)

    def _highlight(self, line: int, col: int, length: int):
        self.hl_span = (line, col, length)
        self._refresh_selections()
        # bring the text into view without taking focus away
        cursor = self.source_edit.textCursor()
        cursor.setPosition(min(self._offset(line, col), max(self.source_edit.document().characterCount() - 1, 0)))
        self.source_edit.setTextCursor(cursor)
        self.source_edit.ensureCursorVisible()

    def save_results(self):
        self.analyze()
        path, _ = QFileDialog.getSaveFileName(
            self, "Save results", self.SAVE_NAME, "Text files (*.txt)")
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(self.report_text())
        except OSError as exc:
            QMessageBox.critical(self, "Save results", f"Could not save the file:\n{exc}")
            return
        self.status.showMessage(f"✓  Results saved to {path}")


class LexerPage(CompilerPage):
    """The Lexer tab: phases 1-6 (lexer, syntax tree, semantic, intermediate code, optimizer, code generator)."""

    mod = _c
    EXAMPLES = LEXER_EXAMPLES
    SUBTITLE = ("بلد ديمقراطى")
    SAVE_NAME = "compiler_output.txt"
    LATER_PHASES = "3-6"

    def make_results(self):
        results = LexerResultsPanel()
        results.regs_changed.connect(lambda: self.analyze(auto_tab=False))
        return results

    def fill_reference(self, table):
        fill_token_reference(table, SINGLE_CHAR_TOKENS, "id1, id2, id3, …")

    def build_extra(self, sem, names):
        return build_pipeline(sem, self.results.regs())

    def done_message(self, n_tok, n_sym, sem, pipe) -> str:
        agree, _ = run_report(sem, pipe.runs)
        return (f"✓  Done — {n_tok} tokens, {n_sym} distinct identifiers  |  "
                f"{sem.prog_type} program  |  {len(pipe.tac)} → {len(pipe.optimized)} instructions "
                f"after optimization  |  "
                + ("execution check OK" if agree else "execution check: see the Run tab"))

    def report_text(self) -> str:
        lexer = self.lexer
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            print(f"Source code: {self.source_edit.toPlainText()!r}\n")
            print_tokens(lexer.tokens)
            print_stream(lexer.tokens)
            print_symbol_table(lexer.tokens)
            print_fa_trace(lexer.tokens)
            if lexer.errors:
                print(f"\n{len(lexer.errors)} lexical error(s):")
                for e in lexer.errors:
                    print(f"  Line {e.line}, col {e.col}: {e.message}")
                print("\nSyntax tree skipped because of the lexical errors above.")
            else:
                print("\nLexical analysis completed with no errors.")
                if self.tree_root is not None:
                    print_syntax_tree(self.tree_root)
                elif self.parse_error is not None:
                    e = self.parse_error
                    print("\n" + "=" * 56)
                    print(" PHASE 2: SYNTAX TREE")
                    print("=" * 56)
                    print(f"Syntax error at line {e.line}, col {e.col}: {e.message}")

            # phases 3-6
            sem, pipe = self.sem, self.pipeline
            if sem is not None:
                phase_header("PHASE 3: SEMANTIC ANALYSIS")
                print_semantic(sem, {i: n for n, i in identifier_ids(lexer.tokens).items()})
            if pipe is not None:
                phase_header("PHASE 4: INTERMEDIATE CODE (three-address code)")
                print_code(pipe.tac)
                phase_header("PHASE 5: CODE OPTIMIZER")
                print("Optimizations applied:")
                if pipe.opt_log:
                    for n, entry in enumerate(pipe.opt_log, 1):
                        print(f"  {n:>2}. {entry}")
                else:
                    print("  (none - the code is already optimal)")
                print("\nOptimized code:")
                print_code(pipe.optimized)
                print(f"\n{len(pipe.tac)} -> {len(pipe.optimized)} instructions")
                phase_header("PHASE 6: CODE GENERATOR (assembly)")
                print_asm(pipe.asm, pipe.regs, sem.prog_type == "float", pipe.spilled)
                phase_header("EXECUTION CHECK (with the input values)")
                print("\n".join(run_report(sem, pipe.runs)[1]))
            print_fas()
        return buf.getvalue()


class HybridPage(CompilerPage):
    """The Hybrid tab: phases 1-4 (lexer, syntax tree, semantic, direct execution of the semantic tree)."""

    mod = _h
    EXAMPLES = HYBRID_EXAMPLES
    SUBTITLE = ("بلد ديمقراطى")
    SAVE_NAME = "hybrid_output.txt"
    LATER_PHASES = "3-4"

    def make_results(self):
        return HybridResultsPanel()

    def fill_reference(self, table):
        fill_token_reference(table, _h.SINGLE_CHAR_TOKENS, "V1, V2, V3, …",
                             rename={"EQUAL": "IS", "ASSIGN": "IS"})

    def build_extra(self, sem, names):
        try:
            return _h.direct_execute(sem, names)
        except Exception as exc:                # never let the GUI crash
            return _h.Execution(initial={}, error=str(exc))

    def extra_error_spans(self, ex):
        # underline the variable of the statement that failed at run time
        return [ex.steps[-1].span] if ex is not None and ex.error and ex.steps else []

    def done_message(self, n_tok, n_sym, sem, ex) -> str:
        if ex.error:
            return f"✗  Run-time error — {ex.error}  |  see the Execution tab"
        return (f"✓  Done — {n_tok} tokens, {n_sym} distinct identifiers  |  "
                f"{sem.prog_type} program  |  {len(ex.steps)} statement(s) executed")

    def report_text(self) -> str:
        h, lexer = _h, self.lexer
        vids = h.v_ids(lexer.tokens)                    # name -> V1, V2, ...
        names = {v: n for n, v in vids.items()}         # V-id -> name
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            print(f"Source code: {self.source_edit.toPlainText()!r}\n")
            h.print_tokens(lexer.tokens, vids)
            h.print_stream(lexer.tokens, vids)
            h.print_symbol_table(vids)
            if lexer.errors:
                print(f"\n{len(lexer.errors)} lexical error(s):")
                for e in lexer.errors:
                    print(f"  Line {e.line}, col {e.col}: {e.message}")
                print("\nSyntax tree skipped because of the lexical errors above.")
            else:
                print("\nLexical analysis completed with no errors.")
                if self.tree_root is not None:
                    h.phase_header("PHASE 2: SYNTAX TREE")
                    print(h.draw_tree(h.to_hybrid(self.tree_root)))
                elif self.parse_error is not None:
                    e = self.parse_error
                    h.phase_header("PHASE 2: SYNTAX TREE")
                    print(f"Syntax error at line {e.line}, col {e.col}: {e.message}")

            sem, ex = self.sem, self.pipeline
            if sem is not None:
                h.phase_header("PHASE 3: SEMANTIC ANALYSIS")
                h.print_semantic(sem, names)
            if ex is not None:
                h.phase_header("PHASE 4: DIRECT EXECUTION")
                h.print_execution(sem, ex, names)
        return buf.getvalue()


def _missing_page(text: str) -> QWidget:
    """Shown instead of a tab whose compiler module could not be imported."""
    page = QWidget()
    lay = QVBoxLayout(page)
    label = QLabel(text)
    label.setAlignment(Qt.AlignCenter)
    label.setWordWrap(True)
    lay.addWidget(label)
    return page


# ─────────────────────────────────────────────────────────────
# Main Window
# ─────────────────────────────────────────────────────────────

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Tiny Compiler")
        self.resize(1280, 800)
        self.setMinimumSize(900, 600)

        self._setup_ui()
        self._setup_statusbar()
        self._on_tab_changed(self.main_tabs.currentIndex())
        QShortcut(QKeySequence("Ctrl+Return"), self, activated=self._analyze_current)

    # ── UI ───────────────────────────────────────────────────
    def _setup_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(12, 12, 12, 8)
        root.setSpacing(8)

        # header
        header = QHBoxLayout()
        title = QLabel("Cookies 🍪")
        title.setFont(QFont("Segoe UI", 20, QFont.Bold))
        title.setStyleSheet("color: #00ff88;")
        self.subtitle = QLabel("")                  # phases of the open tab
        self.subtitle.setStyleSheet("color: #555577; font-size: 11px;")
        header.addWidget(title)
        header.addSpacing(16)
        header.addWidget(self.subtitle)
        header.addStretch()
        root.addLayout(header)

        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        line.setStyleSheet("color: #2a2a4a;")
        root.addWidget(line)

        # one tab per compiler, both with the same GUI
        self.main_tabs = QTabWidget()
        self.main_tabs.setObjectName("mainTabs")
        self.main_tabs.tabBar().setObjectName("mainTabBar")

        self.lexer_page = LexerPage()
        if _h is not None:
            self.hybrid_page = HybridPage()
        else:
            self.hybrid_page = _missing_page(
                "The Hybrid compiler was not found.\n\nPut Hybrid.py (the hybrid compiler, phases 1-4) "
                "in the same folder as GUI.py and start the program again.")
        self.main_tabs.addTab(self.lexer_page, "Lexer")
        self.main_tabs.addTab(self.hybrid_page, "Hybrid")

        for page in (self.lexer_page, self.hybrid_page):
            if isinstance(page, CompilerPage):
                page.status_changed.connect(lambda text, p=page: self._on_page_status(p, text))
        self.main_tabs.currentChanged.connect(self._on_tab_changed)
        root.addWidget(self.main_tabs, 1)

    def _setup_statusbar(self):
        self.status = QStatusBar()
        self.setStatusBar(self.status)
        self.status.showMessage("Ready — enter source code to begin.")

    # ── tabs ─────────────────────────────────────────────────
    def _on_page_status(self, page, text: str):
        if self.main_tabs.currentWidget() is page:
            self.status.showMessage(text)

    def _on_tab_changed(self, index: int):
        page = self.main_tabs.widget(index)
        is_compiler = isinstance(page, CompilerPage)       # the placeholder page has neither
        self.subtitle.setText(page.SUBTITLE if is_compiler else "")
        self.status.showMessage(page.status_text if is_compiler else "")

    def _analyze_current(self):
        page = self.main_tabs.currentWidget()
        if isinstance(page, CompilerPage):
            page.analyze()


# ─────────────────────────────────────────────────────────────
# Entry Point
# ─────────────────────────────────────────────────────────────

def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Tiny Compiler")

    palette = QPalette()
    palette.setColor(QPalette.Window, QColor("#0f0f1a"))
    palette.setColor(QPalette.WindowText, QColor("#e0e0f0"))
    palette.setColor(QPalette.Base, QColor("#1a1a2e"))
    palette.setColor(QPalette.Text, QColor("#e0e0f0"))
    palette.setColor(QPalette.Button, QColor("#1e1e35"))
    palette.setColor(QPalette.ButtonText, QColor("#00ff88"))
    palette.setColor(QPalette.Highlight, QColor("#00ff88"))
    palette.setColor(QPalette.HighlightedText, QColor("#0f0f1a"))
    app.setPalette(palette)
    app.setStyleSheet(DARK_STYLE)

    win = MainWindow()
    win.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()