"""Runs the Structured Text of plc/ without TwinCAT.

A small interpreter for the tests. It knows just what these files use and is strict:
unknown names, wrong types, missing parameters and indices out of range are errors.
It does not replace the compiler of TwinCAT.
"""

from __future__ import annotations

import contextlib
import math
import re
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from xml.etree import ElementTree


class StError(Exception):
    pass


# ---------------------------------------------------------------------- types


class Type:
    """Data type, also the base of all others."""

    def __init__(self, name: str, value: Any = None):
        self.name, self.value = name, value

    def new(self) -> Any:
        return self.value

    def takes(self, other: Type, const: Any = None) -> bool:
        """An expression of the other type fits without a conversion function."""
        return other is self

    def convert(self, value: Any) -> Any:
        return value


class Number(Type):
    def __init__(self, name: str, low: float = -math.inf, high: float = math.inf):
        self.real = math.isinf(low)
        super().__init__(name, 0.0 if self.real else 0)
        self.low, self.high = low, high

    def takes(self, other: Type, const: Any = None) -> bool:
        if isinstance(other, Enum):
            other = other.base
        if not isinstance(other, Number):
            return False
        if self.real or other.real:
            return self.real
        if const is not None:
            return self.low <= const <= self.high
        return self.low <= other.low and other.high <= self.high

    def convert(self, value: Any) -> Any:
        if self.real:
            return float(value)
        return (value - self.low) % (self.high - self.low + 1) + self.low  # overflow as in the PLC


class String(Type):
    def __init__(self, size: int):
        super().__init__(f"STRING({size})", "")
        self.size = size

    def takes(self, other: Type, const: Any = None) -> bool:
        return isinstance(other, String) and (const is None or len(const) <= self.size)

    def convert(self, value: str) -> str:
        return value[: self.size]


class Enum(Type):
    def __init__(self, name: str, base: Number, values: dict[str, int]):
        super().__init__(name, next(iter(values.values())))
        self.base, self.values = base, values


class Array(Type):
    def __init__(self, low: int, high: int, item: Type):
        super().__init__(f"ARRAY[{low}..{high}] OF {item.name}")
        self.low, self.high, self.item = low, high, item

    def new(self) -> list:
        return [self.item.new() for _ in range(self.high - self.low + 1)]

    def takes(self, other: Type, const: Any = None) -> bool:
        return self.name == other.name


class Record(dict):
    """Value of a structure, of an instance or of a list of variables."""


@dataclass
class Var:
    name: str
    type: Type
    section: str = "VAR"
    initial: Any = None  # value, None = the one of the type
    const: Any = None  # value of a constant
    used: bool = False

    def new(self) -> Any:
        return self.type.new() if self.initial is None else copy(self.initial)


class Struct(Type):
    def __init__(self, name: str, fields: dict[str, Var]):
        super().__init__(name)
        self.vars = fields

    def new(self) -> Record:
        return Record({n: v.new() for n, v in self.vars.items()})


def copy(value: Any) -> Any:
    if isinstance(value, dict):
        return Record({k: copy(v) for k, v in value.items()})
    return [copy(v) for v in value] if isinstance(value, list) else value


def store(place: tuple[Any, Any], type_: Type, value: Any) -> None:
    """Assign a value. Structures and arrays are copied into the existing ones."""
    owner, key = place
    old = owner[key]
    if isinstance(old, dict):
        for k in old:
            store((old, k), ANY, value[k])
    elif isinstance(old, list):
        for k, v in enumerate(value):
            store((old, k), ANY, v)
    else:
        owner[key] = type_.convert(value)


ANY = Type("ANY")
BOOL, TIME = Type("BOOL", False), Type("TIME", 0.0)
LREAL = Number("LREAL")
DINT, UDINT = Number("DINT", -(2**31), 2**31 - 1), Number("UDINT", 0, 2**32 - 1)
INTEGERS = [
    Number("USINT", 0, 255),
    Number("INT", -32768, 32767),
    Number("UINT", 0, 65535),
    DINT,
    UDINT,
]
BASIC: dict[str, Type] = {t.name: t for t in (BOOL, TIME, LREAL, *INTEGERS)}

# ---------------------------------------------------------------------- text

TOKEN = re.compile(
    r"""(?P<skip>\s+|//[^\n]*|\(\*.*?\*\)|\{[^}]*\})
    |(?P<time>T\#\d+(?:MS|S))
    |(?P<real>\d+\.\d+(?:[eE][+-]?\d+)?)
    |(?P<int>\d+)
    |(?P<string>'[^'\n]*')
    |(?P<name>[A-Za-z_]\w*)
    |(?P<op>:=|=>|<=|>=|<>|\.\.|[-+*/=<>()\[\],;:.])""",
    re.X | re.S,
)
KEYWORDS = set(
    """AND ARRAY BY CASE CONSTANT DO ELSE ELSIF END_CASE END_FOR END_FUNCTION_BLOCK END_IF END_STRUCT END_TYPE
    END_VAR END_WHILE EXIT FALSE FOR FUNCTION FUNCTION_BLOCK IF METHOD MOD NOT OF OR PROGRAM RETURN STRING
    STRUCT THEN TO TRUE TYPE VAR VAR_GLOBAL VAR_INPUT VAR_IN_OUT VAR_OUTPUT WHILE XOR""".split()
)


@dataclass
class Token:
    kind: str
    text: str
    line: int


def tokens(text: str, where: str) -> list[Token]:
    result, at, line = [], 0, 1
    while at < len(text):
        m = TOKEN.match(text, at)
        if m is None:
            raise StError(f"{where}, line {line}: unexpected {text[at]!r}")
        if m.lastgroup != "skip":
            kind = "key" if m.group() in KEYWORDS else m.lastgroup
            result.append(Token(kind, m.group(), line))
        line += m.group().count("\n")
        at = m.end()
    return result


# ---------------------------------------------------------------------- blocks


@dataclass(slots=True)
class Frame:
    """Variables while a block runs: those of the instance and those of the function or method."""

    this: Record
    local: Record


Code = Callable[[Frame], Any]


@dataclass
class Expr:
    type: Type
    get: Code
    place: Callable[[Frame], tuple[Any, Any]] | None = None  # owner and key of a variable
    const: Any = None  # value that is known before the program runs


@dataclass
class Routine:
    """Declaration and code of a function, a method, an action or the body of a block."""

    name: str
    code: str
    result: Type | None = None
    vars: dict[str, Var] = field(default_factory=dict)
    run: Code | None = None


class Block(Struct):
    """Function block or program."""

    def __init__(self, name: str, variables: dict[str, Var], body: Routine | Callable):
        super().__init__(name, variables)
        self.body = body
        self.actions: dict[str, Routine] = {}
        self.methods: dict[str, Routine] = {}


class Return(Exception):
    pass


class Plc:
    """All files of a PLC project."""

    def __init__(self, *folders: Path):
        self.time = 0.0  # seconds, for the timers
        self.types: dict[str, Type] = dict(BASIC)
        self.functions: dict[str, Routine] = {}
        self.records: dict[str, tuple[Struct, Record]] = {}  # variable lists and programs
        self._sources: dict[str, ElementTree.Element] = {}
        self._busy: set[str] = set()
        for name, (declaration, body) in TIMERS.items():
            self.native(name, declaration, body)
        for folder in folders:
            for path in sorted(folder.glob("*.Tc*")):
                element = ElementTree.parse(path).getroot()[0]
                if element.get("Name") != path.stem:
                    raise StError(f"{path.name} contains {element.get('Name')}")
                self._sources[path.stem] = element

    def native(self, name: str, declaration: str, body: Callable[[Plc, Record], None] | None = None) -> None:
        """Structure or function block of a library. body: what the block does, in Python."""
        variables = Parser(self, declaration, name, Scope(self, {}, {})).variables()
        self.types[name] = Block(name, variables, body) if body else Struct(name, variables)

    def compile(self) -> list[str]:
        """Translate everything, also what is never called. Returns the unused variables."""
        for name in self._sources:
            self.find(name)
        blocks = [t for t in self.types.values() if isinstance(t, Block)]
        blocks += [t for t, _ in self.records.values() if isinstance(t, Block)]
        unused = []
        for b in blocks:
            if isinstance(b.body, Routine):
                for r in (b.body, *b.actions.values(), *b.methods.values()):
                    self.code(r, b)
                    unused += [f"{b.name}.{r.name}.{v.name}" for v in r.vars.values() if not v.used]
                unused += [f"{b.name}.{v.name}" for v in b.vars.values() if not v.used and v.section == "VAR"]
        for f in self.functions.values():
            self.code(f, None)
            unused += [f"{f.name}.{v.name}" for v in f.vars.values() if not v.used]
        return unused

    def run(self, program: str) -> None:
        """One cycle."""
        self.find(program)
        block, record = self.records[program]
        assert isinstance(block, Block)
        self.call(block.body, block, record, Record())

    def variables(self, name: str) -> Record:
        """Variables of a program or a variable list."""
        self.find(name)
        return self.records[name][1]

    def function(self, name: str, *values: Any) -> Any:
        """Call a function from Python."""
        self.find(name)
        f = self.functions[name]
        local = Record({n: v.new() for n, v in f.vars.items()})
        inputs = [v.name for v in f.vars.values() if v.section == "VAR_INPUT"]
        local.update(zip(inputs, values, strict=True))
        local[name] = f.result.new()
        self.call(f, None, Record(), local)
        return local[name]

    # ------------------------------------------------ translation

    def find(self, name: str) -> bool:
        """Read the file with this name if that has not happened yet."""
        if name in self.types or name in self.functions or name in self.records:
            return True
        if name not in self._sources:
            return False
        if name in self._busy:
            raise StError(f"{name} contains itself")
        self._busy.add(name)
        source = self._sources[name]
        declaration = source.findtext("Declaration", "")
        parser = Parser(self, declaration, name, Scope(self, {}, {}))
        if source.tag == "GVL":
            variables = Struct(name, parser.variables())
            self.records[name] = variables, variables.new()
        elif source.tag == "DUT":
            self.types[name] = parser.type_declaration(name)
        else:
            self._pou(name, source, parser)
        return True

    def _pou(self, name: str, source: ElementTree.Element, parser: Parser) -> None:
        def code(e: ElementTree.Element) -> str:
            return e.findtext("Implementation/ST", "")

        kind, result = parser.head(name)
        if kind == "FUNCTION":
            f = self.functions[name] = Routine(name, code(source), result)
            f.vars = parser.variables()
            return
        block = Block(name, parser.variables(), Routine("", code(source)))
        for e in source.findall("Action"):
            block.actions[e.get("Name")] = Routine(e.get("Name"), code(e))
        for e in source.findall("Method"):
            method = e.get("Name")
            p = Parser(self, e.findtext("Declaration", ""), f"{name}.{method}", Scope(self, block.vars, {}))
            _, result = p.head(method)
            block.methods[method] = Routine(method, code(e), result, p.variables())
        if kind == "PROGRAM":
            self.records[name] = block, block.new()
        else:
            self.types[name] = block

    def code(self, r: Routine, block: Block | None) -> Code:
        if r.run is None:
            where = f"{block.name}.{r.name}" if block else r.name
            local = dict(r.vars)
            if r.result:
                local[r.name] = Var(r.name, r.result, used=True)
            scope = Scope(self, block.vars if block else {}, local, block)
            r.run = Parser(self, r.code, where, scope).program()
        return r.run

    def call(self, r: Routine | Callable, block: Block | None, this: Record, local: Record) -> None:
        if not isinstance(r, Routine):
            r(self, this)
            return
        with contextlib.suppress(Return):
            self.code(r, block)(Frame(this, local))


@dataclass
class Scope:
    """Which names are known at a place in the program."""

    plc: Plc
    this: dict[str, Var]
    local: dict[str, Var]
    block: Block | None = None

    def variable(self, name: str) -> Expr | None:
        for variables, local in ((self.local, True), (self.this, False)):
            if name not in variables:
                continue
            v = variables[name]
            v.used = True
            if v.const is not None:
                return Expr(v.type, lambda f, c=v.const: c, const=v.const)
            if local:
                return Expr(v.type, lambda f: f.local[name], lambda f: (f.local, name))
            return Expr(v.type, lambda f: f.this[name], lambda f: (f.this, name))
        return None


# ---------------------------------------------------------------------- parser


class Parser:
    """Translates text into Python functions, statement by statement."""

    def __init__(self, plc: Plc, text: str | list[Token], where: str, scope: Scope):
        self.plc, self.where, self.scope = plc, where, scope
        self.tokens = tokens(text, where) if isinstance(text, str) else text
        self.at = 0

    # ------------------------------------------------ tokens

    @property
    def token(self) -> Token:
        if self.at < len(self.tokens):
            return self.tokens[self.at]
        return Token("end", "end of the text", self.tokens[-1].line if self.tokens else 1)

    def fail(self, text: str) -> StError:
        return StError(f"{self.where}, line {self.token.line}: {text}")

    def sees(self, *texts: str) -> bool:
        return self.token.kind in ("key", "op") and self.token.text in texts

    def accept(self, *texts: str) -> str:
        if not self.sees(*texts):
            return ""
        self.at += 1
        return self.tokens[self.at - 1].text

    def expect(self, *texts: str) -> str:
        if not self.sees(*texts):
            raise self.fail(f"{' or '.join(texts)} expected, not {self.token.text!r}")
        return self.accept(*texts)

    def name(self) -> str:
        if self.token.kind != "name":
            raise self.fail(f"name expected, not {self.token.text!r}")
        self.at += 1
        return self.tokens[self.at - 1].text

    def _until(self, *texts: str) -> list[Token]:
        """The tokens up to one of these, which is not inside of brackets."""
        start, depth = self.at, 0
        while depth or not self.sees(*texts):
            depth += self.sees("(", "[") - self.sees(")", "]")
            if self.token.kind == "end":
                raise self.fail(f"{' or '.join(texts)} is missing")
            self.at += 1
        return self.tokens[start : self.at]

    def _part(self, part: list[Token]) -> Parser:
        return Parser(self.plc, part, self.where, self.scope)

    def _finish(self) -> None:
        if self.token.kind != "end":
            raise self.fail(f"unexpected {self.token.text!r}")

    # ------------------------------------------------ declarations

    def head(self, name: str) -> tuple[str, Type | None]:
        kind = self.expect("FUNCTION", "FUNCTION_BLOCK", "PROGRAM", "METHOD")
        if self.name() != name:
            raise self.fail(f"the file says {name}")
        return kind, self.type() if self.accept(":") else None

    def type_declaration(self, name: str) -> Type:
        self.expect("TYPE")
        if self.name() != name:
            raise self.fail(f"the file says {name}")
        self.expect(":")
        if self.accept("STRUCT"):
            result: Type = Struct(name, self._fields("END_STRUCT", "VAR", False))
        else:
            self.expect("(")
            values = {}
            while True:
                key = self.name()
                self.expect(":=")
                if key in values or int(self.token.text) in values.values():
                    raise self.fail(f"{key} appears twice")
                values[key] = int(self.token.text)
                self.at += 1
                if not self.accept(","):
                    break
            self.expect(")")
            result = Enum(name, self.type(), values)
            self.expect(";")
        self.expect("END_TYPE")
        self._finish()
        return result

    def variables(self) -> dict[str, Var]:
        """VAR ... END_VAR up to the end of the text."""
        start, result = self.at, {}
        for constants in (True, False):  # constants can be used before their declaration
            self.at = start
            while self.token.kind != "end":
                section = self.expect("VAR", "VAR_INPUT", "VAR_OUTPUT", "VAR_IN_OUT", "VAR_GLOBAL")
                if bool(self.accept("CONSTANT")) != constants:
                    self._until("END_VAR")
                    self.expect("END_VAR")
                    continue
                self._fields("END_VAR", section, constants, result)
        return result

    def _fields(
        self, end: str, section: str, constant: bool, result: dict[str, Var] | None = None
    ) -> dict[str, Var]:
        result = {} if result is None else result
        while not self.accept(end):
            name = self.name()
            if name in result:
                raise self.fail(f"{name} is declared twice")
            self.expect(":")
            kind = self._part(self._until(":=", ";"))
            v = Var(name, kind.type(), section)
            kind._finish()
            if self.accept(":="):
                value = self._part(self._until(";"))
                v.initial = value.initial(v.type)
                value._finish()
            elif constant:
                raise self.fail(f"the constant {name} has no value")
            v.const = v.initial if constant else None
            self.expect(";")
            result[name] = v
            # what follows may use it
            self.scope.local.setdefault(name, v)
        return result

    def type(self) -> Type:
        if self.accept("ARRAY"):
            self.expect("[")
            bounds = []
            while True:
                low = self._constant()
                self.expect("..")
                bounds.append((low, self._constant()))
                if not self.accept(","):
                    break
            self.expect("]")
            self.expect("OF")
            result = self.type()
            for low, high in reversed(bounds):
                result = Array(low, high, result)
            return result
        if self.accept("STRING"):
            self.expect("(")
            size = self._constant()
            self.expect(")")
            return String(size)
        name = self.name()
        if not self.plc.find(name) or name not in self.plc.types:
            raise self.fail(f"unknown type {name}")
        return self.plc.types[name]

    def _constant(self) -> int:
        e = self.sum()
        if not isinstance(e.const, int):
            raise self.fail("constant number expected")
        return e.const

    def initial(self, type_: Type) -> Any:
        if isinstance(type_, Array):
            size, item = 1, type_
            while isinstance(item, Array):
                size, item = size * (item.high - item.low + 1), item.item
            self.expect("[")
            values = [self.initial(item)]
            while self.accept(","):
                values.append(self.initial(item))
            self.expect("]")
            if len(values) != size:
                raise self.fail(f"{len(values)} values for {size} places")
            return _fill(type_, iter(values))
        if isinstance(type_, Struct):
            self.expect("(")
            result = type_.new()
            while True:
                name = self.name()
                if name not in type_.vars:
                    raise self.fail(f"{type_.name} has no {name}")
                self.expect(":=")
                result[name] = self.initial(type_.vars[name].type)
                if not self.accept(","):
                    break
            self.expect(")")
            return result
        e = self.expression()
        if e.const is None:
            raise self.fail("the initial value is not constant")
        self._fits(type_, e)
        return type_.convert(e.const)

    def _fits(self, type_: Type, e: Expr) -> None:
        if not type_.takes(e.type, e.const):
            raise self.fail(f"{e.type.name} does not fit to {type_.name}")

    # ------------------------------------------------ statements

    def program(self) -> Code:
        result = self.statements()
        self._finish()
        return result

    def statements(self, *ends: str) -> Code:
        steps = []
        while self.token.kind != "end" and not self.sees(*ends) and not (ends and self._label()):
            steps.append(self.statement())

        def run(f: Frame) -> None:
            for step in steps:
                step(f)

        return run

    def _label(self) -> bool:
        """The next branch of a CASE begins here."""
        follows = self.tokens[self.at + 1] if self.at + 1 < len(self.tokens) else self.token
        return self.token.kind == "int" and follows.text in (":", ",", "..")

    def statement(self) -> Code:
        blocks = {"IF": self._if, "CASE": self._case, "FOR": self._for, "WHILE": self._while}
        if word := self.accept(*blocks):
            result = blocks[word]()
            self.accept(";")  # TwinCAT needs none after END_IF and the like
            return result
        result = self._leave if self.accept("RETURN") else self._simple()
        self.expect(";")
        return result

    @staticmethod
    def _leave(f: Frame) -> None:
        raise Return

    def _simple(self) -> Code:
        """Assignment or call."""
        target = self._postfix()
        if not self.accept(":="):
            if target.place is not None or target.const is not None:
                raise self.fail("a statement does nothing")
            return target.get
        if target.place is None:
            raise self.fail("this cannot be changed")
        value = self.expression()
        self._fits(target.type, value)
        place, get, type_ = target.place, value.get, target.type
        return lambda f: store(place(f), type_, get(f))

    def _condition(self, end: str) -> Code:
        e = self.expression()
        self._fits(BOOL, e)
        self.expect(end)
        return e.get

    def _if(self) -> Code:
        branches = [(self._condition("THEN"), self.statements("ELSIF", "ELSE", "END_IF"))]
        while self.accept("ELSIF"):
            branches.append((self._condition("THEN"), self.statements("ELSIF", "ELSE", "END_IF")))
        other = self.statements("END_IF") if self.accept("ELSE") else None
        self.expect("END_IF")

        def run(f: Frame) -> None:
            for condition, body in branches:
                if condition(f):
                    return body(f)
            return other(f) if other else None

        return run

    def _case(self) -> Code:
        selector = self.expression()
        if not isinstance(selector.type, Number) or selector.type.real:
            raise self.fail("CASE needs a whole number")
        self.expect("OF")
        branches: dict[int, Code] = {}
        while self._label():
            values = [self._constant()]
            while self.accept(","):
                values.append(self._constant())
            self.expect(":")
            body = self.statements("ELSE", "END_CASE")
            for v in values:
                if v in branches:
                    raise self.fail(f"step {v} appears twice")
                branches[v] = body
        other = self.statements("END_CASE") if self.accept("ELSE") else None
        self.expect("END_CASE")

        def run(f: Frame) -> None:
            body = branches.get(selector.get(f), other)
            if body:
                body(f)

        return run

    def _while(self) -> Code:
        condition = self._condition("DO")
        body = self.statements("END_WHILE")
        self.expect("END_WHILE")

        def run(f: Frame) -> None:
            while condition(f):
                body(f)

        return run

    def _for(self) -> Code:
        variable = self.scope.variable(self.name())
        if variable is None or variable.place is None or not isinstance(variable.type, Number):
            raise self.fail("FOR needs a variable")
        self.expect(":=")
        first = self.expression()
        self.expect("TO")
        last = self.expression()
        self._fits(variable.type, first)
        self._fits(variable.type, last)
        self.expect("DO")
        body = self.statements("END_FOR")
        self.expect("END_FOR")

        def run(f: Frame) -> None:
            owner, key = variable.place(f)
            owner[key] = first.get(f)
            while owner[key] <= last.get(f):
                body(f)
                owner[key] += 1

        return run

    # ------------------------------------------------ expressions

    def expression(self) -> Expr:
        return self._logic(("OR",), self._xor)

    def _xor(self) -> Expr:
        return self._logic(("XOR",), self._and)

    def _and(self) -> Expr:
        return self._logic(("AND",), self._compare)

    def _logic(self, operators: tuple[str, ...], operand: Callable[[], Expr]) -> Expr:
        left = operand()
        while op := self.accept(*operators):
            right = operand()
            self._fits(BOOL, left)
            self._fits(BOOL, right)
            a, b = left.get, right.get
            # both sides are always calculated, as in the PLC
            left = Expr(BOOL, lambda f, a=a, b=b, logic=LOGIC[op]: logic(a(f), b(f)))
        return left

    def _compare(self) -> Expr:
        left = self.sum()
        if op := self.accept("=", "<>", "<", ">", "<=", ">="):
            right = self.sum()
            if not (left.type.takes(right.type, right.const) or right.type.takes(left.type, left.const)):
                self._common(left, right)
            a, b, compare = left.get, right.get, COMPARE[op]
            left = Expr(BOOL, lambda f: compare(a(f), b(f)))
        return left

    def sum(self) -> Expr:
        left = self._product()
        while op := self.accept("+", "-"):
            left = self._calculate(op, left, self._product())
        return left

    def _product(self) -> Expr:
        left = self.unary()
        while op := self.accept("*", "/", "MOD"):
            left = self._calculate(op, left, self.unary())
        return left

    def _common(self, a: Expr, b: Expr) -> Number:
        """Type for calculating with both."""
        if not isinstance(a.type, Number) or not isinstance(b.type, Number):
            raise self.fail(f"{a.type.name} and {b.type.name} do not fit together")
        if a.type.real or b.type.real:
            return LREAL
        # a literal takes the type of the other side
        for x, y in ((a, b), (b, a)):
            if y.const is not None and x.type.takes(y.type, y.const):
                return x.type
        for x, y in ((a, b), (b, a)):
            if x.type.takes(y.type):
                return x.type
        raise self.fail(f"{a.type.name} and {b.type.name} need a conversion")

    def _calculate(self, op: str, left: Expr, right: Expr) -> Expr:
        type_ = self._common(left, right)
        a, b, convert = left.get, right.get, type_.convert
        if op == "/" and not type_.real:
            result = Expr(type_, lambda f: convert(math.trunc(a(f) / b(f))))
        else:
            calculate = CALCULATE[op]
            result = Expr(type_, lambda f: convert(calculate(a(f), b(f))))
        if left.const is not None and right.const is not None:
            result.const = result.get(Frame(Record(), Record()))
        return result

    def unary(self) -> Expr:
        if self.accept("-"):
            e = self.unary()
            if not isinstance(e.type, Number):
                raise self.fail(f"minus does not fit to {e.type.name}")
            const = None if e.const is None else -e.const
            type_ = DINT if const is not None and not e.type.real else e.type
            return Expr(type_, lambda f: -e.get(f), const=const)
        if self.accept("NOT"):
            e = self.unary()
            self._fits(BOOL, e)
            return Expr(BOOL, lambda f: not e.get(f))
        return self._postfix()

    def _postfix(self) -> Expr:
        t = self.token
        if self.accept("("):
            e = self.expression()
            self.expect(")")
            return Expr(e.type, e.get, const=e.const)
        if self.accept("TRUE", "FALSE"):
            return _literal(BOOL, t.text == "TRUE")
        self.at += 1
        if t.kind == "int":
            return _literal(DINT, int(t.text))
        if t.kind == "real":
            return _literal(LREAL, float(t.text))
        if t.kind == "string":
            return _literal(String(len(t.text) - 2), t.text[1:-1])
        if t.kind == "time":
            return _literal(TIME, float(t.text[2:].rstrip("MS")) * (0.001 if t.text.endswith("MS") else 1.0))
        if t.kind != "name":
            self.at -= 1
            raise self.fail(f"unexpected {t.text!r}")
        e = self._named(t.text)
        while op := self.accept(".", "[", "("):
            if op == ".":
                e = self._member(e)
            elif op == "[":
                e = self._item(e)
            else:
                e = self._call_block(e)
        return e

    def _named(self, name: str) -> Expr:
        if self.sees("(") and name not in self.scope.this and name not in self.scope.local:
            return self._call(name)
        e = self.scope.variable(name)
        if e is not None:
            return e
        self.plc.find(name)
        if isinstance(kind := self.plc.types.get(name), Enum):
            self.expect(".")
            key = self.name()
            if key not in kind.values:
                raise self.fail(f"{name} has no {key}")
            return _literal(kind, kind.values[key])
        if name in self.plc.records:
            variables, record = self.plc.records[name]
            return Expr(variables, lambda f: record)
        raise self.fail(f"unknown name {name}")

    def _member(self, e: Expr) -> Expr:
        name = self.name()
        kind = e.type
        if isinstance(kind, Block) and name in kind.methods:
            self.expect("(")
            return self._call_routine(kind.methods[name], kind, e.get)
        if not isinstance(kind, Struct) or name not in kind.vars:
            raise self.fail(f"{kind.name} has no {name}")
        v, get = kind.vars[name], e.get
        v.used = True
        if v.const is not None:
            return _literal(v.type, v.const)
        return Expr(v.type, lambda f: get(f)[name], lambda f: (get(f), name))

    def _item(self, e: Expr) -> Expr:
        while True:
            kind, index, get = e.type, self.expression(), e.get
            if not isinstance(kind, Array):
                raise self.fail(f"{kind.name} is no array")
            if not DINT.takes(index.type) and not UDINT.takes(index.type):
                raise self.fail(f"index of the type {index.type.name}")
            low, high, where = kind.low, kind.high, f"{self.where}, line {self.token.line}"

            def place(f: Frame, get=get, i=index.get, low=low, high=high, where=where) -> tuple[Any, int]:
                k = i(f)
                if not low <= k <= high:
                    raise StError(f"{where}: index {k} is out of {low}..{high}")
                return get(f), k - low

            def value(f: Frame, place=place) -> Any:
                owner, k = place(f)
                return owner[k]

            e = Expr(kind.item, value, place)
            if not self.accept(","):
                self.expect("]")
                return e

    # ------------------------------------------------ calls

    def _arguments(self) -> tuple[list[Expr], dict[str, Expr]]:
        """After the opening bracket: values by position and by name."""
        values, named = [], {}
        while not self.accept(")"):
            follows = self.tokens[self.at + 1] if self.at + 1 < len(self.tokens) else self.token
            if self.token.kind == "name" and follows.text == ":=":
                name = self.name()
                self.expect(":=")
                if name in named:
                    raise self.fail(f"{name} is given twice")
                named[name] = self.expression()
            else:
                values.append(self.expression())
            if not self.sees(")"):
                self.expect(",")
        return values, named

    def _inputs(self, name: str, variables: dict[str, Var], all_: bool) -> dict[str, Expr]:
        values, named = self._arguments()
        inputs = [v for v in variables.values() if v.section in ("VAR_INPUT", "VAR_IN_OUT")]
        if values and (named or len(values) != len(inputs)):
            raise self.fail(f"{name} needs {len(inputs)} parameters")
        named |= {v.name: e for v, e in zip(inputs, values, strict=False)}
        for key, e in named.items():
            v = variables.get(key)
            if v is None or v not in inputs:
                raise self.fail(f"{name} has no input {key}")
            self._fits(v.type, e)
            if v.section == "VAR_IN_OUT" and e.place is None:
                raise self.fail(f"{key} of {name} needs a variable")
        missing = [v.name for v in inputs if v.name not in named and (all_ or v.section == "VAR_IN_OUT")]
        if missing:
            raise self.fail(f"{name} needs {', '.join(missing)}")
        return named

    def _call(self, name: str) -> Expr:
        """Call something that is no variable; the bracket is still to come."""
        block = self.scope.block
        self.expect("(")
        if block and name in block.actions:
            self.expect(")")
            action = block.actions[name]
            return Expr(NOTHING, lambda f: self.plc.call(action, block, f.this, Record()))
        if block and name in block.methods:
            return self._call_routine(block.methods[name], block, lambda f: f.this)
        if name in FUNCTIONS:
            return self._call_builtin(name)
        self.plc.find(name)
        if name not in self.plc.functions:
            raise self.fail(f"unknown function {name}")
        return self._call_routine(self.plc.functions[name], None, lambda f: Record())

    def _call_routine(self, r: Routine, block: Block | None, this: Code) -> Expr:
        inputs = [(n, r.vars[n].type, e.get) for n, e in self._inputs(r.name, r.vars, True).items()]
        plc = self.plc

        def run(f: Frame) -> Any:
            local = Record({n: v.new() for n, v in r.vars.items()})
            for n, type_, get in inputs:
                store((local, n), type_, get(f))
            if r.result:
                local[r.name] = r.result.new()
            plc.call(r, block, this(f), local)
            return local.get(r.name)

        return Expr(r.result or NOTHING, run)

    def _call_builtin(self, name: str) -> Expr:
        values, named = self._arguments()
        count, function = FUNCTIONS[name]
        if named or len(values) != count:
            raise self.fail(f"{name} needs {count} parameters")
        if name == "SEL":
            self._fits(BOOL, values[0])
            type_ = self._common(values[1], values[2])
        elif name in ("ABS", "MIN", "MAX"):
            type_ = self._common(values[0], values[-1])
        else:
            type_ = LREAL
            for e in values:
                self._fits(BASIC["INT"] if name == "INT_TO_LREAL" else LREAL, e)
        gets = [e.get for e in values]
        return Expr(type_, lambda f: function(*(get(f) for get in gets)))

    def _call_block(self, e: Expr) -> Expr:
        block = e.type
        if not isinstance(block, Block):
            raise self.fail(f"{block.name} cannot be called")
        named = self._inputs(block.name, block.vars, False)
        given = [(n, block.vars[n], x.get) for n, x in named.items()]
        instance, plc = e.get, self.plc

        def run(f: Frame) -> None:
            this = instance(f)
            for n, v, get in given:
                if v.section == "VAR_IN_OUT":
                    this[n] = get(f)
                else:
                    store((this, n), v.type, get(f))
            plc.call(block.body, block, this, Record())

        return Expr(NOTHING, run)


NOTHING = Type("nothing")
COMPARE: dict[str, Callable[[Any, Any], bool]] = {
    "=": lambda a, b: a == b,
    "<>": lambda a, b: a != b,
    "<": lambda a, b: a < b,
    ">": lambda a, b: a > b,
    "<=": lambda a, b: a <= b,
    ">=": lambda a, b: a >= b,
}
LOGIC: dict[str, Callable[[bool, bool], bool]] = {
    "OR": lambda a, b: a or b,
    "XOR": lambda a, b: a != b,
    "AND": lambda a, b: a and b,
}
CALCULATE: dict[str, Callable[[Any, Any], Any]] = {
    "+": lambda a, b: a + b,
    "-": lambda a, b: a - b,
    "*": lambda a, b: a * b,
    "/": lambda a, b: a / b,
    "MOD": math.fmod,
}
FUNCTIONS: dict[str, tuple[int, Callable]] = {
    "SIN": (1, math.sin),
    "COS": (1, math.cos),
    "ACOS": (1, math.acos),
    "ATAN": (1, math.atan),
    "SQRT": (1, math.sqrt),
    "INT_TO_LREAL": (1, float),
    "ABS": (1, abs),
    "MIN": (2, min),
    "MAX": (2, max),
    "SEL": (3, lambda g, a, b: b if g else a),
}


def _literal(type_: Type, value: Any) -> Expr:
    return Expr(type_, lambda f: value, const=value)


def _fill(type_: Type, values: Iterator[Any]) -> Any:
    if not isinstance(type_, Array):
        return next(values)
    return [_fill(type_.item, values) for _ in range(type_.high - type_.low + 1)]


# ---------------------------------------------------------------------- standard blocks


def _ton(plc: Plc, v: Record) -> None:
    if not v["IN"]:
        v["Start"] = plc.time
    v["Q"] = v["IN"] and plc.time - v["Start"] >= v["PT"]


def _r_trig(plc: Plc, v: Record) -> None:
    v["Q"], v["Old"] = v["CLK"] and not v["Old"], v["CLK"]


TIMERS: dict[str, tuple[str, Callable[[Plc, Record], None]]] = {
    "TON": (
        "VAR_INPUT IN : BOOL; PT : TIME; END_VAR VAR_OUTPUT Q : BOOL; END_VAR VAR Start : TIME; END_VAR",
        _ton,
    ),
    "R_TRIG": (
        "VAR_INPUT CLK : BOOL; END_VAR VAR_OUTPUT Q : BOOL; END_VAR VAR Old : BOOL; END_VAR",
        _r_trig,
    ),
}


def layout(struct: Struct) -> Iterable[tuple[str, int, int]]:
    """Offset and size of each member with the alignment of TwinCAT 3 (8 bytes)."""
    at = 0
    for v in struct.vars.values():
        size, align = _size(v.type)
        at += -at % align
        yield v.name, at, size
        at += size


def _size(type_: Type) -> tuple[int, int]:
    if isinstance(type_, String):
        return type_.size + 1, 1
    if isinstance(type_, Struct):
        align = max(_size(v.type)[1] for v in type_.vars.values())
        end = max(at + size for _, at, size in layout(type_))
        return end + -end % align, align
    if type_ is BOOL:
        return 1, 1
    if type_ is LREAL:
        return 8, 8
    assert isinstance(type_, Number)
    size = math.ceil(math.log2(type_.high - type_.low + 1) / 8)
    return size, size
