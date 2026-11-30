"""backend/tests/test_error_codes.py — every code the server raises is on the list, shared/error-codes.json (CORE-8).

When the server says no, it sends a code, never a sentence (ADR-0040), and the app shows that code's sentence from its
word books. frontend/src/api/errors.test.ts checks the books against the list; this checks the server's code against
the same list. So a card that raises a new code and forgets it fails here, in CI, and not at the counter, where a code
with no sentence shows as "Seva imekataa. Msimbo: …", which nobody there can act on.

The list has two parts. `sentences`: the codes a screen may show, each with its two sentences. `no_sentence`: codes the
server holds that never reach a screen in words of their own, as only a bug could break the rule, no route writes the
table yet, or only a command or Django's admin says it. A code is in one part, and only one.

How: Python's own parser (the `ast` module, a tree of the code, as test_no_floats.py reads calculation code) reads every
file under apps/, but tests and migrations, and gathers each code written in the ways the server writes them today:
- a text given as `code=`, `violation_error_code=` or any other `…_code=` (`started_code="closure.started"`);
- such a parameter's default text (`def _check_reason(reason, *, code="staff.reason_required")`);
- a name `code`, or `…_code`, set to a text, with a type or without, as an APIException's `default_code` is, or to one
  of two (`code = "device.not_active" if … else "device.not_blocked"`); but not a class's `code: ClassVar[str]`, how a
  setting's kind names itself;
- a code made from a parameter, given as a code or set to a name (`code=f"{what}.own"` in _check_may_act_as), filled in
  with each text the function's callers pass by name (`what="pin"` gives pin.own). One the scan can't fill in fails
  the test, naming its line, and so does one a caller passes by position, through `*` or `**`, or as a value that
  isn't a text (`what=kind`);
- a code given by position to Django's or DRF's refusals (`ValidationError("No.", "invalid")`,
  `ErrorDetail("No.", "invalid")`, `Throttled(wait, detail, code)`), or to a DRF field's `fail("invalid")`, and the
  codes of a field's own sentences (`default_error_messages = {"invalid": "…"}`, `error_messages={"blank": "…"}`);
- the code Django itself sends for a table's rule that two rows never share some columns, a UniqueConstraint over
  `fields` with no condition and Django's own message: `unique` or `unique_together`, never its violation_error_code;
- and, wherever a text counts above, a name kept for one: a constant at a module's top level, its own or imported by
  name from another module (`BELOW = "sale.below_floor"`, then `code=BELOW`), as the error handler's INVALID is.

Honest limits: a code the scan can't see is listed by hand, as before CORE-8: one a function returns
(why_no_correction's correction.*), a dictionary's key (_WHY_NOT), a text given by position to a function or a refusal
of our own (`_Problem(None, "version_conflict", …)`), a constant read through its module or its class (`rules.BELOW`,
`Codes.BELOW`), and every library's (DRF's, Django's, allauth's). A card that raises a code
in a new way checks that the scan sees it. And a code under `no_sentence` stays there when a later card adds a route
that can send it: that card moves it.

It sits in backend/tests/ because it reads every app's files. It imports none of them, so import-linter has nothing
to say, and it needs no database.
"""

import ast
import json
import re
from dataclasses import dataclass
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
APPS = BACKEND / "apps"
# The repo's shared/ folder, beside backend/: this file is backend/tests/test_error_codes.py, two folders down.
LIST = BACKEND.parent / "shared" / "error-codes.json"

# A refusal's code is lower case, in parts joined by dots (pin.wrong, pay_run.days_waiting), or one part (invalid). An
# upper-case text given as `code=` is a shop's or a side's own code (Shop.objects.filter(code="MPC")), not a refusal's.
# Any other text where a code goes is a code mistyped ("sale.below-floor", "Sale.locked"): the scan names it, as its
# sentence would sit under a key the books can't nest.
CODE_SHAPE = re.compile(r"[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)*")


def a_shops_code(text: str) -> bool:
    # A shop's or a side's own code, in capitals and digits ("MPC", "D2"), never a refusal's.
    return text == text.upper()


# `…_code` names that hold something else: a table's short name in the edit history (apps/core/type_codes.py), and an
# HTTP status. Every other one names a refusal's code.
NOT_A_REFUSAL = {"type_code", "status_code"}

# Where the code sits when it is given by position, by the refusal's name: second in Django's and DRF's refusals
# (ValidationError("No.", "invalid"), ErrorDetail("No.", "invalid"), PermissionDenied("No.", "staff.own")), third in
# DRF's that name something first (Throttled(wait, detail, code)), and first in a DRF field's fail("invalid"), whose
# sentence is in its default_error_messages. As DRF 3.18 and Django 6.1 write them (rest_framework/exceptions.py,
# django/core/exceptions.py).
CODE_BY_POSITION = {
    "ValidationError": 1,
    "ErrorDetail": 1,
    "APIException": 1,
    "ParseError": 1,
    "AuthenticationFailed": 1,
    "NotAuthenticated": 1,
    "PermissionDenied": 1,
    "NotFound": 1,
    "NotAcceptable": 1,
    "MethodNotAllowed": 2,
    "UnsupportedMediaType": 2,
    "Throttled": 2,
    "fail": 0,
}

# A DRF field's own sentences, by code: `default_error_messages = {"invalid": "…"}` in its class, or
# `error_messages={"blank": "…"}` given to it. Each key is a code the field may refuse with.
MESSAGES_BY_CODE = {"default_error_messages", "error_messages"}


def names_a_code(name: str) -> bool:
    # code=, violation_error_code=, started_code=, default_code: each holds the code a refusal carries.
    return (name == "code" or name.endswith("_code")) and name not in NOT_A_REFUSAL


def a_kinds_name(node: ast.AnnAssign) -> bool:
    # `code: ClassVar[str] = "money"`: how a setting's kind names itself (apps/core/settings_registry.py), which the
    # app reads to know a value's kind, never a refusal. Only `code` typed as a class's own, so a refusal's
    # `default_code: str = "…"` still counts.
    annotation = node.annotation
    of_the_class = isinstance(annotation, ast.Subscript) and (
        (isinstance(annotation.value, ast.Name) and annotation.value.id == "ClassVar")
        or (isinstance(annotation.value, ast.Attribute) and annotation.value.attr == "ClassVar")
    )
    return isinstance(node.target, ast.Name) and node.target.id == "code" and of_the_class


def texts(node: ast.expr) -> list[str]:
    # An f-string's written part, as its text: the pieces around its hole (f"{what}.own" has ".own").
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return [node.value]
    return []


def unique_codes(node: ast.Call) -> list[str]:
    # The code Django itself sends for a table's rule that two rows never share some columns: a UniqueConstraint over
    # `fields`, with no `condition` and Django's own message, refuses as `unique` (one field) or `unique_together`
    # (more), and its violation_error_code is never used (UniqueConstraint.validate, django/db/models/constraints.py).
    # Any other UniqueConstraint sends its own code, read as any `…_code=` is.
    given = {keyword.arg for keyword in node.keywords}
    if "fields" not in given or {"condition", "violation_error_message"} & given:
        return []
    fields = next(keyword.value for keyword in node.keywords if keyword.arg == "fields")
    one = isinstance(fields, ast.List | ast.Tuple) and len(fields.elts) == 1
    return ["unique"] if one else ["unique_together"]


def leaves(node: ast.expr) -> list[ast.expr]:
    # The values an expression can be, through either side of an if/else and each of an `or`: a text, a name, an
    # f-string, or anything else (a call, an attribute), which only the running server knows.
    if isinstance(node, ast.IfExp):
        return leaves(node.body) + leaves(node.orelse)
    if isinstance(node, ast.BoolOp):
        return [leaf for value in node.values for leaf in leaves(value)]
    return [node]


def module_of(where: str) -> str:
    # apps/people/services.py is the module apps.people.services; a package's __init__.py is the package itself.
    parts = Path(where).with_suffix("").parts
    return ".".join(parts[:-1] if parts[-1] == "__init__" else parts)


def imported_module(where: str, node: ast.ImportFrom) -> str:
    # The module an import names: as written, or, for a relative one (from .rules import BELOW), counted up from the
    # folder that holds the file, one more for each dot past the first.
    if node.level == 0:
        return node.module or ""
    folder = Path(where).parts[:-1]
    base = folder[: len(folder) - (node.level - 1)]
    return ".".join([*base, node.module] if node.module else base)


class Constants:
    """Each module's texts kept under a name at its top level (BELOW = "sale.below_floor"), and the names it imports
    from another module (from apps.sales.rules import BELOW), so a code given by its name is found where it is kept."""

    def __init__(self, trees: dict[str, ast.Module]) -> None:
        self.kept: dict[str, dict[str, str]] = {}
        self.imported: dict[str, dict[str, tuple[str, str]]] = {}
        for where, tree in trees.items():
            kept = self.kept.setdefault(module_of(where), {})
            for statement in tree.body:
                if isinstance(statement, ast.Assign) and len(statement.targets) == 1:
                    target, value = statement.targets[0], statement.value
                elif isinstance(statement, ast.AnnAssign) and statement.value is not None:
                    target, value = statement.target, statement.value
                else:
                    continue
                if isinstance(target, ast.Name) and isinstance(value, ast.Constant) and isinstance(value.value, str):
                    kept[target.id] = value.value
            # Every import in the file, a function's own too, as Django code imports inside a function to break a
            # circle; a name imported in two places from two modules is rare enough to keep the last.
            imported = self.imported.setdefault(module_of(where), {})
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom):
                    for alias in node.names:
                        imported[alias.asname or alias.name] = (imported_module(where, node), alias.name)

    def text(self, module: str, name: str) -> str | None:
        # The module's own first, then through its imports, a few steps at most (a package's __init__.py may pass a
        # name on), so two modules that import each other's names can't send it round for ever.
        for _ in range(5):
            if name in self.kept.get(module, {}):
                return self.kept[module][name]
            if name not in self.imported.get(module, {}):
                return None
            module, name = self.imported[module][name]
        return None


@dataclass(frozen=True)
class Template:
    """A code made from one of its function's parameters: f"{what}.own" in _check_may_act_as(…, what). `position`: the
    parameter's place among those a caller may pass by position, None if it is passed by name only (after a `*`)."""

    function: str
    parameter: str
    before: str
    after: str
    position: int | None
    where: str


Function = ast.FunctionDef | ast.AsyncFunctionDef


def template_of(node: ast.JoinedStr, function: Function | None) -> tuple[str, str, str] | None:
    # (the parameter, the text before it, the text after it), when the f-string is texts around one of the function's
    # own parameters, shown as it is: anything else (self.kind, two holes, {what!r}) the scan can't fill in.
    holes = [part for part in node.values if isinstance(part, ast.FormattedValue)]
    if function is None or len(holes) != 1:
        return None
    hole = holes[0]
    if not isinstance(hole.value, ast.Name) or hole.conversion != -1 or hole.format_spec is not None:
        return None
    arguments = function.args
    if hole.value.id not in {arg.arg for arg in [*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs]}:
        return None
    at = node.values.index(hole)
    before = "".join(text for part in node.values[:at] for text in texts(part))
    after = "".join(text for part in node.values[at + 1 :] for text in texts(part))
    return hole.value.id, before, after


class CodeScan(ast.NodeVisitor):
    """One file's codes; its codes made from a parameter, filled in once every file is read; and what every call in it
    passes by name, which fills them in."""

    def __init__(self, where: str, constants: Constants) -> None:
        self.where = where
        self._module = module_of(where)
        self._constants = constants
        self.found: dict[str, set[str]] = {}
        self.templates: list[Template] = []
        self.passed: dict[tuple[str, str], set[str]] = {}
        # What else a call does that leaves a code made from a parameter unknown: a value passed by name that isn't a
        # text; the most values passed by position, by the function's name; and a call that spreads `*` or `**`.
        self.passed_unread: set[tuple[str, str]] = set()
        self.most_by_position: dict[str, int] = {}
        self.spread: set[str] = set()
        self.unread: list[str] = []
        self._functions: list[Function] = []

    def _add(self, found: list[str]) -> None:
        for text in found:
            if CODE_SHAPE.fullmatch(text):
                self.found.setdefault(text, set()).add(self.where)
            elif not a_shops_code(text):
                self.unread.append(f"{self.where}: {text!r} isn't a code's shape")

    def _text_of(self, leaf: ast.expr) -> str | None:
        # A text as written, or a name for one: a constant this module keeps or imports (code=BELOW). A name that is
        # neither, a parameter passed on (code=code), only the running server knows.
        if isinstance(leaf, ast.Constant) and isinstance(leaf.value, str):
            return leaf.value
        if isinstance(leaf, ast.Name):
            return self._constants.text(self._module, leaf.id)
        return None

    def _texts_of(self, value: ast.expr) -> list[str | None]:
        # Each value an expression can be, as a text, or None where the scan can't know it.
        return [self._text_of(leaf) for leaf in leaves(value)]

    def _function(self, node: Function) -> None:
        # Which function a code sits in, so its f-string's hole can be matched to the function's parameters.
        self._functions.append(node)
        self.generic_visit(node)
        self._functions.pop()

    visit_FunctionDef = _function
    visit_AsyncFunctionDef = _function

    def visit_arguments(self, node: ast.arguments) -> None:
        # A parameter's default: def _check_reason(reason, *, code="staff.reason_required"). Python keeps the defaults
        # of the positional ones for the last of them only, so they are paired from the end.
        positional = [*node.posonlyargs, *node.args]
        pairs = [
            *zip(positional[len(positional) - len(node.defaults) :], node.defaults, strict=True),
            *zip(node.kwonlyargs, node.kw_defaults, strict=True),
        ]
        for arg, default in pairs:
            if default is not None and names_a_code(arg.arg):
                self._add([text for text in self._texts_of(default) if text is not None])
        self.generic_visit(node)

    def _code_in(self, value: ast.expr) -> None:
        # What a place that holds a code is given, as a keyword or set to a name, the same either way: a text is a code;
        # an f-string is a code made from a parameter, filled in once every file is read, or one the scan can't fill
        # in, which it names, never passes over; a name kept for a text is that text (code=BELOW). Either side of an
        # if/else, and each of an `or`, is read the same way, so an f-string there isn't lost beside a text
        # (code=f"{what}.own" if mine else "pin.wrong").
        for leaf in leaves(value):
            if isinstance(leaf, ast.JoinedStr):
                self._made_from_a_parameter(leaf)
            elif (text := self._text_of(leaf)) is not None:
                self._add([text])

    def _made_from_a_parameter(self, value: ast.JoinedStr) -> None:
        function = self._functions[-1] if self._functions else None
        made = template_of(value, function)
        if made is None or function is None:
            self.unread.append(f"{self.where}:{value.lineno}")
            return
        # Where a caller would put the parameter by position. A method's callers never pass its `self` or `cls`, so
        # their places start after it.
        positional = [arg.arg for arg in [*function.args.posonlyargs, *function.args.args]]
        if positional and positional[0] in {"self", "cls"}:
            positional = positional[1:]
        position = positional.index(made[0]) if made[0] in positional else None
        self.templates.append(Template(function.name, *made, position=position, where=self.where))

    def visit_keyword(self, node: ast.keyword) -> None:
        # code="pin.wrong", violation_error_code="…", started_code="…", or code=f"{what}.own".
        if node.arg is not None and names_a_code(node.arg):
            self._code_in(node.value)
        # A field given its sentences: CharField(error_messages={"blank": "…"}).
        if node.arg in MESSAGES_BY_CODE:
            self._codes_of_messages(node.value)
        self.generic_visit(node)

    def _codes_of_messages(self, value: ast.expr) -> None:
        # Each key of a field's sentences is a code it may refuse with (self.fail("invalid")).
        if isinstance(value, ast.Dict):
            for key in value.keys:
                if key is not None:
                    self._code_in(key)

    def visit_Assign(self, node: ast.Assign) -> None:
        # code = "device.not_active" if … else "device.not_blocked"; code = f"{what}.taken"; an APIException's
        # default_code = "…"; a field's default_error_messages = {"invalid": "…"}.
        if any(isinstance(target, ast.Name) and names_a_code(target.id) for target in node.targets):
            self._code_in(node.value)
        if any(isinstance(target, ast.Name) and target.id in MESSAGES_BY_CODE for target in node.targets):
            self._codes_of_messages(node.value)
        self.generic_visit(node)

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        # The same with a type: default_code: str = "sale.locked"; code: str = "…".
        if (
            isinstance(node.target, ast.Name)
            and names_a_code(node.target.id)
            and node.value is not None
            and not a_kinds_name(node)
        ):
            self._code_in(node.value)
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        # What a call passes by name, to fill in a code made from a parameter: _check_may_act_as(…, what="pin"). The
        # function is known by its name only, called as itself or as a module's (services._check_may_act_as).
        # A constant counts as its text (what=KIND). And what it passes some other way, which leaves such a code
        # unknown: a value that isn't a text (what=kind), a value by position (refuse(staff, "role")), or `*` and `**`,
        # which may hold anything.
        called = node.func.id if isinstance(node.func, ast.Name) else getattr(node.func, "attr", None)
        if called is not None:
            for keyword in node.keywords:
                if keyword.arg is None:
                    self.spread.add(called)
                    continue
                values = self._texts_of(keyword.value)
                self.passed.setdefault((called, keyword.arg), set()).update(text for text in values if text is not None)
                if None in values:
                    self.passed_unread.add((called, keyword.arg))
            if any(isinstance(arg, ast.Starred) for arg in node.args):
                self.spread.add(called)
            self.most_by_position[called] = max(self.most_by_position.get(called, 0), len(node.args))
            # A refusal given its code by position: ValidationError("No.", "invalid"), self.fail("invalid").
            at = CODE_BY_POSITION.get(called)
            if at is not None and len(node.args) > at and not any(isinstance(arg, ast.Starred) for arg in node.args):
                self._code_in(node.args[at])
            if called == "UniqueConstraint":
                self._add(unique_codes(node))
        self.generic_visit(node)


def scan(sources: dict[str, str]) -> tuple[dict[str, set[str]], list[str]]:
    """Every code in these files, each with the files it is in, and the lines of the codes it can't fill in. `sources`:
    each file's path and its text."""
    # Every file read first, as a constant may be kept in a file read after the one that names it.
    trees = {where: ast.parse(text, filename=where) for where, text in sources.items()}
    constants = Constants(trees)
    scans = []
    for where, tree in trees.items():
        one = CodeScan(where, constants)
        one.visit(tree)
        scans.append(one)
    found: dict[str, set[str]] = {}
    passed: dict[tuple[str, str], set[str]] = {}
    passed_unread: set[tuple[str, str]] = set()
    most_by_position: dict[str, int] = {}
    spread: set[str] = set()
    for one in scans:
        for code, files in one.found.items():
            found.setdefault(code, set()).update(files)
        for key, values in one.passed.items():
            passed.setdefault(key, set()).update(values)
        passed_unread |= one.passed_unread
        for called, most in one.most_by_position.items():
            most_by_position[called] = max(most_by_position.get(called, 0), most)
        spread |= one.spread
    unread = [line for one in scans for line in one.unread]
    # A code made from a parameter, once every file's calls are read: each text a caller passes by name fills it in.
    # A caller that passes it any other way, or no caller at all, and the scan can't know every code: it says which and
    # why, once, though it still fills in what it can. A function is known by its name only, so another function of the
    # same name, called by position, is named too: a false alarm, never a code passed over.
    for made in (template for one in scans for template in one.templates):
        values = passed.get((made.function, made.parameter), set())
        if made.position is not None and most_by_position.get(made.function, 0) > made.position:
            why = "passed by position"
        elif made.function in spread:
            why = "passed through * or **"
        elif (made.function, made.parameter) in passed_unread:
            why = "passed a value that isn't a text"
        elif not values:
            why = "never passed by name"
        else:
            why = ""
        if why:
            unread.append(f"{made.where}: {made.function}'s {made.parameter}, {why}")
        for value in values:
            code = made.before + value + made.after
            if CODE_SHAPE.fullmatch(code):
                found.setdefault(code, set()).add(made.where)
            elif not a_shops_code(code):
                unread.append(f"{made.where}: {code!r} isn't a code's shape")
    return found, sorted(unread)


def server_files() -> dict[str, str]:
    # Every Python file of the apps but their tests and migrations: a test raises made-up codes on purpose, and a
    # migration copies a table's rules as they were then (their codes are read from models.py, as they are now).
    return {
        str(path.relative_to(BACKEND)): path.read_text()
        for path in sorted(APPS.rglob("*.py"))
        if not {"tests", "migrations"} & set(path.relative_to(APPS).parts[:-1])
    }


def listed() -> dict[str, list[str]]:
    """Each part of the list, `sentences` and `no_sentence`, as its codes, group after group."""
    data = json.loads(LIST.read_text())
    return {part: [code for group in data[part] for code in group["codes"]] for part in ("sentences", "no_sentence")}


# Each way the server writes a code today, as a small piece of code, and what the scan must find in it.
WAYS = {
    "a_code": ('raise ValidationError("This PIN is wrong.", code="pin.wrong")\n', {"pin.wrong"}),
    "a_table_rule": (
        'CheckConstraint(condition=Q(amount__gt=0), name="positive", violation_error_code="advance.amount_invalid")\n',
        {"advance.amount_invalid"},
    ),
    "a_code_of_its_own_name": (
        '_check_closure_changes_from(first, today, by, started_code="closure.started")\n',
        {"closure.started"},
    ),
    "a_default_by_name": (
        'def _check_reason(reason, *, code="staff.reason_required"):\n    pass\n',
        {"staff.reason_required"},
    ),
    "a_default_by_position": ('def refuse(why, code="flag.closed"):\n    pass\n', {"flag.closed"}),
    "a_typed_default": (
        'def check(first, *, started_code: str = "closure.date_past"):\n    pass\n',
        {"closure.date_past"},
    ),
    "one_of_two": (
        'code = "device.not_active" if was == ACTIVE else "device.not_blocked"\n',
        {"device.not_active", "device.not_blocked"},
    ),
    "an_api_exception": (
        'class LengthRequired(APIException):\n    default_code = "attachment.length_required"\n',
        {"attachment.length_required"},
    ),
    "an_api_exception_typed": (
        'class Locked(APIException):\n    default_code: str = "sale.locked"\n',
        {"sale.locked"},
    ),
    "a_typed_name": ('code: str = "pay_run.nobody"\n', {"pay_run.nobody"}),
    "made_from_a_parameter": (
        "def _check_may_act_as(staff, *, what):\n"
        '    raise ValidationError("Not themselves.", code=f"{what}.own")\n'
        "def set_pin(staff):\n"
        '    _check_may_act_as(staff, what="pin")\n'
        "def set_password(staff):\n"
        '    services._check_may_act_as(staff, what="password")\n',
        {"pin.own", "password.own"},
    ),
    "made_from_a_parameter_set_to_a_name": (
        "def refuse(staff, *, what):\n"
        '    code = f"{what}.taken"\n'
        '    raise ValidationError("Taken.", code=code)\n'
        "def give_role(staff):\n"
        '    refuse(staff, what="role")\n',
        {"role.taken"},
    ),
    "made_from_a_parameter_beside_a_text": (
        "def refuse(staff, *, what, mine):\n"
        '    raise ValidationError("No.", code=f"{what}.own" if mine else "pin.wrong")\n'
        "def set_pin(staff):\n"
        '    refuse(staff, what="pin", mine=True)\n',
        {"pin.own", "pin.wrong"},
    ),
    "made_from_a_methods_parameter": (
        "class Rules:\n"
        "    def refuse(self, staff, what):\n"
        '        raise ValidationError("No.", code=f"{what}.own")\n'
        'rules.refuse(staff, what="role")\n',
        {"role.own"},
    ),
    "a_constant": ('BELOW = "sale.below_floor"\nraise ValidationError("Too low.", code=BELOW)\n', {"sale.below_floor"}),
    "a_constant_passed_to_a_parameter": (
        'KIND = "role"\n'
        "def refuse(staff, *, what):\n"
        '    raise ValidationError("No.", code=f"{what}.own")\n'
        "refuse(staff, what=KIND)\n",
        {"role.own"},
    ),
    "a_code_by_position": ('raise ValidationError("Nobody.", "pay_run.nobody")\n', {"pay_run.nobody"}),
    "an_error_detail_by_position": ('ErrorDetail("Cash has no number.", "invalid")\n', {"invalid"}),
    "a_refusal_naming_something_first": ('raise Throttled(60, "Slow down.", "sale.too_fast")\n', {"sale.too_fast"}),
    "a_fields_own_sentences": (
        "class Month(Field):\n"
        '    default_error_messages = {"month.invalid": "A month is written as 2026-11."}\n'
        "    def to_internal_value(self, data):\n"
        '        self.fail("month.invalid")\n',
        {"month.invalid"},
    ),
    "a_fields_sentences_given": ('name = CharField(error_messages={"blank": "Write a name."})\n', {"blank"}),
    "a_rule_over_two_columns": (
        'UniqueConstraint(fields=["shop", "month"], name="one_per_month")\n',
        {"unique_together"},
    ),
    "a_rule_over_one_column": ('UniqueConstraint(fields=["code"], name="code_once")\n', {"unique"}),
    "a_rule_with_its_own_words": (
        'UniqueConstraint(fields=["shop", "code"], name="side_code_unique", violation_error_message="Taken.",'
        ' violation_error_code="side.code_taken")\n',
        {"side.code_taken"},
    ),
    "a_rule_with_a_condition": (
        'UniqueConstraint(fields=["staff"], condition=Q(ended_on=None), name="one_job",'
        ' violation_error_code="staff.taken")\n',
        {"staff.taken"},
    ),
    # And texts that look like codes but aren't a refusal's.
    "a_refusals_sentence": ('raise ValidationError("No.")\nraise Throttled(60, "slow down")\n', set()),
    "a_shops_own_code": ('shop = Shop.objects.filter(code="MPC").first()\n', set()),
    "a_shops_own_code_kept_in_a_constant": (
        'SHOP_CODE = "TRY"\nshop = Shop.objects.filter(code=SHOP_CODE).first()\n',
        set(),
    ),
    "a_tables_short_name": ('RecordEdits("staffmember", type_code="staff")\n', set()),
    "a_setting_kinds_name": ('class Money(Kind):\n    code: ClassVar[str] = "money"\n', set()),
    "a_text_not_given_as_a_code": ('message = "pin.wrong"\n', set()),
}


@pytest.mark.parametrize(("source", "codes"), list(WAYS.values()), ids=list(WAYS))
def test_scan_finds_each_way_a_code_is_written(source: str, codes: set[str]) -> None:
    found, unread = scan({"apps/example.py": source})

    assert set(found) == codes
    assert unread == []


@pytest.mark.parametrize(
    "source",
    [
        # A hole that isn't a parameter of the function.
        'class Refusal:\n    def refuse(self):\n        raise ValidationError("No.", code=f"{self.kind}.own")\n',
        # A parameter no caller passes by name.
        'def refuse(what):\n    raise ValidationError("No.", code=f"{what}.own")\nrefuse("pin")\n',
        # The same, set to a name first.
        'def refuse(what):\n    code = f"{what}.taken"\n    raise ValidationError("No.", code=code)\n',
        # One caller passes a text, another a value only the running server knows.
        "def refuse(staff, *, what):\n"
        '    raise ValidationError("No.", code=f"{what}.own")\n'
        'refuse(staff, what="pin")\n'
        "refuse(staff, what=kind)\n",
        # One caller passes it by name, another by position.
        "def refuse(staff, what):\n"
        '    raise ValidationError("No.", code=f"{what}.own")\n'
        'refuse(staff, what="pin")\n'
        'refuse(staff, "role")\n',
        # One caller passes it by name, another through **.
        "def refuse(staff, *, what):\n"
        '    raise ValidationError("No.", code=f"{what}.own")\n'
        'refuse(staff, what="pin")\n'
        "refuse(staff, **choice)\n",
        # A code mistyped: a dash, and capitals beside small letters.
        'raise ValidationError("Too low.", code="sale.below-floor")\n',
        'raise ValidationError("Locked.", code="Sale.locked")\n',
        # And one made from a parameter that comes out mistyped.
        "def refuse(staff, *, what):\n"
        '    raise ValidationError("No.", code=f"{what}.own")\n'
        'refuse(staff, what="price-list")\n',
    ],
    ids=[
        "not_a_parameter",
        "never_passed_by_name",
        "set_to_a_name_never_passed",
        "passed_a_value",
        "passed_by_position",
        "passed_through_double_star",
        "a_dash",
        "capitals",
        "made_with_a_dash",
    ],
)
def test_scan_names_a_code_it_cannot_fill_in(source: str) -> None:
    # Never passed over in silence: a code the scan can't know would be a code with no sentence.
    _, unread = scan({"apps/example.py": source})

    assert len(unread) == 1
    assert unread[0].startswith("apps/example.py")


@pytest.mark.parametrize(
    ("line", "name"),
    [
        ("from apps.sales.rules import BELOW", "BELOW"),
        ("from .rules import BELOW", "BELOW"),
        ("from apps.sales.rules import BELOW as TOO_LOW", "TOO_LOW"),
        # Passed on by a package's __init__.py, as staffpay's services name what the rest of the code may take.
        ("from apps.sales import BELOW", "BELOW"),
    ],
    ids=["as_written", "relative", "renamed", "through_a_package"],
)
def test_scan_reads_a_constant_kept_in_another_module(line: str, name: str) -> None:
    found, unread = scan(
        {
            "apps/sales/rules.py": 'BELOW = "sale.below_floor"\n',
            "apps/sales/__init__.py": "from apps.sales.rules import BELOW\n",
            "apps/sales/services.py": f'{line}\nraise ValidationError("Too low.", code={name})\n',
        }
    )

    assert found == {"sale.below_floor": {"apps/sales/services.py"}}
    assert unread == []


def test_scan_sees_every_way_in_the_server_code() -> None:
    # One code the server writes in each way, in the real files: a scan that stopped seeing a way, or stopped reading
    # apps/, fails here, not only by finding fewer codes. Also on the list, so the next test checks them all the same.
    found, _ = scan(server_files())

    assert {
        "pin.wrong",  # code= (apps/people/services.py)
        "pay_rate.amount_invalid",  # violation_error_code= (apps/staffpay/models.py)
        "closure.started",  # started_code= (apps/shops/services.py)
        "staff.reason_required",  # a default (_check_reason)
        "device.not_blocked",  # one of two (_set_device_status)
        "attachment.length_required",  # default_code (apps/control/api/uploads.py)
        "password.more_keys",  # made from a parameter (_check_may_act_as)
    } <= set(found)
    # A constant (INVALID, `code=error.code or INVALID`): found in the handler itself, as well as where it is written.
    assert "apps/core/api/errors.py" in found["invalid"]


def test_every_code_the_server_raises_is_listed() -> None:
    found, unread = scan(server_files())

    assert unread == [], (
        "Codes the scan can't read: write each as a text of a code's shape (sale.below_floor), "
        "or pass its parameter as a text, by name."
    )
    parts = listed()
    on_the_list = set(parts["sentences"]) | set(parts["no_sentence"])
    missing = {code: sorted(files) for code, files in sorted(found.items()) if code not in on_the_list}
    assert missing == {}, (
        "Add each code to shared/error-codes.json: under sentences, with its sentence in frontend/messages/sw.json "
        "and en.json, or under no_sentence if no screen can get it."
    )


def test_the_list_holds_no_code_twice() -> None:
    # Twice in one part, or once in each: a code has its sentences or it hasn't.
    parts = listed()
    every = parts["sentences"] + parts["no_sentence"]

    assert sorted({code for code in every if every.count(code) > 1}) == []


def test_the_list_has_its_three_parts() -> None:
    # Its header and its two parts, and nothing else: codes under a part typed by mistake ("no_sentences") would be
    # read by neither test, the server's nor the books'.
    data = json.loads(LIST.read_text())

    assert set(data) == {"about", "sentences", "no_sentence"}
    assert data["about"].strip()


def test_each_group_says_where_its_codes_come_from() -> None:
    # JSON holds no comments, so a group's note is its comment: never empty, and never a group with no codes.
    data = json.loads(LIST.read_text())

    for part in ("sentences", "no_sentence"):
        for group in data[part]:
            assert set(group) == {"note", "codes"}
            assert group["note"].strip()
            assert group["codes"]
