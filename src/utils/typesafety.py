#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Tools zum Überprüfen von Typen
"""

from sys import version_info

MINPYVER = (3, 12, 0)  # Legt fest, welche Python-Version benutzt werden muss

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
    Final,
    Literal,
    Union,
    get_args,
    get_origin,
    get_type_hints,
    is_typeddict,
    LiteralString,
    NotRequired,
    Required,
    Self,
)  # Hilft beim erkennen von falschen Typen

from types import (
    UnionType,
)  # In modernem Python nur ein Alias für Union, aber wir brauchen Rückwärtskompatibilität

from warnings import warn

ALIASES: dict[object, type] = {
    Any: object,  # Im Prinzip ist Any einfach nur object, auch wenn es etwas anders funktioniert
    LiteralString: str,
    Self: object,
}

UNPACK_TYPES: list[object] = [
    Annotated,  # Dieser Typ hat zwar theoretisch einen Hinweis, dieser ist aber unstrukturiert
    ClassVar,
    Final,
    Required,
    NotRequired,
]


if version_info >= (
    3,
    13,
):  # Fügt Optionen ein, die erst seit Python 3.13 verfügbar sind
    from typing import ReadOnly

    UNPACK_TYPES.append(ReadOnly)


def _compatible_typeddict(check_type: object, base_type: object) -> bool:
    """Prüft typisierte Dictionaries auf Kompabilität"""
    if not is_typeddict(check_type):
        return False
    base_annotations = get_type_hints(base_type)
    check_annotations = get_type_hints(check_type)
    for field, required_type in base_annotations:
        if not is_type_compatible(
            check_annotations[field], base_annotations[field]
        ):
            return False
    return True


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
    for key, expected_type in required.items():
        if key not in _object:
            return False
        if not check_type(_object[key], expected_type):
            return False
    for key, expected_type in optional.items():
        if key in _object and not check_type(_object[key], expected_type):
            return False
    return True


def _compatible_mapping(check_type: object, base_type: object):
    """Prüft Mappings auf Kompabilität"""
    base_args = get_args(base_type)
    check_args = get_args(check_type)
    if base_args:
        if not check_args:
            return False
        return is_type_compatible(check_args[0], base_args[0])
    return False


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


def _compatible_tuple(check_type: object, base_type: object) -> bool:
    """Prüft die Kompatibilität zweier Tuple-Typen"""
    base_args = get_args(base_type)
    check_args = get_args(check_type)
    if base_args == check_args:
        return True
    if base_args[-1] is Ellipsis:  # Nur ein Typ, aber so oft wie nötig
        ellipsis_type = base_args[0]
        if check_args[-1] is Ellipsis:
            return is_type_compatible(check_args[0], base_args[0])
        for check_arg in check_args:  # Prüft jedes Element
            if not is_type_compatible(check_arg, ellipsis_type):
                return False
        return True
    for _type, needed_type in zip(check_args, base_args):
        if not is_type_compatible(_type, needed_type):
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


def _compatible_union(check_type: object, base_type: object) -> bool:
    """Prüft Unions auf Kompatibilität"""
    for possibility in get_args(base_type):
        if is_type_compatible(
            check_type, possibility
        ):  # Prüft auch gefährliche Typen richtig
            return True
    return False


# Hinweis zu Funktionen: Die Parameter der übergebenen Funktion sind natürlich
# weiter gefasst als die erwarteten:
# Callable[[int], str] passt somit zu Callable[[Any], str]
# Callable [[Any], str] passt nicht zu Callable[[int], str]
# Callable[[int], Any] passt zu Callable[[int], str]
# Callable [[int], str] passt nicht zu Callable[[int], Any]


def _compatible_function(
    check_type: Callable, function_args: tuple[object], return_type: object
) -> bool:
    """Prüft Funktionssignaturen. ACHTUNG: Diese Überprüfung ist äußerst primitiv
    und beherrscht noch keine Konstrukte wie *args und **kwargs"""
    if not isinstance(check_type, Callable):
        return False
    check_args = get_args(check_type)[0]
    check_return = get_args(check_type)[1]
    if not is_type_compatible(check_return, return_type):
        return False
    for check_arg, function_arg in zip(check_args, function_args):
        if not is_type_compatible(function_arg, check_arg):
            return False
    return True


def _check_function(function: Callable, function_type: object):
    """Prüft ein Funktionsobjekt"""
    expected_args = get_args(function_type)[0]
    expected_return = get_args(function_type)[1]
    signature = inspect.signature(function)
    if (
        signature.return_annotation is not signature.empty
        and not is_type_compatible(
            expected_return, signature.return_annotation
        )
    ):
        return False
    for check_arg, expected_arg in zip(
        signature.parameters.values(), expected_args
    ):
        if check_arg.kind in [check_arg.VAR_KEYWORD, check_arg.VAR_POSITIONAL]:
            warn("Can't check Callables with a variadic number of arguments!")
            return True
        if check_arg.annotation != check_arg.empty and not is_type_compatible(
            expected_arg, check_arg.annotation
        ):
            return False
    return True


def is_type_compatible(check_type: object, base_type: object):
    """Hilfsmethode, um Typen auf kompabilität zu übeprüfen."""
    base_type = ALIASES.get(
        base_type, base_type
    )  # Falls es einen einfacheren Typ gibt, nehmen wir den
    check_type = ALIASES.get(
        check_type, check_type
    )  # Falls es einen einfacheren Typ gibt, nehmen wir den
    base_origin = get_origin(base_type)
    base_args = get_args(base_type)
    check_origin = get_origin(check_type)
    check_args = get_args(check_type)
    type_correct = False
    if (
        base_origin in UNPACK_TYPES
    ):  # Diese Typen wirken als Hülle um den eigentlichen Typ...
        return is_type_compatible(
            check_type, base_args[0]
        )  # ...also entpacken wir den Typ
    if (
        check_origin in UNPACK_TYPES
    ):  # Diese Typen wirken als Hülle um den eigentlichen Typ...
        return is_type_compatible(
            check_args[0], base_type
        )  # ...also entpacken wir den Typ
    if is_typeddict(
        base_type
    ):  # Prüft auf typisierte Dictionary, die etwas komplizierter als der Standardfall sind.
        # Diese Überprüfung muss vor "if not args" erfolgen, da TypedDicts keine Typparameter tragen
        type_correct = _compatible_typeddict(check_type, base_type)
    elif base_origin in (
        Union,
        UnionType,
    ):  # Prüft auf Typen mit mehreren Optionen
        type_correct = _compatible_union(check_type, base_type)
    elif check_origin in (Union, UnionType):
        type_correct = True
        for option in check_args:
            if not is_type_compatible(option, base_type):
                type_correct = False
                break
    elif base_origin is Literal:
        type_correct = False  # Nein, der Typ ist nicht korrekt
    elif check_origin is Literal:
        type_correct = True
        for option in check_args:
            if not check_type(option, base_type):
                type_correct = False
                break
    elif base_origin is None:  # Das ist ein Basistyp ohne weitere Hinweise...
        if check_origin is None:
            type_correct = issubclass(check_type, base_type)
        else:
            type_correct = False
    elif not issubclass(
        check_type, base_origin
    ):  # Prüft Basistypen mit weiteren Typhinweisen
        type_correct = True
        for check_arg in check_args:
            if not is_type_compatible(check_arg, Union[*base_args]):
                type_correct = False
                break
    elif base_origin is tuple:  # Positionsbasierter Check
        type_correct = _compatible_tuple(check_type, base_type)
    elif not base_args:
        type_correct = issubclass(
            check_type, base_type
        )  # Diese Überprüfung sollte safe sein
    elif base_origin is Callable:
        type_correct = _compatible_function(
            check_type, base_args[0], base_args[1]
        )
    return type_correct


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
            - NotReqired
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
    elif origin is Callable:
        type_correct = _check_function(_object, _type)
    else:
        warn(f"Unsupported type check for '{_type}' type")
        return True
    return type_correct


def enforce_typing[Args, Return](
    function: Callable[Args, Return],
) -> Callable[Args, Return]:
    """Nimmt eine Funktion und erzwingt ihre Argumenttypisierung"""
    signature = inspect.signature(function)
    parameters = signature.parameters.values()

    @wraps(
        function
    )  # Lässt die neue Funktion "wrapper" wie die alte Funktion wirken
    def wrapper(*args, **kwargs) -> Return:
        nonlocal function, parameters  # Macht "function" und "parameter" auch hier verfügbar
        args_iter = iter(args)
        iter_finished = False
        function_name = function.__name__
        kwargs_copy = kwargs.copy()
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
                    if parameter.name in kwargs:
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
                if parameter.name in kwargs:
                    param_value = kwargs[parameter.name]
                    del kwargs_copy[parameter.name]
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
                if not parameter.name in kwargs:
                    if parameter.default != parameter.empty:
                        param_value = parameter.default
                    else:
                        raise TypeError(
                            f"{function_name}() missing required keyword-only"
                            f" argument: '{parameter.name}'"
                        )
                else:
                    param_value = kwargs[parameter.name]
                    del kwargs_copy[parameter.name]
            elif kind == inspect.Parameter.VAR_KEYWORD:
                param_value = kwargs_copy
                kwargs_copy = {}
            param_type = parameter.annotation
            if param_type != parameter.empty:
                if not check_type(param_value, param_type):
                    raise TypeError(
                        f"{function_name}() expected argument '{parameter.name}'"
                        f" with type '{param_type}', but got '{type(param_value)}'"
                    )
        if kwargs_copy:
            arg = list(kwargs_copy.keys())[
                0
            ]  # Holt sich den ersten zusätzlichen Wert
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
        return function(*args, **kwargs)

    return wrapper
