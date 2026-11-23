"""
Hybrid Compiler (arithmetic only) - standalone
Fundamentals of Programming Languages (CS314) - Future University in Egypt

    Phase 1: Lexical Analyzer   identifiers are named V1, V2, ... (capital V); '=' and ':=' are shown as 'is'
    Phase 2: Syntax Tree
    Phase 3: Semantic Analysis  (asks the user for values, int -> float shown with inttofloat nodes)
    Phase 4: Direct Execution   no intermediate code: the semantic tree is evaluated straight away with the
                                real values, statement by statement (V1 / 20 ...), and a symbol table keeps
                                track of every identifier and the values it had

Usage:
    python hybrid_compiler.py "y=x*2.0+z*3.0*r"            # source passed as an argument
    python hybrid_compiler.py -f program.txt               # source read from a file
    python hybrid_compiler.py                              # prompts for the source code
    python hybrid_compiler.py --vars x=2,z=3,r=1 "..."     # give the input values on the command line
    python hybrid_compiler.py --show-comments ...          # also list the comments found

Token classes:
    Reserved words : if then else end repeat until read write   (recognized by the scanner only)
    Special symbols: + - * / =  <  (  )  ;  :=  { }
    Numbers        : unsigned integers (INT_NUM) and unsigned floats (FLOAT_NUM)
    Identifiers    : letter followed by letters, digits or _   (shown as V1, V2, ... in order of first appearance)
    Comments       : %% ... (to end of line)   and   { ... }

Grammar used by the parser (arithmetic only):
    program     -> assign-stmt { ; assign-stmt }
    assign-stmt -> identifier ( := | = ) exp
    exp         -> term { ( + | - ) term }
    term        -> factor { ( * | / ) factor }
    factor      -> ( exp ) | number | identifier

Semantic rules (Phase 3):
    * every variable used before it has been assigned is an INPUT variable: its value is asked from
      the user, and its type (int / float) comes from the value that was typed;
    * if ONE float exists anywhere the whole program becomes float: every int literal and int input
      value is converted (drawn as float -> inttofloat -> int);
    * in an all-int program `/` is integer division (truncates toward zero).

From Phase 2 on, every variable is referred to by its identifier V1, V2, ... never by its name.
"""

import argparse
import copy
import re
import sys
from dataclasses import dataclass, field

# --------------------------------------------------------------------------- #
# Token definitions
# --------------------------------------------------------------------------- #
RESERVED_WORDS = {"if", "then", "else", "end", "repeat", "until", "read", "write"}

SINGLE_CHAR_TOKENS = {
    "+": "PLUS",
    "-": "MINUS",
    "*": "MULT",
    "/": "DIV",
    "=": "EQUAL",
    "<": "LESSTHAN",
    "(": "LPAREN",
    ")": "RPAREN",
    ";": "SEMICOLON",
}


@dataclass
class Token:
    type: str
    lexeme: str
    line: int
    col: int


@dataclass
class LexError:
    message: str
    line: int
    col: int
    length: int = 1  # how many characters of source the error covers (used by the GUI)


# --------------------------------------------------------------------------- #
# Scanner
# --------------------------------------------------------------------------- #
class Lexer:
    def __init__(self, source: str):
        self.src = source
        self.pos = 0
        self.line = 1
        self.col = 1
        self.tokens: list[Token] = []
        self.comments: list[Token] = []
        self.errors: list[LexError] = []

    # -- helpers ----------------------------------------------------------- #
    def _peek(self, offset: int = 0) -> str:
        i = self.pos + offset
        return self.src[i] if i < len(self.src) else ""

    def _advance(self) -> str:
        ch = self.src[self.pos]
        self.pos += 1
        if ch == "\n":
            self.line += 1
            self.col = 1
        else:
            self.col += 1
        return ch

    def _emit(self, type_: str, lexeme: str, line: int, col: int):
        self.tokens.append(Token(type_, lexeme, line, col))

    def _error(self, msg: str, line: int, col: int, length: int = 1):
        self.errors.append(LexError(msg, line, col, length))

    @staticmethod
    def _is_letter(ch: str) -> bool:
        return ch.isascii() and ch.isalpha()

    @staticmethod
    def _is_digit(ch: str) -> bool:
        return ch.isascii() and ch.isdigit()

    # -- main loop --------------------------------------------------------- #
    def tokenize(self):
        while self.pos < len(self.src):
            ch = self._peek()
            line, col = self.line, self.col

            # whitespace
            if ch in " \t\r\n":
                self._advance()

            # line comment:  %% ....
            elif ch == "%":
                if self._peek(1) == "%":
                    start = self.pos
                    while self.pos < len(self.src) and self._peek() != "\n":
                        self._advance()
                    self.comments.append(Token("COMMENT", self.src[start:self.pos], line, col))
                else:
                    self._advance()
                    self._error("Illegal character '%' (a comment must start with '%%')", line, col)

            # block comment:  { .... }
            elif ch == "{":
                start = self.pos
                self._advance()
                while self.pos < len(self.src) and self._peek() != "}":
                    self._advance()
                if self.pos >= len(self.src):
                    self._error("Unterminated comment: missing '}'", line, col, self.pos - start)
                else:
                    self._advance()  # consume '}'
                    self.comments.append(Token("COMMENT", self.src[start:self.pos], line, col))

            elif ch == "}":
                self._advance()
                self._error("Unexpected '}' with no matching '{'", line, col)

            # identifier / reserved word:  letter (letter | digit | _)*
            elif self._is_letter(ch):
                start = self.pos
                while self._is_letter(self._peek()) or self._is_digit(self._peek()) or self._peek() == "_":
                    self._advance()
                lexeme = self.src[start:self.pos]
                if lexeme in RESERVED_WORDS:
                    self._emit(lexeme.upper(), lexeme, line, col)
                else:
                    self._emit("IDENTIFIER", lexeme, line, col)

            # number:  digit+ [ . digit+ ]
            elif self._is_digit(ch):
                self._scan_number(line, col)

            # assignment  :=
            elif ch == ":":
                self._advance()
                if self._peek() == "=":
                    self._advance()
                    self._emit("ASSIGN", ":=", line, col)
                else:
                    self._error("Illegal character ':' (did you mean ':=' ?)", line, col)

            # single-character symbols
            elif ch in SINGLE_CHAR_TOKENS:
                self._advance()
                self._emit(SINGLE_CHAR_TOKENS[ch], ch, line, col)

            # anything else
            else:
                self._advance()
                self._error(f"Illegal character {ch!r}", line, col)

        return self.tokens

    def _scan_number(self, line: int, col: int):
        start = self.pos
        while self._is_digit(self._peek()):
            self._advance()

        is_float = False
        if self._peek() == ".":
            if self._is_digit(self._peek(1)):
                is_float = True
                self._advance()  # '.'
                while self._is_digit(self._peek()):
                    self._advance()
            else:
                # "2." or "2.x" is not a valid number
                self._advance()
                self._error(f"Malformed number '{self.src[start:self.pos]}' (digit expected after '.')", line, col,
                            self.pos - start)
                return

        # a number glued to a letter / underscore, e.g. 3abc or 2.0x
        if self._is_letter(self._peek()) or self._peek() == "_":
            while self._is_letter(self._peek()) or self._is_digit(self._peek()) or self._peek() == "_":
                self._advance()
            self._error(f"Malformed token '{self.src[start:self.pos]}' (identifiers cannot start with a digit)", line,
                        col, self.pos - start)
            return

        self._emit("FLOAT_NUM" if is_float else "INT_NUM", self.src[start:self.pos], line, col)



# --------------------------------------------------------------------------- #
# Phase 2: syntax tree + recursive-descent parser
# --------------------------------------------------------------------------- #
@dataclass
class Node:
    """A syntax-tree node: operator / operand text plus its children.

    Variables are stored under their lexical id (id1, id2, ...).

    line / col : where the node starts in the source (used by error messages)
    is_input   : (semantic analyzer) this variable is used before being assigned
    conv       : (semantic analyzer) this int leaf (literal or input variable) is converted
                 to float: the tree shows it as float -> inttofloat -> int and the
                 intermediate code gets a  tempN = inttofloat(leaf)  instruction
    """
    label: str
    children: list["Node"] = field(default_factory=list)
    line: int = 0
    col: int = 0
    is_input: bool = False
    conv: bool = False


class ParseError(Exception):
    def __init__(self, message: str, line: int, col: int):
        super().__init__(message)
        self.message = message
        self.line = line
        self.col = col


class Parser:
    """
    Builds the syntax tree from the token list produced by the Lexer.

    Tree shape:
      assignment   -> ':=' (or '=') node with children  [identifier, expression]
      operators    -> operator node with children       [left, right]
      several statements in a row are joined under a ';' node
      parentheses only control grouping, so they do not appear in the tree
      identifiers appear as their lexical id (id1, id2, ...)
    """

    def __init__(self, tokens: list[Token], eof_pos: tuple[int, int], ids: dict[str, str]):
        self.tokens = tokens
        self.i = 0
        self.eof_line, self.eof_col = eof_pos
        self.ids = ids

    # -- helpers ----------------------------------------------------------- #
    def _peek(self) -> Token | None:
        return self.tokens[self.i] if self.i < len(self.tokens) else None

    def _next(self) -> Token:
        tok = self.tokens[self.i]
        self.i += 1
        return tok

    def _match(self, *types: str) -> Token | None:
        tok = self._peek()
        if tok is not None and tok.type in types:
            return self._next()
        return None

    def _fail(self, message: str, tok: Token | None = None):
        if tok is None:
            tok = self._peek()
        if tok is None:
            raise ParseError(message, self.eof_line, self.eof_col)
        raise ParseError(message, tok.line, tok.col)

    @staticmethod
    def _found(tok: Token | None) -> str:
        return "end of input" if tok is None else repr(tok.lexeme)

    def _expect(self, type_: str, what: str) -> Token:
        tok = self._match(type_)
        if tok is None:
            self._fail(f"Expected {what} but found {self._found(self._peek())}")
        return tok

    def _leaf(self, tok: Token) -> Node:
        label = self.ids[tok.lexeme] if tok.type == "IDENTIFIER" else tok.lexeme
        return Node(label, [], tok.line, tok.col)

    # -- grammar ----------------------------------------------------------- #
    def parse(self) -> Node:
        if not self.tokens:
            self._fail("Nothing to parse: the program has no tokens")
        root = self._stmt_sequence()
        tok = self._peek()
        if tok is not None:
            self._fail(f"Unexpected {tok.lexeme!r} (missing ';' between statements?)")
        return root

    def _stmt_sequence(self) -> Node:
        stmts = [self._statement()]
        while self._match("SEMICOLON"):
            if self._peek() is None:
                break  # tolerate a trailing ';'
            stmts.append(self._statement())
        if len(stmts) == 1:
            return stmts[0]
        return Node(";", stmts, stmts[0].line, stmts[0].col)

    def _statement(self) -> Node:
        tok = self._peek()
        if tok is None:
            self._fail("Statement expected but found end of input")

        if tok.type == "IDENTIFIER":
            ident = self._next()
            op = self._match("ASSIGN", "EQUAL")
            if op is None:
                self._fail(f"Expected ':=' or '=' after {ident.lexeme!r} but found {self._found(self._peek())}")
            return Node(op.lexeme, [self._leaf(ident), self._exp()], op.line, op.col)

        if tok.lexeme in RESERVED_WORDS:
            self._fail(f"'{tok.lexeme}' is not supported: only arithmetic assignments are allowed", tok)
        self._fail(f"Unexpected {tok.lexeme!r}: a statement must be an assignment "
                   f"(identifier := expression)", tok)

    def _exp(self) -> Node:
        left = self._term()
        while True:
            op = self._match("PLUS", "MINUS")
            if op is None:
                return left
            left = Node(op.lexeme, [left, self._term()], op.line, op.col)

    def _term(self) -> Node:
        left = self._factor()
        while True:
            op = self._match("MULT", "DIV")
            if op is None:
                return left
            left = Node(op.lexeme, [left, self._factor()], op.line, op.col)

    def _factor(self) -> Node:
        tok = self._match("INT_NUM", "FLOAT_NUM", "IDENTIFIER")
        if tok is not None:
            return self._leaf(tok)
        if self._match("LPAREN"):
            inner = self._exp()
            self._expect("RPAREN", "')'")
            return inner
        self._fail(f"Expected a number, an identifier or '(' but found {self._found(self._peek())}")


# --------------------------------------------------------------------------- #
# Drawing the syntax tree as text  (uses / and \ as branches)
# --------------------------------------------------------------------------- #
def _layout(node: Node) -> tuple[list[str], int]:
    """Return (rows, root_col): the picture of this subtree and the column of its root."""
    label = node.label
    if not node.children:
        return [label], len(label) // 2

    blocks = [_layout(c) for c in node.children]
    height = max(len(rows) for rows, _ in blocks)

    # place the children side by side, pushing each one as far left as it can go
    # without touching what is already there on the same row (so subtrees tuck
    # under each other instead of sitting in separate columns)
    rows_out = [""] * height
    roots: list[int] = []
    for idx, (rows, root) in enumerate(blocks):
        offset = 0
        if idx > 0:
            need = 0
            for r, row in enumerate(rows):
                if not row.strip() or not rows_out[r].strip():
                    continue
                right_start = len(row) - len(row.lstrip())
                left_end = len(rows_out[r].rstrip())
                # one blank column between labels, two when a branch character is involved
                gap = 2 if (rows_out[r].rstrip()[-1] in "/\\|" or row.lstrip()[0] in "/\\|") else 1
                need = max(need, left_end + gap - right_start)
            offset = need
            # roots at least 2 columns apart
            offset = max(offset, roots[-1] + 2 - root)
            # with two children keep the root-to-root distance even so the parent sits dead centre
            if len(blocks) == 2 and (offset + root - roots[0]) % 2:
                offset += 1
        for r in range(height):
            base = rows_out[r]
            add = rows[r] if r < len(rows) else ""
            chars = list(base.ljust(max(len(base), offset + len(add))))
            for j, ch in enumerate(add):
                if ch != " ":
                    chars[offset + j] = ch
            rows_out[r] = "".join(chars)
        roots.append(offset + root)

    # position the parent label above the children
    center = (roots[0] + roots[-1]) // 2
    start = center - len(label) // 2
    shift = max(0, -start)
    center += shift
    start += shift
    roots = [r + shift for r in roots]
    rows_out = [" " * shift + r for r in rows_out]

    width = max(max(len(r) for r in rows_out), start + len(label))

    # connector rows: diagonals down to every child, '|' for straight ones
    h = max(1, max(abs(r - center) for r in roots))
    connectors = []
    for k in range(1, h + 1):
        row = [" "] * width
        for r in roots:
            d = r - center
            if d == 0:
                row[r] = "|"
            elif d < 0:
                row[center - k if k <= -d else r] = "/" if k <= -d else "|"
            else:
                row[center + k if k <= d else r] = "\\" if k <= d else "|"
        connectors.append("".join(row))

    label_row = " " * start + label
    out = [label_row] + connectors + rows_out
    out = [line.ljust(width) for line in out]
    return out, center


def draw_tree(root: Node) -> str:
    rows, _ = _layout(root)
    return "\n".join(r.rstrip() for r in rows)


# --------------------------------------------------------------------------- #
# Number helpers shared by the semantic analyzer, optimizer and interpreters
# --------------------------------------------------------------------------- #
NUM_RE = re.compile(r"^-?\d+(\.\d+)?$")


def is_number(s: str) -> bool:
    """True for numeric text such as 7, -3, 2.5 (identifiers never match: they start with a letter)."""
    return bool(s) and NUM_RE.match(s) is not None


def to_value(s: str):
    return float(s) if "." in s else int(s)


def to_num(s: str, is_float: bool):
    v = to_value(s)
    return float(v) if is_float else v


def fmt_float(v: float) -> str:
    s = repr(float(v))
    if "e" in s or "E" in s:
        s = format(v, ".12f").rstrip("0")
        if s.endswith("."):
            s += "0"
    return s


def fmt_value(v) -> str:
    return fmt_float(v) if isinstance(v, float) else str(v)


def eval_op(op: str, x, y, is_float: bool):
    """Evaluate one arithmetic operator. Raises ZeroDivisionError."""
    if op == "+":
        return x + y
    if op == "-":
        return x - y
    if op == "*":
        return x * y
    if op == "/":
        if y == 0:
            raise ZeroDivisionError
        if is_float:
            return x / y
        q = abs(x) // abs(y)  # integer division truncating toward zero
        return q if (x < 0) == (y < 0) else -q
    raise ValueError(op)


# --------------------------------------------------------------------------- #
# Phase 3: semantic analysis
# --------------------------------------------------------------------------- #
@dataclass
class SemError:
    message: str
    line: int
    col: int


@dataclass
class SemanticResult:
    root: Node | None = None
    prog_type: str = "int"  # "int" or "float"
    symbols: dict[str, str] = field(default_factory=dict)  # id -> type (first-appearance order)
    roles: dict[str, str] = field(default_factory=dict)  # id -> "input" / "assigned" / both
    entered: dict[str, str] = field(default_factory=dict)  # input values exactly as typed
    final_inputs: dict[str, str] = field(default_factory=dict)  # input values after conversion
    float_sources: list[str] = field(default_factory=list)  # where floats were found
    conversions: list[str] = field(default_factory=list)  # int -> float conversions made
    errors: list[SemError] = field(default_factory=list)


class SemanticAnalyzer:
    """
    Finds the input variables, decides the type of the program and converts int -> float.

    provided : optional dict  id -> value text  (e.g. from --vars)
    ask      : optional callable  id -> value text | None  (used for values not in `provided`)
    names    : optional dict  id -> source name  (only used in messages)

    The tree is copied, so the original Phase 2 tree is left untouched. Converted
    leaves keep their original int text in `conv_from` so the tree can show the
    inttofloat node.
    """

    def __init__(self, root: Node, provided: dict[str, str] | None = None, ask=None,
                 names: dict[str, str] | None = None):
        self.root = copy.deepcopy(root)
        self.provided = dict(provided or {})
        self.ask = ask
        self.names = names or {}
        self.errors: list[SemError] = []
        self.inputs: dict[str, str | None] = {}  # input variables, in order of first use
        self.assigned: set[str] = set()
        self.order: list[str] = []  # every identifier, order of first appearance

    # -- helpers ----------------------------------------------------------- #
    def _err(self, msg: str, node: Node):
        self.errors.append(SemError(msg, node.line, node.col))

    def _see(self, ident: str):
        if ident not in self.order:
            self.order.append(ident)

    def _shown(self, ident: str) -> str:
        name = self.names.get(ident)
        return f"{ident} ({name})" if name else ident

    def _leaves(self, n: Node):
        if not n.children:
            yield n
            return
        for c in n.children:
            yield from self._leaves(c)

    # -- pass 1: find the input variables ---------------------------------- #
    def _stmt(self, n: Node, defined: set[str]) -> set[str]:
        lab = n.label
        if lab == ";":
            for c in n.children:
                defined = self._stmt(c, defined)
            return defined

        if lab in (":=", "="):
            ident, expr = n.children
            self._see(ident.label)
            self._expr(expr, defined)
            self.assigned.add(ident.label)
            return defined | {ident.label}

        self._err(f"Unknown statement {lab!r}", n)
        return defined

    def _expr(self, n: Node, defined: set[str]):
        if not n.children:
            if not is_number(n.label):
                self._see(n.label)
                if n.label not in defined:  # used before assigned -> input variable
                    n.is_input = True
                    self.inputs.setdefault(n.label, None)
            return
        for c in n.children:
            self._expr(c, defined)

    # -- driver ------------------------------------------------------------ #
    def analyze(self) -> SemanticResult:
        res = SemanticResult(root=self.root)
        self._stmt(self.root, set())
        if self.errors:
            res.errors = self.errors
            return res

        # values of the input variables
        entered: dict[str, str] = {}
        for ident in self.inputs:
            text = self.provided.get(ident)
            if text is None and self.ask is not None:
                text = self.ask(ident)
            if text is None:
                name = self.names.get(ident, "name")
                self.errors.append(SemError(
                    f"No value was given for {self._shown(ident)} (run interactively or pass --vars {name}=...)",
                    0, 0))
                continue
            text = text.strip()
            if not is_number(text):
                self.errors.append(SemError(
                    f"Invalid value {text!r} for {self._shown(ident)}: expected an integer or float", 0, 0))
                continue
            entered[ident] = text
        if self.errors:
            res.errors = self.errors
            return res

        # is there a float anywhere?
        leaves = list(self._leaves(self.root))
        literals = [l for l in leaves if is_number(l.label)]
        sources = [f"input {i} = {t}" for i, t in entered.items() if "." in t]
        sources += [f"literal {l.label} (line {l.line}, col {l.col})" for l in literals if "." in l.label]
        prog_type = "float" if sources else "int"

        # one float -> everything becomes float (every int leaf gets an inttofloat conversion)
        conversions: list[str] = []
        final = dict(entered)
        converted: set[str] = set()  # input variables that exist as int and as float
        if prog_type == "float":
            for l in literals:
                if "." not in l.label:
                    conversions.append(f"literal {l.label} (line {l.line}, col {l.col}): "
                                       f"{l.label} -> inttofloat -> {l.label}.0")
                    l.conv = True
            for ident, t in entered.items():
                if "." not in t:
                    final[ident] = t + ".0"
                    converted.add(ident)
                    conversions.append(f"{ident}(int) -> inttofloat -> {ident}(float)   "
                                       f"(input value {t} -> {t}.0)")
            for l in leaves:
                if l.is_input and l.label in converted:
                    l.conv = True

        res.prog_type = prog_type
        res.entered = entered
        res.final_inputs = final
        res.float_sources = sources
        res.conversions = conversions
        for ident in self.order:
            res.symbols[ident] = "int -> float" if ident in converted else prog_type
            parts = []
            if ident in self.inputs:
                parts.append("input")
            if ident in self.assigned:
                parts.append("assigned")
            res.roles[ident] = " + ".join(parts)
        return res



# --------------------------------------------------------------------------- #
# Interpreters (used to check that all three programs behave the same)
# --------------------------------------------------------------------------- #
class RunError(Exception):
    pass



def display_tree(n: Node) -> Node:
    """Copy of the tree for drawing: a converted leaf becomes the chain  float -> inttofloat -> int,
    e.g. 60.0 / inttofloat / 60  or  id3(float) / inttofloat / id3(int)."""
    if n.conv:
        if is_number(n.label):
            top, low = n.label + ".0", n.label
        else:
            top, low = f"{n.label}(float)", f"{n.label}(int)"
        return Node(top, [Node("inttofloat", [Node(low)])])
    return Node(n.label, [display_tree(c) for c in n.children])


# =========================================================================== #
# Engine (no GUI)
# =========================================================================== #
ASSIGN_TYPES = ("EQUAL", "ASSIGN")          # '=' and ':=' are both shown as 'is'
PREC = {"+": 1, "-": 1, "*": 2, "/": 2}


def v_ids(tokens) -> dict[str, str]:
    """Name each distinct identifier V1, V2, V3 ... in order of first appearance."""
    ids: dict[str, str] = {}
    for t in tokens:
        if t.type == "IDENTIFIER" and t.lexeme not in ids:
            ids[t.lexeme] = f"V{len(ids) + 1}"
    return ids


def token_label(t, vids: dict[str, str]) -> str:
    """Token type as shown in the Hybrid tab: V1, V2 ... for identifiers, IS for '=' / ':='."""
    if t.type == "IDENTIFIER":
        return vids[t.lexeme]
    if t.type in ASSIGN_TYPES:
        return "IS"
    return t.type


def stream_text(tokens, vids: dict[str, str]) -> str:
    out = []
    for t in tokens:
        if t.type == "IDENTIFIER":
            out.append(vids[t.lexeme])
        elif t.type in ASSIGN_TYPES:
            out.append(" is ")
        elif t.type == "SEMICOLON":
            out.append("; ")
        else:
            out.append(t.lexeme)
    return "".join(out).strip()


def to_hybrid(n: Node) -> Node:
    """Copy of a tree in which the assignment operators ('=' / ':=') are written 'is'."""
    label = "is" if n.label in (":=", "=") else n.label
    return Node(label, [to_hybrid(c) for c in n.children], n.line, n.col)


def statements(root: Node) -> list[Node]:
    return list(root.children) if root.label == ";" else [root]


def expr_text(n: Node) -> str:
    if not n.children:
        return n.label
    left, right = n.children

    def wrap(child: Node, is_right: bool) -> str:
        text = expr_text(child)
        if child.children and (PREC[child.label] < PREC[n.label]
                               or (is_right and PREC[child.label] == PREC[n.label])):
            return f"({text})"
        return text

    return f"{wrap(left, False)} {n.label} {wrap(right, True)}"


def stmt_text(st: Node) -> str:
    target, expr = st.children
    return f"{target.label} is {expr_text(expr)}"


def value_tree(n: Node, env: dict, sem) -> Node:
    """The expression tree with real values: a variable leaf gets its current value as a child
        V1          V1
        |    or     |         (converted int:  V1 / 20.0 / inttofloat / 20)
        20          20
    and a converted int literal keeps the semantic tree's chain  60.0 / inttofloat / 60."""
    if n.children:
        return Node(n.label, [value_tree(c, env, sem) for c in n.children])
    if is_number(n.label):
        if n.conv:
            return Node(n.label + ".0", [Node("inttofloat", [Node(n.label)])])
        return Node(n.label)
    shown = fmt_value(env[n.label])
    if n.conv:
        return Node(n.label, [Node(shown, [Node("inttofloat", [Node(sem.entered[n.label])])])])
    return Node(n.label, [Node(shown)])


def _evaluate(n: Node, env: dict, is_float: bool, ops: list[str]):
    if not n.children:
        if is_number(n.label):
            v = to_value(n.label)
            return float(v) if is_float else v
        if n.label not in env:
            raise RunError(f"{n.label} has no value")
        return env[n.label]
    a = _evaluate(n.children[0], env, is_float, ops)
    b = _evaluate(n.children[1], env, is_float, ops)
    try:
        r = eval_op(n.label, a, b, is_float)
    except ZeroDivisionError:
        raise RunError(f"division by zero ({fmt_value(a)} / {fmt_value(b)})")
    ops.append(f"{fmt_value(a)} {n.label} {fmt_value(b)} = {fmt_value(r)}")
    return r


@dataclass
class Step:
    n: int
    target: str                     # the variable that is assigned (V1, ...)
    text: str                       # e.g.  V3 is V1 * 2.0 + V2
    before: Node                    # the statement's tree with the real values
    after: Node | None = None       # V3 / value
    value: object = None
    ops: list[str] = field(default_factory=list)
    env: dict = field(default_factory=dict)    # every variable's value after this step
    error: str = ""
    span: tuple = (0, 0, 0)         # (line, col, length) of the assigned variable in the source


@dataclass
class Execution:
    initial: dict                                    # input values after conversion
    steps: list[Step] = field(default_factory=list)
    history: dict = field(default_factory=dict)      # id -> [(event, value), ...]
    final: dict = field(default_factory=dict)        # values when the run ended
    error: str = ""


def direct_execute(sem, names: dict[str, str]) -> Execution:
    """Phase 4: evaluate the semantic tree with the real values, one statement at a time."""
    is_float = sem.prog_type == "float"
    env = {i: to_value(t) for i, t in sem.final_inputs.items()}
    ex = Execution(initial=dict(env),
                   history={i: [("input", v)] for i, v in env.items()})

    for n, st in enumerate(statements(sem.root), 1):
        target, expr = st.children
        step = Step(n, target.label, stmt_text(st),
                    Node("is", [Node(target.label), value_tree(expr, env, sem)]),
                    span=(target.line, target.col, len(names.get(target.label, target.label))))
        try:
            value = _evaluate(expr, env, is_float, step.ops)
        except RunError as e:
            step.error = str(e)
            step.env = dict(env)
            ex.steps.append(step)
            ex.error = f"statement {n} ({step.text}): {e}"
            break
        env[target.label] = value
        ex.history.setdefault(target.label, []).append((f"#{n}", value))
        step.value = value
        step.after = Node(target.label, [Node(fmt_value(value))])
        step.env = dict(env)
        ex.steps.append(step)
    ex.final = dict(env)
    return ex


def history_text(ex: Execution | None, ident: str) -> str:
    if ex is None or ident not in ex.history:
        return "-"
    return "  →  ".join(fmt_value(v) for _, v in ex.history[ident])



# --------------------------------------------------------------------------- #
# Input handling
# --------------------------------------------------------------------------- #
class ConsoleAsker:
    """Asks the user for the value of an input variable (re-asks until it is a number)."""

    def __init__(self, names: dict[str, str]):
        self.names = names  # id -> source name
        self.announced = False

    def __call__(self, ident: str) -> str | None:
        if not self.announced:
            print("The program uses variables that have no value yet.")
            print("Enter a value for each one (integer such as 5, or float such as 2.5):")
            self.announced = True
        label = f"{self.names.get(ident, ident)} ({ident})"
        while True:
            try:
                text = input(f"  {label} = ").strip()
            except EOFError:
                print()
                return None
            if is_number(text):
                return text
            print("    not a valid number - use digits with an optional '.', e.g. 7 or 2.5")


def parse_vars(chunks: list[str], parser: argparse.ArgumentParser) -> dict[str, str]:
    out: dict[str, str] = {}
    for chunk in chunks:
        for piece in re.split(r"[,\s;]+", chunk.strip()):
            if not piece:
                continue
            m = re.match(r"^([A-Za-z][A-Za-z0-9_]*)=(.+)$", piece)
            if not m or not is_number(m.group(2)):
                parser.error(f"bad --vars entry {piece!r}: use name=number, e.g. x=5 or r=2.5")
            out[m.group(1)] = m.group(2)
    return out



# --------------------------------------------------------------------------- #
# Output
# --------------------------------------------------------------------------- #
def phase_header(title: str):
    print()
    print("=" * 56)
    print(f" {title}")
    print("=" * 56)


def print_tokens(tokens: list[Token], vids: dict[str, str]):
    print("=" * 56)
    print(" PHASE 1: LEXICAL ANALYZER - TOKENS")
    print("=" * 56)
    print(f"{'#':<4}{'LEXEME':<14}{'TOKEN TYPE':<16}{'LINE:COL'}")
    print("-" * 56)
    for i, t in enumerate(tokens, 1):
        print(f"{i:<4}{t.lexeme:<14}{token_label(t, vids):<16}{t.line}:{t.col}")
    print("-" * 56)
    print(f"Total tokens: {len(tokens)}")


def print_stream(tokens: list[Token], vids: dict[str, str]):
    print("\nToken stream:")
    print("  " + stream_text(tokens, vids))


def print_symbol_table(vids: dict[str, str]):
    print("\nSymbol table (identifiers):")
    if not vids:
        print("  (none)")
    for name, ident in vids.items():
        print(f"  {ident:<6}{name}")


def print_semantic(res: SemanticResult, names: dict[str, str]):
    if res.errors:
        print()
        for e in res.errors:
            print(f"Semantic error at line {e.line}, col {e.col}: {e.message}" if e.line
                  else f"Semantic error: {e.message}")
        return

    print("\nInput variables (used before being assigned):")
    if not res.entered:
        print("  (none)")
    else:
        print(f"  {'ID':<8}{'NAME':<10}{'ENTERED':<12}{'AFTER CONVERSION'}")
        for ident, text in res.entered.items():
            print(f"  {ident:<8}{names.get(ident, ''):<10}{text:<12}{res.final_inputs[ident]}")

    print("\nFloat check:")
    if res.float_sources:
        for s in res.float_sources:
            print(f"  float found: {s}")
        print("  -> at least one float exists, so the WHOLE program is float")
    else:
        print("  no float found -> the program is int")

    if res.conversions:
        print("\nConversions to float:")
        for c in res.conversions:
            print(f"  {c}")

    print("\nSemantic tree  (inttofloat = an int converted to float):")
    print(draw_tree(to_hybrid(display_tree(res.root))))


def print_execution(sem: SemanticResult, ex: Execution, names: dict[str, str]):
    for step in ex.steps:
        print(f"\nStep {step.n}:  {step.text}")
        print("Tree with real values:")
        print(draw_tree(to_hybrid(step.before)))
        for k, op in enumerate(step.ops, 1):
            print(f"  {k}. {op}")
        if step.error:
            print(f"  -> error: {step.error}")
        else:
            print(f"  -> {step.target} = {fmt_value(step.value)}")
            print(draw_tree(step.after))

    print("\nSymbol table (identifiers and their values):")
    print(f"  {'ID':<6}{'NAME':<10}{'TYPE':<14}{'VALUE':<12}HISTORY")
    for ident, typ in sem.symbols.items():
        value = fmt_value(ex.final[ident]) if ident in ex.final else "-"
        print(f"  {ident:<6}{names.get(ident, ''):<10}{typ:<14}{value:<12}{history_text(ex, ident)}")
    if ex.error:
        print(f"\nRun-time error: {ex.error}")
    else:
        print(f"\nExecuted {len(ex.steps)} statement(s).")


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="hybrid_compiler.py",
                                 description="Hybrid compiler (phases 1-4: lexical, syntax, semantic, direct execution)")
    ap.add_argument("source", nargs="*", help="source code of the program")
    ap.add_argument("-f", "--file", help="read the source code from a file")
    ap.add_argument("--show-comments", action="store_true", help="also list the comments found")
    ap.add_argument("--vars", action="append", default=[], metavar="x=5,y=2.5",
                    help="values for the input variables (otherwise you are asked)")
    args = ap.parse_args(argv)
    provided = parse_vars(args.vars, ap)

    if args.file:
        try:
            with open(args.file, encoding="utf-8") as f:
                source = f.read()
        except OSError as e:
            print(f"Cannot read {args.file!r}: {e}")
            return 1
    elif args.source:
        source = " ".join(args.source)
    else:
        source = input("Enter source code: ")

    print(f"Source code: {source!r}\n")

    # ---- Phase 1 ----------------------------------------------------------- #
    lexer = Lexer(source)
    tokens = lexer.tokenize()
    vids = v_ids(tokens)                        # name -> V1, V2, ...
    names = {v: n for n, v in vids.items()}     # V-id -> name

    print_tokens(tokens, vids)
    print_stream(tokens, vids)
    print_symbol_table(vids)

    if args.show_comments:
        print("\nComments (ignored by the scanner):")
        for c in lexer.comments:
            print(f"  {c.line}:{c.col}  {c.lexeme}")
        if not lexer.comments:
            print("  (none)")

    if lexer.errors:
        print(f"\n{len(lexer.errors)} lexical error(s):")
        for e in lexer.errors:
            print(f"  Line {e.line}, col {e.col}: {e.message}")
        print("\nSyntax tree skipped because of the lexical errors above.")
        return 1
    print("\nLexical analysis completed with no errors.")

    # ---- Phase 2 ----------------------------------------------------------- #
    try:
        root = Parser(tokens, (lexer.line, lexer.col), vids).parse()
    except ParseError as e:
        phase_header("PHASE 2: SYNTAX TREE")
        print(f"Syntax error at line {e.line}, col {e.col}: {e.message}")
        return 1
    phase_header("PHASE 2: SYNTAX TREE")
    print(draw_tree(to_hybrid(root)))

    # ---- Phase 3 ----------------------------------------------------------- #
    phase_header("PHASE 3: SEMANTIC ANALYSIS")
    provided_ids = {vids[n]: v for n, v in provided.items() if n in vids}
    analyzer = SemanticAnalyzer(root, provided_ids, ConsoleAsker(names), names)
    sem = analyzer.analyze()
    unused = [n for n in provided if n not in vids or vids[n] not in analyzer.inputs]
    if unused and not sem.errors:
        print(f"(note: --vars gave values for {', '.join(unused)}, which are not input variables)")
    print_semantic(sem, names)
    if sem.errors:
        print("\nCompilation stopped because of the semantic errors above.")
        return 1

    # ---- Phase 4 ----------------------------------------------------------- #
    phase_header("PHASE 4: DIRECT EXECUTION")
    ex = direct_execute(sem, names)
    print_execution(sem, ex, names)
    return 1 if ex.error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
