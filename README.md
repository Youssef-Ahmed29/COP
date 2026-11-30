# Tiny Compiler

An educational compiler for a deliberately small language, with a desktop GUI that shows the result of every compiler phase.

A program is a list of assignment statements. The right-hand sides are arithmetic expressions over integers, floats, variables, the operators `+ - * /` and parentheses.

> **Course:** Concepts of Programming Languages (CSC 422), Fall 2026
> **University:** Future University in Egypt, Faculty of Computers and Information Technology
> **Students:** Youssef Ahmed (20230172), Mohmed Sherif Ibrahim (20233901)
> **Supervisor:** Assoc. Prof. Osama Fathy
> **Teaching assistant:** Ola Mahmoud Mohamed

---

## Contents

- [Project files](#project-files)
- [Requirements](#requirements)
- [Running](#running)
- [The source language](#the-source-language)
- [Phases of `lexer.py`](#phases-of-lexerpy)
- [`hybrid.py` – direct execution](#hybridpy--direct-execution)
- [The GUI](#the-gui)
- [Worked examples](#worked-examples)
- [Error messages](#error-messages)
- [Limitations and future work](#limitations-and-future-work)

---

## Project files

| File | Role |
|---|---|
| `lexer.py` | Full compiler, phases 1–6 (scanner to code generator) plus an execution check. Command-line program. |
| `hybrid.py` | Phases 1–4: same front end, but the semantic tree is evaluated directly instead of generating code. Command-line program. |
| `GUI.py` | PyQt5 application with one tab per engine. It contains no compiler logic and only imports the two engines. |

```
lexer.py   : 1 Lexical analyzer → 2 Syntax tree → 3 Semantic analysis → 4 Three-address code → 5 Optimizer → 6 Code generator
             (followed by an execution check of the TAC, the optimized TAC and the assembly)

hybrid.py  : 1 Lexical analyzer → 2 Syntax tree → 3 Semantic analysis → 4 Direct execution
             (no intermediate code is generated)
```

`lexer.py` runs the program as three-address code, as optimized code and as assembly, and compares the three results. `hybrid.py` shows what each statement computes and how every variable changes.

`hybrid.py` does not import `lexer.py`. It holds its own copy of the scanner, parser and semantic analyzer, so each file runs on its own. Only `GUI.py` imports the others.

## Requirements

- **Python 3.10 or newer** (the sources use annotations such as `Token | None`).
- **Command-line engines:** standard library only.
- **GUI:** PyQt5 (`pip install PyQt5`). `GUI.py` and `lexer.py` must be in the same folder. `hybrid.py` is optional: without it, the Hybrid tab shows a message instead.

## Running

```bash
python lexer.py "y=x*2.0+z*3.0*r"            # source as an argument
python lexer.py -f program.txt               # source from a file
python lexer.py --vars x=2,z=3,r=1 "..."     # values for the input variables
python lexer.py --regs 4 "..."               # registers for temporaries (default 6)
python lexer.py --no-run "..."               # skip the execution check
python lexer.py --show-comments "..."        # list the skipped comments
python lexer.py --show-fa "..."              # print every finite automaton and each token's path
python hybrid.py --vars x=2,z=3,r=1 "..."    # same options, except --regs and --no-run
python GUI.py                                # desktop application
```

| Option | Meaning |
|---|---|
| `source ...` | Source text. With no source and no `-f`, the program prompts for it. |
| `-f`, `--file` | Read the source from a UTF-8 file. |
| `--vars x=5,y=2.5` | Values for input variables (comma, semicolon or space separated). Names that are not input variables are reported and ignored. If a value is missing, the program asks for it. |
| `--regs N` | Registers for temporaries, at least 1. Two more registers are used as scratch registers (`lexer.py` only). |
| `--no-run` | Skip the execution check (`lexer.py` only). |
| `--show-comments` | Print the comments skipped by the scanner. |
| `--show-fa` | Print every finite automaton and the path each token took through its automaton (`lexer.py` only). |

The exit status is `0` on success and `1` after a lexical, syntax or semantic error (and after a run-time error in `hybrid.py`).

---

## The source language

A program is one or more assignment statements separated by semicolons. A trailing semicolon is accepted. Both `=` and `:=` are valid assignment operators.

### Token classes

| Class | Lexemes | Token type |
|---|---|---|
| Reserved words | `if` `then` `else` `end` `repeat` `until` `read` `write` | `IF`, `THEN`, `ELSE`, `END`, `REPEAT`, `UNTIL`, `READ`, `WRITE` |
| Special symbols | `+` `-` `*` `/` `=` `<` `(` `)` `;` | `PLUS`, `MINUS`, `MULT`, `DIV`, `EQUAL`, `LESSTHAN`, `LPAREN`, `RPAREN`, `SEMICOLON` |
| Assignment | `:=` | `ASSIGN` |
| Integer | `digit+` | `INT_NUM` |
| Float | `digit+ . digit+` | `FLOAT_NUM` |
| Identifier | `letter (letter \| digit \| _)*` | shown as `id1`, `id2`, … (lexer) or `V1`, `V2`, … (hybrid) |
| Line comment | `%%` … end of line | skipped, kept in `Lexer.comments` |
| Block comment | `{` … `}` (no nesting, may span lines) | skipped, kept in `Lexer.comments` |

- Identifiers are numbered in order of first appearance: `y=x*2.0+z*3.0*r` gives `y→id1`, `x→id2`, `z→id3`, `r→id4`.
- Reserved words and `<` are recognized by the scanner only. Using them as statements is a syntax error.
- A single `%` is illegal; line comments start with `%%`.
- There is no unary minus: `x = -5` is a syntax error. Negative numbers are accepted as input values.

### Grammar

```
program     -> assign-stmt { ; assign-stmt }
assign-stmt -> identifier ( := | = ) exp
exp         -> term { ( + | - ) term }
term        -> factor { ( * | / ) factor }
factor      -> ( exp ) | number | identifier
```

The parser is a hand-written recursive-descent parser with one method per non-terminal. `*` and `/` bind tighter than `+` and `-`, and all operators are left-associative. Parentheses only control grouping and do not appear in the tree: `a = 2 + 3 * 4` gives 14, while `a = (2 + 3) * 4` gives 20.

### Semantic rules

- **Input variables.** A variable read before it is assigned is an input variable. Its value is requested from the user (prompt, `--vars` or the GUI), and its type comes from the text typed: `5` is int, `2.5` is float.
- **One float makes everything float.** If any float literal or float input exists, the whole program is float, and every int literal and int input is converted. The semantic tree shows each conversion as `float → inttofloat → int`.
- **Integer division** truncates toward zero in an int program (`-7 / 2 = -3`) and is true division in a float program.
- **Division by zero** is a run-time error, not a compile-time error.

---

## Phases of `lexer.py`

### Phase 1 – Lexical analyzer (finite automata)

Every token class has its own finite automaton (FA). At each position the scanner runs all of them and keeps the **longest** accepted lexeme. When two automata accept the same length, the one listed first wins, so reserved words come before identifiers. White space and comments are accepted by their own automata and then dropped.

Every automaton has start state `1`, and its final states are drawn as double circles. Every missing transition goes to the `error` state, which loops on `all` (any character). Labels on arrows: `~x` means "any character except x", `all` means "any character".

| Token | Automaton |
|---|---|
| reserved words, `:=`, `+ - * / = < ;` | a chain `1 -c1-> 2 -c2-> … -> n` |
| identifier | `1 -letter-> 2`, `2 -letter\|digit\|_-> 2` |
| integer | `1 -digit-> 2`, `2 -digit-> 2` |
| float | `1 -digit-> 2`, `2 -digit-> 2`, `2 -.-> 3`, `3 -digit-> 4`, `4 -digit-> 4` |
| parentheses | `1 -(-> 2` (LPAREN), `2 -)-> 3` (RPAREN) |
| `%%` comment | `1 -%-> 2 -%-> 3`, state 3 loops on every character except `\n` |
| `{ }` comment | `1 -{-> 2`, state 2 loops on `~}`, `2 -}-> 3` |

**The parentheses automaton.** One automaton recognizes both brackets. Each bracket is still its own token, and the scanner keeps the automaton "open" between them: a `(` takes it from state 1 to state 2, and the matching `)` continues from state 2 to state 3. Nested parentheses therefore work (`((a + b) * c)`), and a `)` with no open `(` is a lexical error.

The scanner reports lexical errors in a list instead of raising them, so all of them are shown together. Malformed numbers are reported as a whole: `2.` is a malformed number and `3abc` a malformed token, instead of being split into unrelated tokens.

`--show-fa` (and the **Automata** tab in the GUI) shows, for every token, which automaton accepted it and the path it took:

```
LEXEME        ACCEPTED BY             PATH
y             identifier              1 -y-> 2
=             symbol '='              1 -=-> 2
2.0           float number            1 -2-> 2 -.-> 3 -0-> 4
```

### Phase 2 – Parser and syntax tree

`Parser.parse()` returns the root `Node` (label, children, line, col and two flags set later by Phase 3: `is_input` and `conv`) and raises `ParseError` on the first syntax error. An assignment is an `=` node with children `[identifier, expression]`, operators have `[left, right]`, and several statements are joined under a `;` node.

```
        =
      /   \
    id1     +
          /   \
        *       *
       / \     / \
    id2  2.0  *   id4
             / \
          id3   3.0
```

### Phase 3 – Semantic analysis

`SemanticAnalyzer` works on a copy of the tree. It:

1. walks the statements in order and marks every variable read before being assigned as an input,
2. collects a value for each input (provided, asked, or error) and validates it,
3. looks for float literals and float inputs,
4. if any exists, marks the program as float and every int leaf for conversion.

The result (`SemanticResult`) holds the annotated tree, the program type, the symbol table, the entered and converted input values, and the semantic errors. For `x=2, z=3, r=1`:

```
Float check:
  float found: literal 2.0 (line 1, col 5)
  float found: literal 3.0 (line 1, col 11)
  -> at least one float exists, so the WHOLE program is float

Symbol table (program type: float):
  ID      NAME      ROLE                TYPE
  id1     y         assigned            float
  id2     x         input               int -> float
  id3     z         input               int -> float
  id4     r         input               int -> float
```

### Phase 4 – Intermediate code (three-address code)

`TACGenerator` walks the typed tree in post-order and emits instructions with at most one operation each. Temporaries are named `temp1`, `temp2`, …; a converted leaf first gets an `inttofloat` instruction, and each assignment ends with a copy into the target variable.

```
1  temp1 = inttofloat(id2)      5  temp5 = inttofloat(id4)
2  temp2 = temp1 * 2.0          6  temp6 = temp4 * temp5
3  temp3 = inttofloat(id3)      7  temp7 = temp2 + temp6
4  temp4 = temp3 * 3.0          8  id1 = temp7
```

### Phase 5 – Code optimizer

The optimizer repeats its passes until the code stops changing (at most 30 rounds) and logs every change. Variables are never deleted, only temporaries.

| Pass | What it does |
|---|---|
| Propagation | Constant and copy propagation; invalidated when a name is redefined. |
| Constant folding | `3.0 * 4.0` → `12.0`. Division by zero is left for run time. |
| Algebraic identities | `x+0`, `0+x`, `x-0`, `x*1`, `1*x`, `x/1` → `x`; `x*0`, `0*x` → `0`. |
| Strength reduction | `x*2` or `2*x` → `x+x`. |
| Implicit conversion | `inttofloat(60)` → `60.0`; `inttofloat(id3)` → `id3` (LDF converts on load). The optimized code never contains `inttofloat`. |
| Common sub-expressions | Reuses identical pure instructions; `a+b` equals `b+a`. |
| Coalescing | `t = a op b ; x = t` → `x = a op b` when `t` is used once. |
| Dead code | Removes self-copies and unused temporaries. |

For the project example the code shrinks from 8 to 4 instructions:

```
1  temp2 = id2 + id2
2  temp4 = id3 * 3.0
3  temp6 = temp4 * id4
4  id1 = temp2 + temp6
```

### Phase 6 – Code generator

The target is a small register machine. Temporaries are assigned to registers `R1…Rn` (default 6). The next two registers are scratch registers, used to load variables and to hold results that go straight to memory. Constants are immediate operands (`#3.0`); variables and spilled temporaries live in memory. A register is freed after the last use of its temporary. When none is free, the temporary is **spilled** to memory.

| Instruction | Float form | Meaning |
|---|---|---|
| `LD R, src` | `LDF` | Load a variable or immediate into a register (`LDF` also converts an int to float). |
| `STR dst, src` | `STRF` | Store a register or immediate into a variable or spilled temporary. |
| `ADD`, `SUB`, `MUL`, `DIV` | `ADDF`, `SUBF`, `MULF`, `DIVF` | Arithmetic on registers, variables or immediates. |
| `HALT` | `HALT` | End of program. |

There is no `inttofloat` and no move instruction: an int literal is converted by the compiler, an int variable by `LDF`, and a register copy is written `ADDF Rd, Rs, #0.0`.

```
LDF   R7, id2          LDF   R7, id3          LDF   R8, id4
ADDF  R1, R7, R7       MULF  R2, R7, #3.0     MULF  R2, R2, R8
ADDF  R7, R1, R2       STRF  id1, R7          HALT
```

### Execution check

`run_tac` and `run_asm` interpret the three-address code and the assembly. `run_check` executes the intermediate code, the optimized code and the assembly with the input values and compares the final value of every variable:

```
Final values:   id1 = 13.0, id2 = 2, id3 = 3, id4 = 1
Check OK: intermediate code, optimized code and assembly give the same result.
```

The check is a consistency test for the executed example, not a proof of correctness for every program. `main()` stops at the first failing phase: lexical errors skip the parser, a syntax error stops before Phase 3, and semantic errors stop before Phase 4.

---

## `hybrid.py` – direct execution

`hybrid.py` has the same scanner, parser and semantic analyzer as `lexer.py`. Everything after Phase 3 is different. Identifiers are named `V1`, `V2`, … and both `=` and `:=` are shown as "is". `direct_execute` replaces phases 4–6: it evaluates the semantic tree statement by statement with the real values and records, for each statement, the operations performed, the result and a snapshot of all variables. The history of every variable is kept, and a division by zero stops execution at the failing statement.

Source `a := 2; a := a * 3; a := a + 4; b := a / 5`:

```
Step 1: V1 is 2            -> V1 = 2
Step 2: V1 is V1 * 3       6 = 2 * 3     -> V1 = 6
Step 3: V1 is V1 + 4       10 = 6 + 4    -> V1 = 10
Step 4: V2 is V1 / 5       2 = 10 / 5    -> V2 = 2

ID    NAME   TYPE   VALUE   HISTORY
V1    a      int    10      2 -> 6 -> 10
V2    b      int    2       2
```

| Aspect | `lexer.py` | `hybrid.py` |
|---|---|---|
| Identifier labels | `id1`, `id2`, … | `V1`, `V2`, … |
| Assignment display | `=` or `:=` | "is" |
| Back end | TAC, optimizer, assembly, interpreters | Direct evaluation of the semantic tree |
| Intermediate code | Generated and optimized | Not generated |
| Execution output | Comparison of three results | Steps, operations and variable history |
| Register allocation | Yes (configurable, with spilling) | No |

---

## The GUI

`GUI.py` is a PyQt5 application with a **Lexer** tab (phases 1–6) and a **Hybrid** tab (phases 1–4). Each tab has the source and input values on the left and the results of every phase on the right. `Ctrl+Enter` re-runs the analysis.

### Features

- **Live analysis:** re-analysis 300 ms after the last keystroke (can be switched off).
- **Input values:** a box is created for each input variable. An empty box has an amber border, an invalid number a red one; phases 3 onward wait until all boxes are valid.
- **Source highlighting:** errors are underlined in red; clicking a row in a results table highlights the matching source text in green.
- **Tree drawing:** syntax and semantic trees are drawn graphically with colour-coded nodes; the syntax tree also has a plain-text view.
- **Automata diagrams:** every finite automaton is drawn as a state diagram. Clicking a token highlights the path it took in green.
- **Registers box** (Assembly tab): 1 to 12 registers, so spilling can be demonstrated.
- **Examples and files:** nine quick-example buttons per tab; **Open file…** (`.txt`, `.src`, `.tiny`) and **Save results…** (the same report the command line prints).
- **Robustness:** back-end exceptions are caught, so the window does not crash on unusual input.

### Result tabs

| Lexer tab | Hybrid tab |
|---|---|
| Tokens, **Automata**, Stream, Symbols, Comments | Tokens, Stream, Symbols, Comments |
| Errors (lexical, syntax, semantic) | Errors (lexical, syntax, semantic) |
| Syntax Tree (Diagram / Text) | Syntax Tree (Diagram / Text) |
| Semantic (Summary / Variables / Semantic tree) | Semantic (Summary / Variables / Semantic tree) |
| Intermediate (three-address code) | Execution (statements, tree with real values, history) |
| Optimizer (before / after, change log) | – |
| Assembly (listing, registers box) | – |
| Run (execution check) | – |

### Structure

`ResultsPanel` and `CompilerPage` implement everything the two tabs share (phases 1–3, layout, highlighting) and call small overridable hooks for what differs: identifier naming, assignment display and the last phase. `LexerPage` and `HybridPage` bind an engine module to these classes. `TreeDiagram` draws the trees and `FADiagram` draws the automata, both with `QPainter`.

`CompilerPage.analyze()` scans, parses, runs the semantic analyzer with the remembered input values, calls the engine back end only when there are no errors, and then updates the tables, highlights and status bar.

---

## Worked examples

### Project example

Source `y=x*2.0+z*3.0*r` with `x=2, z=3, r=1`: 11 tokens, program type float, result `y = 13.0`.

| # | Lexeme | Token type | Line:Col | | # | Lexeme | Token type | Line:Col |
|---|---|---|---|---|---|---|---|---|
| 1 | `y` | id1 | 1:1 | | 7 | `z` | id3 | 1:9 |
| 2 | `=` | EQUAL | 1:2 | | 8 | `*` | MULT | 1:10 |
| 3 | `x` | id2 | 1:3 | | 9 | `3.0` | FLOAT_NUM | 1:11 |
| 4 | `*` | MULT | 1:4 | | 10 | `*` | MULT | 1:14 |
| 5 | `2.0` | FLOAT_NUM | 1:5 | | 11 | `r` | id4 | 1:15 |
| 6 | `+` | PLUS | 1:8 | | | | | |

Optimization log (8 → 4 instructions):

```
 1. implicit    temp1 = inttofloat(id2)   =>   temp1 = id2
 2. propagate   temp2 = temp1 * 2.0       =>   temp2 = id2 * 2.0
 3. strength    temp2 = id2 * 2.0         =>   temp2 = id2 + id2
 4. implicit    temp3 = inttofloat(id3)   =>   temp3 = id3
 5. propagate   temp4 = temp3 * 3.0       =>   temp4 = id3 * 3.0
 6. implicit    temp5 = inttofloat(id4)   =>   temp5 = id4
 7. propagate   temp6 = temp4 * temp5     =>   temp6 = temp4 * id4
 8. coalesce    temp7 = temp2 + temp6 ; id1 = temp7   =>   id1 = temp2 + temp6
 9–11. dead code: temp1, temp3 and temp5 removed
```

### Optimizer demonstration

This program exercises constant folding, repeated expressions, multiplication by two and algebraic identities (`x` is `id3` and is given the value 2). The instruction count falls from 20 to 5.

```
a := 2 + 3 * 4;
b := x*2.0 + x*2.0;
c := x*2.0;
d := a * 1 + 0
```

```
Optimized code:              Assembly:
1  id1 = 14.0                STRF  id1, #14.0
2  temp7 = id3 + id3         LDF   R7, id3
3  id2 = temp7 + temp7       ADDF  R1, R7, R7
4  id4 = temp7               ADDF  R7, R1, R1
5  id5 = 14.0                STRF  id2, R7
                             STRF  id4, R1
                             STRF  id5, #14.0
                             HALT
```

Constants are folded (`a` and `d` become `14.0`), `x*2.0` becomes `x+x`, the repeated expressions are merged, and `inttofloat` disappears.

### Register spilling

With one register (`--regs 1`) and `y = (a+b)*(c+d)` the generator spills `temp2` to memory:

```
LD   R2, id2
LD   R3, id3
ADD  R1, R2, R3
LD   R2, id4
LD   R3, id5
ADD  R2, R2, R3
STR  temp2, R2    ; spilled
LD   R3, temp2
MUL  R2, R1, R3
STR  id1, R2
HALT
```

---

## Error messages

Errors are reported by phase. Lexical errors carry line, column and length (the GUI underlines them). The parser reports only the first syntax error, semantic errors prevent code generation, and run-time errors are reported by the interpreter.

| Phase | Message | Cause |
|---|---|---|
| Lexical | `Illegal character '%' (a comment must start with '%%')` | single `%` |
| Lexical | `Unterminated comment: missing '}'` | `{` without `}` |
| Lexical | `Unexpected '}' with no matching '{'` | stray `}` |
| Lexical | `Unexpected ')' with no matching '('` | `)` with no open `(` |
| Lexical | `Illegal character ':' (did you mean ':=' ?)` | `:` not followed by `=` |
| Lexical | `Malformed number '2.' (digit expected after '.')` | dot without digit |
| Lexical | `Malformed token '3abc' (identifiers cannot start with a digit)` | digits glued to letters |
| Lexical | `Illegal character '@'` | any other character |
| Syntax | `Expected ':=' or '=' after 'x' but found …` | identifier not followed by assignment |
| Syntax | `Expected a number, an identifier or '(' but found '*'` | missing operand |
| Syntax | `Expected ')' but found …` | missing closing parenthesis |
| Syntax | `Unexpected 'y' (missing ';' between statements?)` | missing semicolon |
| Syntax | `'if' is not supported: only arithmetic assignments are allowed` | reserved word as statement |
| Semantic | `No value was given for id2 (x)` | input without value (GUI: "Waiting for input values") |
| Semantic | `Invalid value 'abc' for id2 (x): expected an integer or float` | value is not `digits[.digits]` |
| Run time | `division by zero (10 / 0)` | `lexer.py`: execution check; `hybrid.py`: failing step |

Examples:

```
a = 3abc + 2. @ b : c
  Line 1, col 5:  Malformed token '3abc' (identifiers cannot start with a digit)
  Line 1, col 12: Malformed number '2.' (digit expected after '.')
  Line 1, col 15: Illegal character '@'
  Line 1, col 19: Illegal character ':' (did you mean ':=' ?)

x = 2 + * 3
  Syntax error at line 1, col 9: Expected a number, an identifier or '(' but found '*'

a := 10; b := a / (a - 10)          (hybrid.py)
  Run-time error: statement 2 (V2 is V1 / (V1 - 10)): division by zero (10 / 0)
```

---

## Limitations and future work

**Limitations**

- The language contains only assignments and arithmetic. `if`, `then`, `else`, `end`, `repeat`, `until`, `read`, `write` and `<` are scanned but not parsed.
- No unary minus; identifiers and numbers are ASCII only; one syntax error is reported per run.
- Register spilling is simple: a spilled temporary is never moved back into a register.
- About 800 lines of `hybrid.py` duplicate `lexer.py` (scanner, parser, semantic analyzer), so a fix must be applied in both.

**Future work**

- Move the shared front end into one module imported by both engines.
- Add automated tests for tokenization, precedence, type conversion, optimizer passes, spilling and run-time errors.
- Add parser error recovery, unary minus and the control-flow statements with explicit grammar and semantic rules.
- Improve register allocation with spill-cost decisions and register reuse.

## Conclusion

Tiny Compiler makes the path from source text to execution observable. `lexer.py` shows a conventional compiler back end with intermediate code, optimization, assembly generation and cross-checking; `hybrid.py` explains how expressions are evaluated and how values change; `GUI.py` brings both together for exploration and demonstration. Its main limits are the intentionally small language and the duplicated front end.
