#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Tools zum Überprüfen von Typen
"""

from sys import version_info

MINPYVER = (3, 10, 0)  # Legt fest, welche Python-Version benutzt werden muss

if version_info < MINPYVER:  # Verhindert Kompabilitätsprobleme
    raise ImportError(
        f"Module '{__name__}' requires at least Python Version '{MINPYVER}'"
    )

from collections.abc import (
    Callable,
    Mapping,
    Sequence,
)  # Andere Typen, die wir noch erkennen können sollten

import inspect  # Hilft beim Bestimmen der Funktionsparameter
from functools import wraps

from typing import (
    Annotated,
    Any,
    ClassVar,
    Dict,
    Final,
    Literal,
    Union,
    get_args,
    get_origin,
    get_type_hints,
    is_typeddict,
)  # Hilft beim erkennen von falschen Typen

from types import (
    UnionType,
)  # In modernem Python nur ein Alias für Union, aber wir brauchen Rückwärtskompatibilität

from warnings import warn

ALIASES: Dict[object, type] = {
    Any: object,  # Im Prinzip ist Any einfach nur object, auch wenn es etwas anders funktioniert
}

UNPACK_TYPES: list[object, ...] = [
    Annotated,  # Dieser Typ hat zwar theoretisch einen Hinweis, dieser ist aber unstrukturiert
    ClassVar,
    Final,
]


if version_info >= (
    3,
    11,
):  # Fügt Optionen ein, die erst seit Python 3.11 verfügbar sind
    from typing import (
        LiteralString,
        NotRequired,
        Required,
    )

    ALIASES[LiteralString] = str
    UNPACK_TYPES.append(NotRequired)
    UNPACK_TYPES.append(Required)

    def _check_typeddict(_object: Any, _type: object) -> bool:
        """Prüft typisierte Dictionaries"""
        if not isinstance(_object, dict):
            return False
        annotations = get_type_hints(_type)
        std_required = _type.__total__
        required = {}
        optional = {}
        # Versucht herauszufinden, welche Parameter optional sind
        for field_name, field_type in annotations.items():
            origin = get_origin(field_type)
            if origin is Required:
                required[field_name] = field_type
            elif origin is NotRequired:
                optional[field_name] = field_type
            elif std_required:
                required[field_name] = field_type
            else:
                optional[field_name] = field_type
        for key, expected_type in required:
            if key not in _object:
                return False
            if not check_type(_object[key], expected_type):
                return False
        for key, expected_type in optional:
            if key in _object and not check_type(_object[key], expected_type):
                return False
        return True

else:

    def _check_typeddict(_object: Any, _type: object) -> bool:
        """Prüft typisierte Dictionaries"""
        if not isinstance(_object, dict):
            return False
        annotations = get_type_hints(_type)
        required = (
            _type.__required_keys__
        )  # Prüft, ob alle verpflichtende Felder vorhanden sind
        for key in required:
            expected_type = annotations[key]
            if key not in _object:
                return False
            if not check_type(_object[key], expected_type):
                return False
        optional = (
            _type.__optional_keys__
        )  # Prüft, ob die vorhandenen optionalen Felder korrekt sind
        for key in optional:
            expected_type = _type.__annotations__[key]
            if key in _object and not check_type(_object[key], expected_type):
                return False
        return True


def _check_mapping(_object: Mapping, _mapping: object) -> bool:
    """Prüft Mappings wie Dict"""
    args = get_args(_mapping)
    for key in _object.keys():  # Prüft die Schlüssel des Dictionary
        if not check_type(key, args[0]):
            return False
    for element in _object.values():  # Prüft die Werte des Dictionary
        if not check_type(element, args[1]):
            return False
    return True


def _check_sequence(_object: Sequence, _sequence: object) -> bool:
    """Prüft auf Sequenzen wie List sowie Sets und FrozenSets"""
    args = get_args(_sequence)
    for element in _object:  # Prüft elementweise
        if not check_type(
            element, args[0]
        ):  # Es darf nur einen Parameter geben
            return False
    return True


def _check_tuple(_object: tuple, _tuple: object) -> bool:
    """Prüft Tuples"""
    args = get_args(_tuple)
    if not args:  # Der Benutzer hat tuple[()] genutzt, also ein leeres Tuple
        return _object == ()
    if args[-1] is Ellipsis:  # Nur ein Typ, aber so oft wie nötig
        ellipsis_type = args[0]
        for element in _object:  # Prüft jeded Element
            if not check_type(element, ellipsis_type):
                return False
        return True
    if len(args) != len(_object):  # Falsche Länge
        return False
    for element, needed_type in zip(_object, args):
        if not check_type(element, needed_type):
            return False
    return True


def _check_union(_object: Any, union: object) -> bool:
    """Prüft Unions"""
    for possibility in get_args(union):
        if check_type(
            _object, possibility
        ):  # Prüft auch gefährliche Typen richtig
            return True
    return False


def check_type(_object: Any, _type: object) -> bool:
    """Hilfsmethode, um Typchecks durchzuführen.

    Anmerkungen:
    Eine leere Sequenz passt auf jede Kombination aus Union und Sequence[] oder Subklassen.
    Jeder String passt auf eine Kombination aus Union und Sequence[str].
    Prüft nicht:
        - Die Funktionstypen
            - Callable
            - Concatenate
            - Never
            - NoReturn
            - TypeGuard
            - TypeForm
            - TypeIs
        - Die Klassentypen
            - ClassVar
            - Final
            - Self
        - Die TypedDict-Annotartionen
            - NotReuqired
            - ReadOnly
            - Required
        - Ob ein LiteralString auch als Literal definiert wird
        - Ob der Typhinweis bei Annotated richtig ist
        - Unpack
        - Protokolle
        - Alle in Python 3.14 veralteten Typen
    """
    _type = ALIASES.get(
        _type, _type
    )  # Falls es einen einfacheren Typ gibt, nehmen wir den
    origin = get_origin(_type)
    args = get_args(_type)
    type_correct = False
    if (
        origin in UNPACK_TYPES
    ):  # Diese Typen wirken als Hülle um den eigentlichen Typ...
        return check_type(_object, args[0])  # ...also entpacken wir den Typ
    if is_typeddict(
        _type
    ):  # Prüft auf typisierte Dictionary, die etwas komplizierter als der Standardfall sind.
        # Diese Überprüfung muss vor "if not args" erfolgen, da TypedDicts keine Typparameter tragen
        type_correct = _check_typeddict(_object, _type)
    elif origin in (Union, UnionType):  # Prüft auf Typen mit mehreren Optionen
        type_correct = _check_union(_object, _type)
    elif origin is Literal:
        type_correct = _object in args
    elif origin is None:  # Das ist ein Basistyp ohne weitere Hinweise...
        type_correct = isinstance(
            _object, _type
        )  # ...also kann dies nicht einen Fehler hervorrufen
    elif not isinstance(
        _object, origin
    ):  # Prüft Basistypen mit weiteren Typhinweisen
        type_correct = False
    elif origin is tuple:  # Positionsbasierter Check
        type_correct = _check_tuple(_object, _type)
    elif issubclass(origin, (Sequence, set, frozenset)):
        type_correct = _check_sequence(_object, _type)
    elif issubclass(origin, Mapping):
        type_correct = _check_mapping(_object, _type)
    elif not args:
        type_correct = isinstance(
            _object, _type
        )  # Diese Überprüfung sollte safe sein
    else:
        warn(f"Unsupported type check for '{_type}' type")
        return True
    return type_correct


def enforce_typing[Args, Return](
    function: Callable[Args, Return],
) -> Callable[Args, Return]:
    """Nimmt eine Funktion und erzwingt ihre Typisierung"""
    signature = inspect.signature(function)
    parameters = signature.parameters.values()

    @wraps(
        function
    )  # Lässt die neue Funktion "wrapper" wie die alte Funktion wirken
    def wrapper(*args, **kvargs) -> Return:
        nonlocal function, parameters  # Macht "function" und "parameter" auch hier verfügbar
        args_iter = iter(args)
        iter_finished = False
        function_name = function.__name__
        kvargs_copy = kvargs.copy()
        min_positional = 0
        max_positional = 0
        for index, parameter in enumerate(parameters):
            kind = parameter.kind
            param_value = None
            if kind == inspect.Parameter.POSITIONAL_ONLY:
                min_positional += 1
                max_positional += 1
                try:
                    if iter_finished:
                        raise StopIteration  # Okay, ganz schlechter Stil
                        # Allerdings ist das die einfachste Art ohne doppeleten
                        # Code
                    param_value = next(args_iter)
                except (
                    StopIteration
                ):  # Der Parameter ist nicht übergeben worden
                    if parameter.name in kvargs:
                        raise TypeError(
                            f"{function_name}() got some positional-only"
                            f" arguments passed as keyword arguments: '{parameter.name}"
                        )
                    raise TypeError(
                        f"{function_name}() missing required positional"
                        f" argument: '{parameter.name}"
                    )
            elif kind == inspect.Parameter.POSITIONAL_OR_KEYWORD:
                max_positional += 1
                if parameter.name in kvargs:
                    param_value = kvargs[parameter.name]
                    del kvargs_copy[parameter.name]
                    try:
                        next(args_iter)
                        raise TypeError(
                            f"{function_name}() got multiple values for argument"
                            f" '{parameter.name}'"
                        )  # Es gäbe noch Elemente zu füllen
                    except StopIteration:
                        iter_finished = True
                elif iter_finished:
                    if parameter.default != parameter.empty:
                        param_value = parameter.default
                    else:
                        raise TypeError(
                            f"{function_name}() missing required positional"
                            f" argument: '{parameter.name}"
                        )
                else:
                    try:
                        param_value = next(args_iter)
                    except StopIteration:
                        iter_finished = True
            elif kind == inspect.Parameter.VAR_POSITIONAL:
                iter_finished = True
                param_value = tuple(args_iter)
            elif kind == inspect.Parameter.KEYWORD_ONLY:
                if not iter_finished:
                    try:
                        next(args_iter)
                        raise TypeError(
                            f"{function_name}() takes {index} positional arguments"
                            f" but {len(args)} were given"
                        )
                    except StopIteration:
                        iter_finished = True
                if not parameter.name in kvargs:
                    if parameter.default != parameter.empty:
                        param_value = parameter.default
                    else:
                        raise TypeError(
                            f"{function_name}() missing required keyword-only"
                            f" argument: '{parameter.name}'"
                        )
                else:
                    param_value = kvargs[parameter.name]
                    del kvargs_copy[parameter.name]
            elif kind == inspect.Parameter.VAR_KEYWORD:
                param_value = kvargs_copy
                kvargs_copy = {}
            param_type = parameter.annotation
            if param_type != parameter.empty:
                if not check_type(param_value, param_type):
                    raise TypeError(
                        f"{function_name}() expected argument '{parameter.name}'"
                        f" with type '{param_type}', but got '{type(param_value)}'"
                    )
        if kvargs_copy:
            arg = kvargs_copy.keys()[0]  # Holt sich den ersten zusätzlichen Wert
            raise TypeError(
                f"{function_name}() got an unexpected keyword argument '{arg}'"
            )
        if not iter_finished:
            try:
                next(args_iter)
                raise TypeError(
                    f"{function_name}() takes from {min_positional} to {max_positional}"
                    f" positional arguments but {len(args)} were given"
                )
            except StopIteration:
                pass
        return function(*args, **kvargs)
    return wrapper
