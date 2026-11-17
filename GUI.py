"""
Tiny Compiler - Phases 1-6  (PyQt5 GUI)
    1 Lexical Analyzer   2 Syntax Tree   3 Semantic Analysis
    4 Intermediate Code  5 Optimizer     6 Code Generator
Fundamentals of Programming Languages (CS314) - Future University in Egypt

Run:      python lexer_gui.py
Needs:    PyQt5   (pip install PyQt5)   and   the new lexer.py (arithmetic-only,
          phases 1-6, saved as Lexer.py or lexer.py) in the same folder

Left  : source code input, input values for the program's variables,
        quick examples, token reference
Right : Tokens, Stream, Symbols, Comments, Errors, Syntax Tree,
        Semantic, Intermediate, Optimizer, Assembly and Run tabs
        - click a row to highlight that text in the source
        - lexical, syntax and semantic errors are underlined in red in the source
        - the language is arithmetic only: assignments with + - * / and parentheses
        - from the syntax tree on, every variable is shown by its id (id1, id2, ...)
        - variables used before being assigned get an input box on the
          left: their values decide int / float (one float -> everything is float,
          and the semantic tree shows each conversion as an inttofloat node)
        - the Assembly tab has a register-count box (spills appear when it is small).
          The assembly only uses LD/STR/ADD/SUB/MUL/DIV/HALT (F-suffix for floats):
          there is no inttofloat or move instruction, LDF does the int -> float
          conversion while loading an int variable
"""

from __future__ import annotations

import contextlib
import importlib
import io
import sys
from dataclasses import dataclass

from PyQt5.QtCore import QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import (
    QColor, QFont, QFontMetrics, QKeySequence, QPainter, QPalette, QPen,
    QTextCharFormat, QTextCursor
)
from PyQt5.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QFileDialog, QFormLayout, QFrame,
    QGridLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QMainWindow, QMessageBox,
    QPushButton, QScrollArea, QShortcut, QSpinBox, QSplitter, QStatusBar, QTabWidget,
    QTableWidget, QTableWidgetItem, QTextEdit, QVBoxLayout, QWidget
)


def _load_compiler():
    """Import the compiler module (saved as Lexer.py or lexer.py) that has phases 3-6."""
    for name in ("Lexer", "lexer"):
        try:
            module = importlib.import_module(name)
        except ImportError:
            continue
        if hasattr(module, "SemanticAnalyzer") and hasattr(module, "display_tree"):
            return module
    raise ImportError("Put the new lexer.py (the arithmetic-only version with phases 1-6) "
                      "in the same folder as lexer_gui.py")


_c = _load_compiler()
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


EXAMPLES = [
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
    """Draws the syntax tree (the Node tree built by Lexer.Parser) with QPainter."""

    NODE_H, V_GAP, H_GAP, PAD = 34, 46, 16, 28

    BG = QColor("#12121f")
    EDGE = QColor("#8888ff")
    FILL = QColor("#1a1a2e")
    HINT = QColor("#888899")

    def __init__(self):
        super().__init__()
        self.root: Node | None = None
        self.message = "Analyze some source code to see its syntax tree."
        self._w: dict[int, int] = {}      # id(node) -> width of its box
        self._sub: dict[int, int] = {}    # id(node) -> width of its whole subtree
        self._pos: dict[int, tuple[float, float]] = {}  # id(node) -> centre (x, y)
        self._nodes: list[Node] = []
        self._max_depth = 0
        self._size = (300, 200)
        self.setMinimumSize(300, 200)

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
            color = QColor(node_color(node.label))
            p.setPen(QPen(color, 2))
            p.setBrush(self.FILL)
            p.drawRoundedRect(rect, 8, 8)
            p.setPen(color)
            p.drawText(rect, Qt.AlignCenter, node.label)


# ─────────────────────────────────────────────────────────────
# Results Panel
# ─────────────────────────────────────────────────────────────

class ResultsPanel(QWidget):
    span_selected = pyqtSignal(int, int, int)  # line, col, length
    regs_changed = pyqtSignal()                # the register count of the code generator changed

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
        self.tree_diagram = TreeDiagram()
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

        self.tabs.addTab(titled("Token List", self.tok_table), "⬡  Tokens")
        self.tabs.addTab(titled("Token Stream", self.stream_output), "≡  Stream")
        self.tabs.addTab(titled("Symbol Table", self.sym_table), "𝑆  Symbols")
        self.tabs.addTab(titled("Comments (ignored by the scanner)", self.com_table), "//  Comments")
        self.tabs.addTab(titled("Errors (lexical, syntax and semantic)", self.err_table), "⚠  Errors")
        self.tabs.addTab(titled("Syntax Tree", tree_tabs), "🌳  Syntax Tree")

        # phase 3: semantic analysis (summary, typed symbol table, typed tree)
        self.sem_summary = make_text()
        self.sem_table = make_table(["ID", "Variable", "Role", "Entered", "Converted", "Type"],
                                    [60, 120, 150, 90, 90])
        self.sem_diagram = TreeDiagram()
        self.sem_diagram.set_tree(None, "No semantic tree yet.")
        sem_scroll = QScrollArea()
        sem_scroll.setWidgetResizable(True)
        sem_scroll.setWidget(self.sem_diagram)
        legend = QLabel("inttofloat = an int converted to float  (float on top, original int below: "
                        "60.0 / 60, id3(float) / id3(int))")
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
        self.tabs.addTab(titled("Semantic Analysis", sem_tabs), "⚙  Semantic")

        # phase 4: three-address code
        self.tac_text = make_text()
        self.tabs.addTab(titled("Intermediate Code (three-address code)", self.tac_text),
                         "⇄  Intermediate")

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
        self.tabs.addTab(titled("Code Optimizer", opt_page), "⚡  Optimizer")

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
        self.tabs.addTab(titled("Code Generator (assembly)", asm_page), "▤  Assembly")

        # execution check
        self.run_status = QLabel("")
        self.run_status.setObjectName("header")
        self.run_text = make_text()
        run_page = QWidget()
        rp = QVBoxLayout(run_page)
        rp.setContentsMargins(0, 0, 0, 0)
        rp.addWidget(self.run_status)
        rp.addWidget(self.run_text, 1)
        self.tabs.addTab(titled("Execution check (with the input values)", run_page), "▶  Run")

        layout.addWidget(self.tabs)

        for table in (self.tok_table, self.sym_table, self.com_table, self.err_table):
            table.itemSelectionChanged.connect(lambda t=table: self._row_selected(t))

    def _row_selected(self, table):
        rows = table.selectionModel().selectedRows()
        if not rows:
            return
        item = table.item(rows[0].row(), 0)
        span = item.data(Qt.UserRole) if item else None
        if span:
            self.span_selected.emit(int(span[0]), int(span[1]), int(span[2]))

    def regs(self) -> int:
        return self.regs_spin.value()

    def show_results(self, lexer: Lexer, root: Node | None = None,
                     parse_error: ParseError | None = None, sem=None, pipe=None,
                     sem_errors=(), missing=(), invalid=()):
        tokens = lexer.tokens
        ids = identifier_ids(tokens)  # identifier name -> id1, id2, ...

        for table in (self.tok_table, self.sym_table, self.com_table, self.err_table):
            table.setRowCount(0)

        # tokens (identifiers are shown as id1, id2, ...)
        for i, t in enumerate(tokens, 1):
            add_row(self.tok_table, (i, t.lexeme, display_type(t, ids), f"{t.line}:{t.col}"),
                    span=(t.line, t.col, len(t.lexeme)), colors={2: type_color(t.type)})

        # token stream (compact, source-like display)
        stream = "".join(
            ids[t.lexeme] if t.type == "IDENTIFIER" else t.lexeme
            for t in tokens
        )
        self.stream_output.setPlainText(stream)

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
            self.tree_diagram.set_tree(root)
            self.tree_text.setPlainText(draw_tree(root))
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

        self.tabs.setTabText(0, f"⬡  Tokens ({len(tokens)})")
        self.tabs.setTabText(2, f"𝑆  Symbols ({len(symbols)})")
        self.tabs.setTabText(3, f"//  Comments ({len(lexer.comments)})")
        n_errors = len(lexer.errors) + (parse_error is not None) + len(sem_errors)
        self.tabs.setTabText(4, f"⚠  Errors ({n_errors})")

        self.show_semantic(tokens, root, sem, sem_errors, missing, invalid)
        self.show_codegen(pipe, sem)

    # ── phase 3 ──────────────────────────────────────────────
    def show_semantic(self, tokens, root, sem, sem_errors, missing, invalid):
        self.sem_table.setRowCount(0)
        ok = sem is not None and not sem.errors

        if root is None or sem is None:
            msg = "No semantic analysis yet: the program needs a valid syntax tree first."
            self.sem_summary.setPlainText(msg)
            self.sem_diagram.set_tree(None, msg)
            self.tabs.setTabText(6, "⚙  Semantic")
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
            ids = identifier_ids(tokens)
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
            self.sem_diagram.set_tree(display_tree(sem.root))
            self.tabs.setTabText(6, f"⚙  Semantic ({sem.prog_type})")
        else:
            self.sem_diagram.set_tree(None, "No semantic tree: see the Summary tab.")
            self.tabs.setTabText(6, "⚙  Semantic")
        self.sem_summary.setPlainText("\n".join(lines))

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
            self.tabs.setTabText(7, "⇄  Intermediate")
            self.tabs.setTabText(8, "⚡  Optimizer")
            self.tabs.setTabText(9, "▤  Assembly")
            self.tabs.setTabText(10, "▶  Run")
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

        self.tabs.setTabText(7, f"⇄  Intermediate ({n_tac})")
        self.tabs.setTabText(8, f"⚡  Optimizer ({n_tac}→{n_opt})")
        self.tabs.setTabText(9, f"▤  Assembly ({len(pipe.asm)})")
        self.tabs.setTabText(10, "▶  Run")


# ─────────────────────────────────────────────────────────────
# Main Window
# ─────────────────────────────────────────────────────────────

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Tiny Compiler")
        self.resize(1280, 800)
        self.setMinimumSize(900, 600)

        self.lexer: Lexer | None = None
        self.tree_root: Node | None = None
        self.parse_error: ParseError | None = None
        self.error_spans: list[tuple[int, int, int]] = []
        self.hl_span: tuple[int, int, int] | None = None
        self._line_starts = [0]
        self.sem = None                              # SemanticResult of the last analysis
        self.pipeline: Pipeline | None = None        # phases 4-6 output of the last analysis
        self.input_edits: dict[str, QLineEdit] = {}  # one box per input variable, keyed by its name
        self._input_pairs: list[tuple[str, str]] = []  # (name, id) of the boxes currently shown
        self._remembered: dict[str, str] = {}        # last value typed for each variable name

        self.live_timer = QTimer(self)
        self.live_timer.setSingleShot(True)
        self.live_timer.setInterval(300)
        self.live_timer.timeout.connect(lambda: self.analyze(auto_tab=False))

        self._setup_ui()
        self._setup_statusbar()
        QShortcut(QKeySequence("Ctrl+Return"), self, activated=lambda: self.analyze())

        self.source_edit.setPlainText(EXAMPLES[0][1])
        self.analyze()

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
        subtitle = QLabel("بلد ديمقراطى ,Phase 1  ·  Lexical Analyzer      Phase 2  ·  Syntax Tree      "
                          "Phase 3  ·  Semantic      Phase 4-6  ·  Intermediate Code, Optimizer, Code Generator")
        subtitle.setStyleSheet("color: #555577; font-size: 11px;")
        header.addWidget(title)
        header.addSpacing(16)
        header.addWidget(subtitle)
        header.addStretch()
        root.addLayout(header)

        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        line.setStyleSheet("color: #2a2a4a;")
        root.addWidget(line)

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
        for i, (name, code) in enumerate(EXAMPLES):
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
        for w in RESERVED_ORDER:
            add_row(ref_table, ("Reserved word", w, w.upper()), colors={2: COLOR_RESERVED})
        for ch, name in SINGLE_CHAR_TOKENS.items():
            add_row(ref_table, ("Special symbol", ch, name))
        add_row(ref_table, ("Special symbol", ":=", "ASSIGN"))
        add_row(ref_table, ("Number", "digit+", "INT_NUM"), colors={2: COLOR_NUMBER})
        add_row(ref_table, ("Number", "digit+ . digit+", "FLOAT_NUM"), colors={2: COLOR_NUMBER})
        add_row(ref_table, ("Identifier", "letter (letter|digit|_)*", "id1, id2, id3, …"), colors={2: COLOR_IDENT})
        add_row(ref_table, ("Comment", "%% … end of line", "(skipped)"), colors={2: "#888899"})
        add_row(ref_table, ("Comment", "{ … }", "(skipped)"), colors={2: "#888899"})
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

        self.results = ResultsPanel()
        self.results.span_selected.connect(self._highlight)
        self.results.regs_changed.connect(lambda: self.analyze(auto_tab=False))
        right_layout.addWidget(self.results)

        splitter.addWidget(left)
        splitter.addWidget(right)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([400, 840])
        root.addWidget(splitter, 1)

    def _setup_statusbar(self):
        self.status = QStatusBar()
        self.setStatusBar(self.status)
        self.status.showMessage("Ready — enter source code to begin.")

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

        src = self.source_edit.toPlainText()
        lexer = Lexer(src)
        tokens = lexer.tokenize()
        self.lexer = lexer

        # phase 2: parse only when the scanner found no lexical errors
        ids = identifier_ids(tokens)              # identifier name -> id1, id2, ...
        names = {i: n for n, i in ids.items()}    # id -> identifier name
        root, parse_error = None, None
        if tokens and not lexer.errors:
            try:
                root = Parser(tokens, (lexer.line, lexer.col), ids).parse()
            except ParseError as exc:
                parse_error = exc
        self.tree_root, self.parse_error = root, parse_error

        # phases 3-6: need a syntax tree and a value for every input variable
        sem = pipe = None
        sem_errors, missing, invalid = [], [], []
        self._remember()
        if root is not None:
            by_name = {n: v.strip() for n, v in self._remembered.items() if v.strip()}
            provided = {ids[n]: v for n, v in by_name.items() if n in ids}   # the analyzer works on ids
            analyzer = SemanticAnalyzer(root, provided, None, names)
            sem = analyzer.analyze()
            pairs = [(names[i], i) for i in analyzer.inputs]
            self._sync_inputs(pairs)
            sem_errors = [e for e in sem.errors if e.line]       # line 0 = missing / bad input value
            if not sem_errors:
                missing = [f"{n} ({i})" for n, i in pairs if not by_name.get(n)]
                invalid = [f"{n} ({i})" for n, i in pairs
                           if by_name.get(n) and not is_number(by_name[n])]
            if not sem.errors:
                pipe = build_pipeline(sem, self.results.regs())
        elif not tokens:
            self._sync_inputs([])
        self.sem, self.pipeline = sem, pipe

        self._line_starts = [0] + [i + 1 for i, ch in enumerate(src) if ch == "\n"]
        self.error_spans = [(e.line, e.col, e.length) for e in lexer.errors]
        if parse_error is not None:
            self.error_spans.append(error_span(tokens, parse_error))
        for e in sem_errors:
            self.error_spans.append(error_span(tokens, e))
        self.hl_span = None
        self.results.show_results(lexer, root, parse_error, sem, pipe, sem_errors, missing, invalid)
        self._refresh_selections()

        n_tok, n_err = len(tokens), len(lexer.errors)
        n_sym = len({t.lexeme for t in tokens if t.type == "IDENTIFIER"})
        if n_err:
            self.status.showMessage(
                f"✗  {n_err} lexical error(s)  |  {n_tok} tokens — see the Errors tab")
            if auto_tab:
                self.results.tabs.setCurrentIndex(4)
        elif parse_error is not None:
            self.status.showMessage(
                f"✗  Syntax error at {parse_error.line}:{parse_error.col} — {parse_error.message}")
            if auto_tab:
                self.results.tabs.setCurrentIndex(4)
        elif sem_errors:
            e = sem_errors[0]
            self.status.showMessage(f"✗  Semantic error at {e.line}:{e.col} — {e.message}")
            if auto_tab:
                self.results.tabs.setCurrentIndex(4)
        elif n_tok == 0:
            self.status.showMessage("Ready — enter source code to begin.")
        elif pipe is None:
            waiting = ", ".join(missing + invalid)
            self.status.showMessage(
                f"✓  Syntax tree built  |  enter a valid value for {waiting} "
                f"(Input values box, left) to continue with phases 3-6")
            if auto_tab and self.results.tabs.currentIndex() == 4:
                self.results.tabs.setCurrentIndex(5)
        else:
            agree, _ = run_report(sem, pipe.runs)
            self.status.showMessage(
                f"✓  Done — {n_tok} tokens, {n_sym} distinct identifiers  |  "
                f"{sem.prog_type} program  |  {len(pipe.tac)} → {len(pipe.optimized)} instructions "
                f"after optimization  |  "
                + ("execution check OK" if agree else "execution check: see the Run tab"))
            if auto_tab and self.results.tabs.currentIndex() == 4:
                self.results.tabs.setCurrentIndex(5)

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

    # ── save ─────────────────────────────────────────────────
    def report_text(self) -> str:
        lexer = self.lexer
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            print(f"Source code: {self.source_edit.toPlainText()!r}\n")
            print_tokens(lexer.tokens)
            print_stream(lexer.tokens)
            print_symbol_table(lexer.tokens)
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
        return buf.getvalue()

    def save_results(self):
        self.analyze()
        path, _ = QFileDialog.getSaveFileName(
            self, "Save results", "compiler_output.txt", "Text files (*.txt)")
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(self.report_text())
        except OSError as exc:
            QMessageBox.critical(self, "Save results", f"Could not save the file:\n{exc}")
            return
        self.status.showMessage(f"✓  Results saved to {path}")


# ─────────────────────────────────────────────────────────────
# Entry Point
# ─────────────────────────────────────────────────────────────

def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Lexical Analyzer")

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
