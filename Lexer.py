import argparse
import copy
import math
import re
import sys
from collections import Counter
from dataclasses import dataclass, field

# --------------------------------------------------------------------------- #
# Token definitions
# --------------------------------------------------------------------------- #
RESERVED_WORDS = ("if", "then", "else", "end", "repeat", "until", "read", "write")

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
    fa: str = ""  # name of the finite automaton that accepted this token
    path: str = ""  # states the FA went through, e.g.  1 -i-> 2 -f-> 3


@dataclass
class LexError:
    message: str
    line: int
    col: int
    length: int = 1  # how many characters of source the error covers (used by the GUI)


# --------------------------------------------------------------------------- #

# --------------------------------------------------------------------------- #
ERROR = "error"


def is_letter(ch: str) -> bool:
    return ch.isascii() and ch.isalpha()


def is_digit(ch: str) -> bool:
    return ch.isascii() and ch.isdigit()


def _show(ch: str) -> str:
    """How a character is written on an arrow."""
    return {" ": "space", "\t": "\\t", "\r": "\\r", "\n": "\\n"}.get(ch, ch)


def _eq(c: str):
    return lambda ch, c=c: ch == c


@dataclass
class FA:
    name: str
    token: str
    trans: dict
    other: dict = field(default_factory=dict)
    finals: frozenset = frozenset()  # the final (accepting) state(s), e.g. {"3"} for 'if'
    start: str = "1"
    # when one FA recognizes several tokens: final state -> token type (e.g. 2 -> LPAREN, 3 -> RPAREN)
    final_tokens: dict = field(default_factory=dict)

    def token_for(self, state: str) -> str:
        """Token type produced when the FA stops in `state`."""
        return self.final_tokens.get(state, self.token)

    def step(self, state: str, ch: str) -> str:
        if state == ERROR:
            return ERROR  # error --all--> error
        for _, test, nxt in self.trans.get(state, []):
            if test(ch):
                return nxt
        return self.other.get(state, ERROR)

    def run(self, src: str, pos: int) -> tuple[int, str, str]:
        """Longest accepted prefix of src[pos:]: (length, path taken, final state reached)."""

        state, i = self.start, pos
        path = [state]
        best_len, best_steps, best_state = 0, 0, ""
        while i < len(src):
            state = self.step(state, src[i])
            if state == ERROR:
                break
            path.append(f"-{_show(src[i])}-> {state}")
            i += 1
            if state in self.finals:
                best_len, best_steps, best_state = i - pos, len(path), state
        return best_len, " ".join(path[:best_steps]), best_state

    def states(self) -> list[str]:
        """States reachable from the start state, in the order they are first reached."""
        order, todo = [], [self.start]
        while todo:
            s = todo.pop(0)
            if s in order or s == ERROR:
                continue
            order.append(s)
            todo += [n for _, _, n in self.trans.get(s, [])] + [self.other.get(s, ERROR)]
        return order

    def finals_text(self) -> str:
        """'3', or '2 (LPAREN), 3 (RPAREN)' when each final state gives its own token."""
        if self.final_tokens:
            return ", ".join(f"{st} ({self.token_for(st)})" for st in sorted(self.finals))
        return ", ".join(sorted(self.finals))

    def other_label(self, state: str) -> str:
        """Label of the 'every other character' arrow: all, ~x, ~(x|y), or ~{(, )} for brackets."""
        labels = [label for label, _, _ in self.trans.get(state, [])]
        if not labels:
            return "all"
        if len(labels) == 1 and "|" not in labels[0]:
            return "~" + labels[0]
        if any(ch in label for label in labels for ch in "()"):
            return "~{" + ", ".join(labels) + "}"  # ~((|)) would be unreadable
        return "~(" + "|".join(labels) + ")"

    def describe(self) -> list[str]:

        out = [f"FA for {self.name}   (token {self.token}, start state {self.start}, "
               f"final state {self.finals_text()})"]
        for s in self.states():
            for label, _, nxt in self.trans.get(s, []):
                out.append(f"    {s:<6}--{label}-->  {nxt}")
            out.append(f"    {s:<6}--{self.other_label(s)}-->  {self.other.get(s, ERROR)}")
        out.append(f"    {ERROR:<6}--all-->  {ERROR}      (all = any character)")
        return out


def word_fa(text: str, token: str, name: str | None = None) -> FA:
    """FA that accepts exactly `text`: 1 -c1-> 2 -c2-> ... -cn-> n+1 (n+1 is the final state)."""
    states = [str(k) for k in range(1, len(text) + 2)]
    trans = {states[k]: [(text[k], _eq(text[k]), states[k + 1])] for k in range(len(text))}
    return FA(name or f"'{text}'", token, trans, finals=frozenset({states[-1]}))


# identifier:  letter (letter | digit | _)*
IDENTIFIER_FA = FA("identifier", "IDENTIFIER", {
    "1": [("letter", is_letter, "2")],
    "2": [("letter|digit|_", lambda ch: is_letter(ch) or is_digit(ch) or ch == "_", "2")],
}, finals=frozenset({"2"}))

# integer number:  digit+
INT_FA = FA("integer number", "INT_NUM", {
    "1": [("digit", is_digit, "2")],
    "2": [("digit", is_digit, "2")],
}, finals=frozenset({"2"}))

# float number:  digit+ . digit+
FLOAT_FA = FA("float number", "FLOAT_NUM", {
    "1": [("digit", is_digit, "2")],
    "2": [("digit", is_digit, "2"), (".", _eq("."), "3")],
    "3": [("digit", is_digit, "4")],
    "4": [("digit", is_digit, "4")],
}, finals=frozenset({"4"}))

# parentheses:  one FA for both  (  and  )
#   1 --(--> 2   final state 2 gives LPAREN
#   2 --)--> 3   final state 3 gives RPAREN
# The scanner keeps this FA "open" between the two brackets: a '(' takes it 1 -> 2 and the
# matching ')' continues from state 2 -> 3 (see Lexer._paren_match). Each bracket is one token.
PAREN_FA = FA("parentheses ( )", "LPAREN / RPAREN", {
    "1": [("(", _eq("("), "2")],
    "2": [(")", _eq(")"), "3")],
}, finals=frozenset({"2", "3"}), final_tokens={"2": "LPAREN", "3": "RPAREN"})

# line comment:  %% followed by anything up to the end of the line
LINE_COMMENT_FA = FA("comment %%", "COMMENT", {
    "1": [("%", _eq("%"), "2")],
    "2": [("%", _eq("%"), "3")],
    "3": [("\\n", _eq("\n"), ERROR)],
}, other={"3": "3"}, finals=frozenset({"3"}))

# block comment:  { anything except } }
BLOCK_COMMENT_FA = FA("comment { }", "COMMENT", {
    "1": [("{", _eq("{"), "2")],
    "2": [("}", _eq("}"), "3")],
}, other={"2": "2"}, finals=frozenset({"3"}))

# white space (not a token, the scanner skips it)
WHITESPACE_FA = FA("white space", "WHITESPACE", {
    "1": [("space|\\t|\\r|\\n", lambda ch: ch in " \t\r\n", "2")],
    "2": [("space|\\t|\\r|\\n", lambda ch: ch in " \t\r\n", "2")],
}, finals=frozenset({"2"}))

# Every FA, one per token. When two FAs accept the same length, the one listed
# first wins, so the reserved words come before the identifier FA.
ALL_FAS: list[FA] = (
        [word_fa(w, w.upper(), f"reserved word '{w}'") for w in RESERVED_WORDS]
        + [IDENTIFIER_FA, INT_FA, FLOAT_FA]
        + [word_fa(":=", "ASSIGN", "assignment ':='")]
        + [word_fa(s, t, f"symbol '{s}'") for s, t in SINGLE_CHAR_TOKENS.items() if s not in "()"]
        + [PAREN_FA]
        + [LINE_COMMENT_FA, BLOCK_COMMENT_FA, WHITESPACE_FA]
)


# --------------------------------------------------------------------------- #
# Scanner: runs every FA at the current position and keeps the longest match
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
        self.fas = ALL_FAS
        self.open_parens = 0  # '(' seen so far that still wait for their ')'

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

    def _advance_n(self, n: int):
        for _ in range(n):
            self._advance()

    def _error(self, msg: str, line: int, col: int, length: int = 1):
        self.errors.append(LexError(msg, line, col, length))

    def _paren_match(self) -> tuple[int, str, str]:
        """The parentheses FA, one bracket per token:
            '('  starts the FA in state 1:      1 -(-> 2          (LPAREN)
            ')'  continues the FA of the '(':   2 -)-> 3          (RPAREN)
        A ')' without an open '(' has no state 2 to continue from, so it is not accepted."""
        ch = self._peek()
        if ch == "(":
            return 1, "1 -(-> 2", "2"
        if ch == ")" and self.open_parens > 0:
            return 1, "2 -)-> 3", "3"
        return 0, "", ""

    def _longest_match(self) -> tuple[FA | None, int, str, str]:
        """Run every FA from the current position; the longest accepted lexeme wins
        (on a tie the FA listed first wins, e.g. 'if' beats identifier)."""
        best_fa, best_len, best_path, best_state = None, 0, "", ""
        for fa in self.fas:
            if fa is PAREN_FA:
                length, path, state = self._paren_match()
            else:
                length, path, state = fa.run(self.src, self.pos)
            if length > best_len:
                best_fa, best_len, best_path, best_state = fa, length, path, state
        return best_fa, best_len, best_path, best_state

    # -- main loop --------------------------------------------------------- #
    def tokenize(self):
        while self.pos < len(self.src):
            line, col = self.line, self.col
            fa, length, path, end = self._longest_match()

            if fa is None:  # every FA ended in its error state
                self._no_match(line, col)
                continue

            if fa.token in ("INT_NUM", "FLOAT_NUM") and self._bad_number(fa, length, line, col):
                continue

            lexeme = self.src[self.pos:self.pos + length]
            self._advance_n(length)
            if fa.token == "WHITESPACE":
                continue
            if fa is PAREN_FA:
                self.open_parens += 1 if lexeme == "(" else -1
            tok = Token(fa.token_for(end), lexeme, line, col, fa.name, path)
            if fa.token == "COMMENT":
                self.comments.append(tok)
            else:
                self.tokens.append(tok)

        return self.tokens

    def _no_match(self, line: int, col: int):
        """No FA accepted anything at this position: report why."""
        ch = self._peek()
        start = self.pos
        if ch == "{":  # the '{ }' FA reached the end of input still in state 2
            self._advance_n(len(self.src) - self.pos)
            self._error("Unterminated comment: missing '}'", line, col, self.pos - start)
            return
        self._advance()
        if ch == "%":  # the '%%' FA went to error in state 2
            msg = "Illegal character '%' (a comment must start with '%%')"
        elif ch == "}":
            msg = "Unexpected '}' with no matching '{'"
        elif ch == ")":  # the parentheses FA has no state 2 to continue from
            msg = "Unexpected ')' with no matching '('"
        elif ch == ":":  # the ':=' FA went to error in state 2
            msg = "Illegal character ':' (did you mean ':=' ?)"
        else:
            msg = f"Illegal character {ch!r}"
        self._error(msg, line, col)

    def _bad_number(self, fa: FA, length: int, line: int, col: int) -> bool:
        """A number FA accepted, but what follows makes it malformed ('2.' or '3abc')."""
        start = self.pos
        nxt = self._peek(length)

        if fa.token == "INT_NUM" and nxt == ".":
            # the float FA stopped in state 3: a digit is expected after '.'
            self._advance_n(length + 1)
            self._error(f"Malformed number '{self.src[start:self.pos]}' (digit expected after '.')",
                        line, col, self.pos - start)
            return True

        if is_letter(nxt) or nxt == "_":
            # a number glued to a letter / underscore, e.g. 3abc or 2.0x
            self._advance_n(length)
            while is_letter(self._peek()) or is_digit(self._peek()) or self._peek() == "_":
                self._advance()
            self._error(f"Malformed token '{self.src[start:self.pos]}' (identifiers cannot start with a digit)",
                        line, col, self.pos - start)
            return True

        return False


def identifier_ids(tokens: list[Token]) -> dict[str, str]:
    """Name each distinct identifier id1, id2, id3 ... in order of first appearance."""
    ids: dict[str, str] = {}
    for t in tokens:
        if t.type == "IDENTIFIER" and t.lexeme not in ids:
            ids[t.lexeme] = f"id{len(ids) + 1}"
    return ids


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
# Phase 4: intermediate code (three-address code)
#
#   x = a + b            binary operation  (+ - * /)
#   x = a                copy
#   x = inttofloat(a)    int -> float conversion (a is an int literal or variable id)
# --------------------------------------------------------------------------- #
BINOPS = {"+", "-", "*", "/"}
PURE = BINOPS | {"itof"}  # instructions whose result depends only on their operands


@dataclass
class Instr:
    op: str
    a: str = ""
    b: str = ""
    res: str = ""

    def __str__(self) -> str:
        if self.op == "copy":
            return f"{self.res} = {self.a}"
        if self.op == "itof":
            return f"{self.res} = inttofloat({self.a})"
        return f"{self.res} = {self.a} {self.op} {self.b}"


def _uses(ins: Instr) -> list[str]:
    """Names (variables / temporaries) read by an instruction."""
    ops = [ins.a, ins.b] if ins.op in BINOPS else [ins.a]
    return [o for o in ops if o and not is_number(o)]


def _def(ins: Instr) -> str:
    """Name written by an instruction."""
    return ins.res


class TACGenerator:
    """Walks the (type-checked) syntax tree and emits three-address code."""

    def __init__(self, root: Node, taken_names):
        self.root = root
        self.taken = set(taken_names)  # variable ids: temporaries must not reuse them
        self.code: list[Instr] = []
        self.temps: set[str] = set()
        self._t = 0

    def new_temp(self) -> str:
        while True:
            self._t += 1
            name = f"temp{self._t}"
            if name not in self.taken:
                break
        self.temps.add(name)
        return name

    def emit(self, op: str, a: str = "", b: str = "", res: str = ""):
        self.code.append(Instr(op, a, b, res))

    def generate(self) -> list[Instr]:
        self._stmt(self.root)
        return self.code

    def _expr(self, n: Node) -> str:
        if not n.children:
            if n.conv:  # int leaf in a float program: temp = inttofloat(leaf)
                t = self.new_temp()
                self.emit("itof", n.label, res=t)
                return t
            return n.label
        a = self._expr(n.children[0])
        b = self._expr(n.children[1])
        t = self.new_temp()
        self.emit(n.label, a, b, t)
        return t

    def _stmt(self, n: Node):
        if n.label == ";":
            for c in n.children:
                self._stmt(c)
        else:  # assignment
            place = self._expr(n.children[1])
            self.emit("copy", place, res=n.children[0].label)


# --------------------------------------------------------------------------- #
# Phase 5: optimizer

# --------------------------------------------------------------------------- #
class Optimizer:
    def __init__(self, code: list[Instr], temps, is_float: bool):
        self.code = [Instr(i.op, i.a, i.b, i.res) for i in code]
        self.temps = set(temps)
        self.is_float = is_float
        self.log: list[str] = []

    def _note(self, kind: str, before, after):
        b = " ; ".join(str(x) for x in before) if isinstance(before, list) else str(before)
        self.log.append(f"{kind:<12}{b}   =>   {after}")

    # -- constant folding helper ------------------------------------------- #
    def _fold(self, op: str, a: str, b: str) -> str | None:
        x, y = to_num(a, self.is_float), to_num(b, self.is_float)
        try:
            r = eval_op(op, x, y, self.is_float)
        except ZeroDivisionError:
            return None  # leave the division for run time
        if self.is_float:
            if not math.isfinite(r):
                return None
            return fmt_float(r)
        return str(r)

    def _simplify(self, ins: Instr) -> Instr:
        a, b, op = ins.a, ins.b, ins.op
        zero = "0.0" if self.is_float else "0"

        def is_v(s: str, v) -> bool:
            return is_number(s) and to_value(s) == v

        if is_number(a) and is_number(b):
            r = self._fold(op, a, b)
            if r is not None:
                new = Instr("copy", r, res=ins.res)
                self._note("fold", ins, new)
                return new

        new = None
        kind = "algebra"
        if op == "+":
            if is_v(b, 0):
                new = Instr("copy", a, res=ins.res)
            elif is_v(a, 0):
                new = Instr("copy", b, res=ins.res)
        elif op == "-":
            if is_v(b, 0):
                new = Instr("copy", a, res=ins.res)
        elif op == "*":
            if is_v(b, 1):
                new = Instr("copy", a, res=ins.res)
            elif is_v(a, 1):
                new = Instr("copy", b, res=ins.res)
            elif is_v(a, 0) or is_v(b, 0):
                new = Instr("copy", zero, res=ins.res)
            elif is_v(b, 2) and not is_number(a):
                new, kind = Instr("+", a, a, ins.res), "strength"
            elif is_v(a, 2) and not is_number(b):
                new, kind = Instr("+", b, b, ins.res), "strength"
        elif op == "/":
            if is_v(b, 1):
                new = Instr("copy", a, res=ins.res)
        if new is not None:
            self._note(kind, ins, new)
            return new
        return ins

    # -- passes ------------------------------------------------------------ #
    def _pass_propagate(self, code):
        out: list[Instr] = []
        env: dict[str, str] = {}  # name -> constant or other name it currently equals
        for ins in code:
            cur = Instr(ins.op, ins.a, ins.b, ins.res)
            cur.a = env.get(cur.a, cur.a)
            if cur.op in BINOPS:
                cur.b = env.get(cur.b, cur.b)
            if str(cur) != str(ins):
                self._note("propagate", ins, cur)

            if cur.op in BINOPS:
                cur = self._simplify(cur)
            elif cur.op == "itof":
                if is_number(cur.a):  # inttofloat(60) -> 60.0
                    new = Instr("copy", fmt_float(float(to_value(cur.a))), res=cur.res)
                    self._note("fold", cur, new)
                else:  # inttofloat(id3) -> id3: converted implicitly when loaded (LDF)
                    new = Instr("copy", cur.a, res=cur.res)
                    self._note("implicit", cur, new)
                cur = new

            d = _def(cur)
            env = {k: v for k, v in env.items() if k != d and v != d}
            if cur.op == "copy" and cur.a != d:
                env[d] = cur.a
            out.append(cur)
        return out

    @staticmethod
    def _key(ins: Instr):
        a, b = ins.a, ins.b
        if ins.op in ("+", "*"):
            a, b = sorted((a, b))
        return (ins.op, a, b)

    def _pass_cse(self, code):
        out: list[Instr] = []
        table: dict[tuple, str] = {}
        for ins in code:
            new = ins
            if ins.op in PURE:
                holder = table.get(self._key(ins))
                if holder is not None:
                    new = Instr("copy", holder, res=ins.res)
                    self._note("cse", ins, new)
            d = _def(new)
            table = {k: v for k, v in table.items() if v != d and d not in k[1:]}
            if new.op in PURE and d not in (new.a, new.b):
                table[self._key(new)] = d
            out.append(new)
        return out

    def _pass_coalesce(self, code):
        counts = Counter(u for ins in code for u in _uses(ins))
        out: list[Instr] = []
        i = 0
        while i < len(code):
            ins = code[i]
            nxt = code[i + 1] if i + 1 < len(code) else None
            if ins.res in self.temps and nxt is not None and nxt.op == "copy" \
                    and nxt.a == ins.res and counts[ins.res] == 1:
                new = Instr(ins.op, ins.a, ins.b, nxt.res)
                self._note("coalesce", [ins, nxt], new)
                out.append(new)
                i += 2
                continue
            out.append(ins)
            i += 1
        return out

    def _pass_dce(self, code):
        code = list(code)
        while True:
            used = {u for ins in code for u in _uses(ins)}
            keep = []
            for ins in code:
                d = _def(ins)
                if ins.op == "copy" and ins.res == ins.a:
                    self._note("dead code", ins, "(removed: copies a variable to itself)")
                    continue
                if d in self.temps and d not in used:
                    self._note("dead code", ins, f"(removed: {d} is never used)")
                    continue
                keep.append(ins)
            if len(keep) == len(code):
                return keep
            code = keep

    def run(self) -> list[Instr]:
        code = self.code
        for _ in range(30):
            before = [str(i) for i in code]
            code = self._pass_propagate(code)
            code = self._pass_cse(code)
            code = self._pass_coalesce(code)
            code = self._pass_dce(code)
            if [str(i) for i in code] == before:
                break
        return code


# --------------------------------------------------------------------------- #
# Phase 6: code generator

# --------------------------------------------------------------------------- #
@dataclass
class Asm:
    op: str
    args: list[str] = field(default_factory=list)
    comment: str = ""


def format_asm(a: Asm) -> str:
    text = f"    {a.op:<8}{', '.join(a.args)}".rstrip()
    return text + (f"    ; {a.comment}" if a.comment else "")


class CodeGenerator:
    ARITH = {"+": "ADD", "-": "SUB", "*": "MUL", "/": "DIV"}

    # base mnemonic -> real mnemonic (an F is appended in a float program: ADDF, LDF, STRF ...)
    MNEMONIC = {"LD": "LD", "ST": "STR",
                "ADD": "ADD", "SUB": "SUB", "MUL": "MUL", "DIV": "DIV"}

    def __init__(self, code: list[Instr], temps, is_float: bool, num_regs: int = 6):
        self.code = code
        self.temps = set(temps)
        self.is_float = is_float
        self.pool = [f"R{k}" for k in range(1, num_regs + 1)]
        self.s1 = f"R{num_regs + 1}"
        self.s2 = f"R{num_regs + 2}"
        self.asm: list[Asm] = []
        self.reg_of: dict[str, str] = {}
        self.spilled: list[str] = []
        self.last_use: dict[str, int] = {}
        for i, ins in enumerate(code):
            for u in _uses(ins):
                if u in self.temps:
                    self.last_use[u] = i

    # -- helpers ----------------------------------------------------------- #
    def _emit(self, op: str, args: list[str] | None = None, comment: str = ""):
        if op in self.MNEMONIC:
            op = self.MNEMONIC[op] + ("F" if self.is_float else "")
        self.asm.append(Asm(op, args or [], comment))

    def _alloc(self, temp: str) -> str | None:
        busy = set(self.reg_of.values())
        for r in self.pool:
            if r not in busy:
                self.reg_of[temp] = r
                return r
        return None

    def _release(self, i: int, operands: list[str]):
        for o in set(operands):
            if o in self.reg_of and self.last_use.get(o, -1) <= i:
                del self.reg_of[o]

    def _src(self, opnd: str, scratch: str) -> str:
        """Where an operand can be read from; loads it into `scratch` when needed."""
        if is_number(opnd):
            return "#" + opnd
        if opnd in self.reg_of:
            return self.reg_of[opnd]
        self._emit("LD", [scratch, opnd])
        return scratch

    def _finish_temp(self, temp: str, i: int):
        if self.last_use.get(temp, i) <= i:
            self.reg_of.pop(temp, None)

    def _copy(self, res: str, a: str, i: int, to_float: bool = False):
        """res = a   (also used for inttofloat) with only LD / STR / ADD.
        An int literal is converted here by the compiler; an int variable is
        converted by LDF when it is loaded."""
        if is_number(a):
            kind, src = "imm", "#" + (fmt_float(float(to_value(a))) if to_float else a)
        elif a in self.reg_of:
            kind, src = "reg", self.reg_of[a]
        else:
            kind, src = "mem", a
        self._release(i, [a])
        zero = "#0.0" if self.is_float else "#0"

        if res in self.temps:
            r = self._alloc(res)
            if r is None:  # no free register: spill
                self.spilled.append(res)
                if kind in ("reg", "imm"):
                    self._emit("ST", [res, src], "spilled")
                else:
                    self._emit("LD", [self.s1, src])
                    self._emit("ST", [res, self.s1], "spilled")
            elif kind == "reg":
                if r != src:  # register -> register copy without a MOV
                    self._emit("ADD", [r, src, zero])
            else:  # immediate or memory variable: a plain (converting) load
                self._emit("LD", [r, src])
            self._finish_temp(res, i)
        else:  # the result is a variable in memory
            if kind in ("reg", "imm"):
                self._emit("ST", [res, src])
            else:
                self._emit("LD", [self.s1, src])
                self._emit("ST", [res, self.s1])

    # -- main -------------------------------------------------------------- #
    def generate(self) -> list[Asm]:
        for i, ins in enumerate(self.code):
            op = ins.op
            if op == "itof":
                self._copy(ins.res, ins.a, i, to_float=True)
            elif op == "copy":
                self._copy(ins.res, ins.a, i)
            else:
                la = self._src(ins.a, self.s1)
                lb = la if ins.b == ins.a else self._src(ins.b, self.s2)
                self._release(i, [ins.a, ins.b])
                opc = self.ARITH[op]
                if ins.res in self.temps:
                    r = self._alloc(ins.res)
                    if r:
                        self._emit(opc, [r, la, lb])
                    else:
                        self.spilled.append(ins.res)
                        self._emit(opc, [self.s1, la, lb])
                        self._emit("ST", [ins.res, self.s1], "spilled")
                    self._finish_temp(ins.res, i)
                else:
                    self._emit(opc, [self.s1, la, lb])
                    self._emit("ST", [ins.res, self.s1])
        self._emit("HALT")
        return self.asm


# --------------------------------------------------------------------------- #
# Interpreters (used to check that all three programs behave the same)
# --------------------------------------------------------------------------- #
class RunError(Exception):
    pass


def run_tac(code: list[Instr], inputs: dict[str, str], is_float: bool, implicit_float: bool = False):
    """`inputs` are the values exactly as typed: an int stays an int until inttofloat converts it.

    implicit_float: the code has no inttofloat (optimized code), so every variable that is
    read is converted to float on the fly, exactly as LDF does when it loads it."""
    mem = {n: to_value(t) for n, t in inputs.items()}

    def val(x: str):
        if is_number(x):
            return to_value(x)
        if x not in mem:
            raise RunError(f"'{x}' is used before it has a value")
        return float(mem[x]) if implicit_float else mem[x]

    try:
        for ins in code:
            if ins.op == "copy":
                mem[ins.res] = val(ins.a)
            elif ins.op == "itof":
                mem[ins.res] = float(val(ins.a))
            else:
                mem[ins.res] = eval_op(ins.op, val(ins.a), val(ins.b), is_float)
    except ZeroDivisionError:
        raise RunError("division by zero")
    return mem


ASM_TO_OP = {"ADD": "+", "SUB": "-", "MUL": "*", "DIV": "/"}


def run_asm(asm: list[Asm], inputs: dict[str, str], is_float: bool):
    regs: dict[str, float | int] = {}
    mem = {n: to_value(t) for n, t in inputs.items()}

    def val(x: str):
        if x.startswith("#"):
            return to_value(x[1:])
        if x in regs:
            return regs[x]
        raise RunError(f"register {x} is used before it has a value")

    try:
        for a in asm:
            op, g = a.op, a.args
            if op == "HALT":
                break
            base = op[:-1] if op.endswith("F") else op  # LDF -> LD, ADDF -> ADD ...
            if base == "LD":
                if g[1].startswith("#"):
                    v = to_value(g[1][1:])
                elif g[1] in mem:
                    v = mem[g[1]]
                else:
                    raise RunError(f"'{g[1]}' is used before it has a value")
                regs[g[0]] = float(v) if op == "LDF" else v  # LDF converts int -> float
            elif base == "STR":
                mem[g[0]] = val(g[1])
            else:
                regs[g[0]] = eval_op(ASM_TO_OP[base], val(g[1]), val(g[2]), is_float)
    except ZeroDivisionError:
        raise RunError("division by zero")
    return mem


# --------------------------------------------------------------------------- #
# Output
# --------------------------------------------------------------------------- #
def display_type(t: Token, ids: dict[str, str]) -> str:
    """Token type as shown to the user: identifiers appear as id1, id2, ..."""
    return ids[t.lexeme] if t.type == "IDENTIFIER" else t.type


def phase_header(title: str):
    print()
    print("=" * 56)
    print(f" {title}")
    print("=" * 56)


def print_tokens(tokens: list[Token]):
    ids = identifier_ids(tokens)
    print("=" * 56)
    print(" PHASE 1: LEXICAL ANALYZER - TOKENS")
    print("=" * 56)
    print(f"{'#':<4}{'LEXEME':<14}{'TOKEN TYPE':<16}{'LINE:COL'}")
    print("-" * 56)
    for i, t in enumerate(tokens, 1):
        print(f"{i:<4}{t.lexeme:<14}{display_type(t, ids):<16}{t.line}:{t.col}")
    print("-" * 56)
    print(f"Total tokens: {len(tokens)}")


def print_stream(tokens: list[Token]):
    ids = identifier_ids(tokens)

    print("\nToken stream:")
    print("  " + "".join(
        ids[t.lexeme] if t.type == "IDENTIFIER" else t.lexeme
        for t in tokens
    ))


def print_symbol_table(tokens: list[Token]):
    ids = identifier_ids(tokens)
    print("\nSymbol table (identifiers):")
    if not ids:
        print("  (none)")
    for name, id_ in ids.items():
        print(f"  {id_:<6}{name}")


def print_fas():
    """Every finite automaton the scanner uses, one per token."""
    phase_header("PHASE 1: FINITE AUTOMATA (one per token)")
    print("start state 1, final state = the last number (shown in each FA's header), "
          "~x = any character except x")
    for fa in ALL_FAS:
        print()
        for line in fa.describe():
            print(line)


def print_fa_trace(tokens: list[Token]):
    """For each token: which FA accepted it and the states it went through."""
    print("\nFA trace (the FA that accepted each token and its path to the final state):")
    print(f"  {'LEXEME':<14}{'ACCEPTED BY':<24}{'PATH'}")
    for t in tokens:
        path = t.path if len(t.path) <= 60 else t.path[:57] + "..."
        print(f"  {t.lexeme:<14}{t.fa:<24}{path}")


def print_syntax_tree(root: Node):
    print()
    print("=" * 56)
    print(" PHASE 2: SYNTAX TREE")
    print("=" * 56)
    print(draw_tree(root))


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


def print_semantic(res: SemanticResult, names: dict[str, str]):
    if res.errors:
        print()
        for e in res.errors:
            where = f"line {e.line}, col {e.col}: " if e.line else ""
            print(f"Semantic error at {where}{e.message}" if e.line else f"Semantic error: {e.message}")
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

    print(f"\nSymbol table (program type: {res.prog_type}):")
    print(f"  {'ID':<8}{'NAME':<10}{'ROLE':<20}{'TYPE'}")
    for ident, t in res.symbols.items():
        print(f"  {ident:<8}{names.get(ident, ''):<10}{res.roles[ident]:<20}{t}")

    print("\nSemantic tree  (inttofloat = an int converted to float):")
    print(draw_tree(display_tree(res.root)))


def print_code(code: list[Instr]):
    if not code:
        print("  (empty)")
    for n, ins in enumerate(code, 1):
        print(f"{n:>3}  {ins}")


def print_asm(asm: list[Asm], num_regs: int, is_float: bool, spilled: list[str]):
    for a in asm:
        print(format_asm(a))
    print(f"\n; R1..R{num_regs} hold temporaries, R{num_regs + 1}/R{num_regs + 2} are scratch registers")
    if is_float:
        print("; #n = immediate constant, idN = memory variable; F-suffix ops (LDF, STRF, ADDF, ...) work on floats")
        print("; LDF converts an int in memory to float while loading it (this is the inttofloat)")
    else:
        print("; #n = immediate constant, idN = memory variable; integer operations")
    if spilled:
        print(f"; spilled to memory: {', '.join(spilled)}")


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


def run_check(sem: SemanticResult, tac, optimized, asm, is_float: bool):
    phase_header("EXECUTION CHECK (with the input values above)")
    runs = {
        "intermediate code": lambda: run_tac(tac, sem.entered, is_float),
        "optimized code": lambda: run_tac(optimized, sem.entered, is_float, implicit_float=is_float),
        "assembly": lambda: run_asm(asm, sem.entered, is_float),
    }
    results = {}
    for name, fn in runs.items():
        try:
            results[name] = fn()
        except RunError as e:
            results[name] = e

    first = results["intermediate code"]
    if isinstance(first, RunError):
        print(f"Run-time error: {first}")
        return
    print("Final values:   " + ", ".join(f"{n} = {fmt_value(first[n])}" for n in sem.symbols if n in first))

    def view(m):
        return {n: m[n] for n in sem.symbols if n in m}

    problems = []
    for name, r in results.items():
        if isinstance(r, RunError):
            problems.append(f"{name}: {r}")
        elif view(r) != view(first):
            problems.append(f"{name}: result differs from the intermediate code")
    if problems:
        print("Check FAILED:")
        for p in problems:
            print(f"  {p}")
    else:
        print("Check OK: intermediate code, optimized code and assembly give the same result.")


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="lexer.py", description="Tiny compiler (phases 1-6, arithmetic only)")
    ap.add_argument("source", nargs="*", help="source code of the program")
    ap.add_argument("-f", "--file", help="read the source code from a file")
    ap.add_argument("--show-comments", action="store_true", help="also list the comments found")
    ap.add_argument("--show-fa", action="store_true",
                    help="print every finite automaton and the path each token took through its FA")
    ap.add_argument("--vars", action="append", default=[], metavar="x=5,y=2.5",
                    help="values for the input variables (otherwise you are asked)")
    ap.add_argument("--regs", type=int, default=6, help="registers for temporaries (default 6)")
    ap.add_argument("--no-run", action="store_true", help="skip the execution check")
    args = ap.parse_args(argv)
    if args.regs < 1:
        ap.error("--regs must be at least 1")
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

    print_tokens(tokens)
    print_stream(tokens)
    print_symbol_table(tokens)

    if args.show_fa:
        print_fa_trace(tokens)
        print_fas()

    if args.show_comments:
        print("\nComments (ignored by the scanner):")
        for c in lexer.comments or []:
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

    ids = identifier_ids(tokens)  # name -> id
    names = {i: n for n, i in ids.items()}  # id -> name

    # ---- Phase 2 ----------------------------------------------------------- #
    parser = Parser(tokens, (lexer.line, lexer.col), ids)
    try:
        root = parser.parse()
    except ParseError as e:
        phase_header("PHASE 2: SYNTAX TREE")
        print(f"Syntax error at line {e.line}, col {e.col}: {e.message}")
        return 1

    print_syntax_tree(root)

    # ---- Phase 3: semantic analysis ---------------------------------------- #
    phase_header("PHASE 3: SEMANTIC ANALYSIS")
    provided_ids = {ids[n]: v for n, v in provided.items() if n in ids}
    analyzer = SemanticAnalyzer(root, provided_ids, ConsoleAsker(names), names)
    sem = analyzer.analyze()
    unused = [n for n in provided if n not in ids or ids[n] not in analyzer.inputs]
    if unused and not sem.errors:
        print(f"(note: --vars gave values for {', '.join(unused)}, which are not input variables)")
    print_semantic(sem, names)
    if sem.errors:
        print("\nCompilation stopped because of the semantic errors above.")
        return 1
    is_float = sem.prog_type == "float"

    # ---- Phase 4: intermediate code ---------------------------------------- #
    phase_header("PHASE 4: INTERMEDIATE CODE (three-address code)")
    gen = TACGenerator(sem.root, sem.symbols)
    tac = gen.generate()
    print_code(tac)
    print(f"\n{len(tac)} instructions, {len(gen.temps)} temporaries")

    # ---- Phase 5: optimizer ------------------------------------------------ #
    phase_header("PHASE 5: CODE OPTIMIZER")
    opt = Optimizer(tac, gen.temps, is_float)
    optimized = opt.run()
    print("Optimizations applied:")
    if opt.log:
        for n, line in enumerate(opt.log, 1):
            print(f"  {n:>2}. {line}")
    else:
        print("  (none - the code is already optimal)")
    print("\nOptimized code:")
    print_code(optimized)
    print(f"\n{len(tac)} -> {len(optimized)} instructions")
    if is_float:
        print("(no inttofloat in the optimized code: int literals are folded to floats, "
              "int variables are converted when loaded)")

    # ---- Phase 6: code generator ------------------------------------------- #
    phase_header("PHASE 6: CODE GENERATOR (assembly)")
    cg = CodeGenerator(optimized, gen.temps, is_float, args.regs)
    asm = cg.generate()
    print_asm(asm, args.regs, is_float, cg.spilled)

    # ---- sanity check ------------------------------------------------------ #
    if not args.no_run:
        run_check(sem, tac, optimized, asm, is_float)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))