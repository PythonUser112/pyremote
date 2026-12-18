#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Hilfskalsse 'Struct' und 'StructInstance', die technisch wie typing.TypedDict funktionieren,
aber einen Laufzeit-Typcheck nutzen.
"""

from sys import version_info

MINPYVER = (3, 10, 0)  # Legt fest, welche Python-Version benutzt werden muss

if version_info < MINPYVER:  # Verhindert Kompabilitätsprobleme
    raise ImportError(
        f"Module '{__name__}' requires at least Python Version '{MINPYVER}'"
    )

from collections.abc import (
    Mapping,
    Sequence,
)  # Andere Typen, die wir noch erkennen können sollten

from copy import deepcopy

from typing import (
    Annotated,
    Any,
    ClassVar,
    Dict,
    Final,
    List,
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
        raise TypeError(f"Unsupported type check for '{_type}' type")
    return type_correct


class StructInstance:
    """Klasse für Instanzen von strukturierten Daten"""

    __slots__ = (
        "_fields",
        "_name",
    )  # Optimiert den Speicherverbrauch
    _fields: Dict[str, List[Union[type, Any]]]
    _name: str

    def __init__(self, _name, fields_with_types, fields_with_values):
        super().__setattr__(
            "_name", _name
        )  # Verhindert einen Fehler wegen konstanten Feldern
        super().__setattr__("_fields", {})
        filled_values = []
        for field_name, field_value in fields_with_values.items():
            # Existiert das Feld?
            if not field_name in fields_with_types:
                raise AttributeError(
                    f"Struct {_name} has no attribute {field_name}"
                )
            # Typcheck
            needed_type = fields_with_types[field_name]
            if not check_type(field_value, needed_type):
                raise TypeError(
                    f"Expected type '{str(needed_type)}', "
                    f"got '{field_value.__class__.__name__}'"
                )
            filled_values.append(field_name)
            self._fields[field_name] = [
                fields_with_types[field_name],
                field_value,
            ]
        # Stellt sicher, dass das Struct vollständig befüllt ist
        if set(filled_values) != set(fields_with_types):
            raise TypeError("Not all fields were filled!")

    def __getitem__(self, item: str) -> Any:
        if item in self._fields:
            return self._fields[item][1]
        raise AttributeError(
            f"'{self._name}' struct has no attribute '{item}'"
        )

    def __setitem__(self, item: str, value: Any):
        if item not in self._fields:
            raise AttributeError(
                f"'{self._name}' struct has no attribute '{item}'"
            )
        if not check_type(value, self._fields[item][0]):  # Prüft die typen
            if get_args(self._fields[item][0]):
                raise TypeError(
                    f"Expected type '{str(self._fields[item][0])}', "
                    f"got '{value.__class__.__name__}'"
                )
            raise TypeError(
                f"Expected type '{self._fields[item][0].__name__}', "
                f"got '{value.__class__.__name__}'"
            )
        self._fields[item][1] = value

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):
            return super().__getattribute__(name)
        return self.__getitem__(name)

    def __setattr__(self, name: str, value: Any) -> Any:
        if name in ["_fields", "_name"]:  # Verhindert Überschreiben der Typen
            raise AttributeError(f"Cannot overwrite constant field '{name}'")
        self.__setitem__(name, value)

    def __eq__(self, other: Union["StructInstance", Any]):
        if not isinstance(other, StructInstance):
            return False
        return (
            other.get_name() == self._name
            and other.get_fields() == self._fields
        )

    def __repr__(self):  # Gibt die StructInstance lesbar aus
        fields_with_types = "{"
        fields_with_values = {}
        for field_name, [field_type, field_value] in self._fields.items():
            if get_args(field_type):
                fields_with_types += f"{field_name}: {str(field_type)}, "
            else:
                fields_with_types += f"{field_name}: {field_type.__name__}, "
            fields_with_values[field_name] = field_value
        return f"Struct('{self._name}', {fields_with_types}, {repr(fields_with_values)})"

    def get_name(self):
        """Gibt den Namen des zugrundeliegenden Structs zurück"""
        return self._name

    def get_fields(self):
        """Gibt das zugrundeliegende Feld-Dictionary zurück.
        Achtung: Dieses kann ohne Typchecks manipuliert werden!"""
        return self._fields


class Struct:
    """Klasse für strukturierte Daten"""

    __slots__ = (
        "_fields",
        "_name",
    )  # Optimiert den Speicherverbrauch
    _fields: Dict[str, type]
    _name: str

    def __new__(cls, *args, **kvargs) -> Union["Struct", StructInstance]:
        # Falls dies eine Subklasse ist, dann geben wir eine Instanz zurück.
        if getattr(cls, "_is_struct_subclass", False):
            return cls.__call__(cls, **kvargs)
        return super().__new__(cls)

    def __init__(self, _name: str = None, **fields: type):
        self._fields = fields
        self._name = _name

    def __call__(self, **fields_with_values):
        if hasattr(self, "_is_struct_subclass"):
            field_values = deepcopy(
                self._substruct_defaults
            )  # Sorgt dafür, dass zum Beispiel Dicts getrennt werden
            field_values.update(fields_with_values)
            return StructInstance(
                self._substruct_name,
                self._substruct_fields,
                field_values,
            )
        return StructInstance(self._name, self._fields, fields_with_values)

    def __init_subclass__(cls):
        cls._is_struct_subclass = True
        cls._substruct_fields = {}
        cls._substruct_defaults = {}
        for field, field_type in cls.__annotations__.items():
            cls._substruct_fields[field] = field_type
            if hasattr(cls, field):
                cls._substruct_defaults[field] = getattr(cls, field)
        cls._substruct_name = cls.__name__

    @classmethod
    def is_substruct(
        cls, instance: Union[object, StructInstance, "Struct"]
    ) -> bool:
        """Gibt zurück, ob instance eine Instanz dieser Structklasse ist"""
        if not hasattr(cls, "_is_struct_subclass"):
            raise TypeError("Can't check Substructs on non-class Structs!")
        if isinstance(instance, StructInstance):
            if not instance.get_name() == cls.__name__:
                return False
            if set(cls._substruct_fields.keys()) != set(
                instance._fields.keys()
            ):
                return False
            for field, field_type in cls._substruct_fields.items():
                if instance._fields.get(field, [None, None])[0] != field_type:
                    return False
            return True
        return (
            issubclass(type(instance), type(cls))
            and instance.get_name() == cls._substruct_name
            and instance._fields == cls._substruct_fields
        )

    def get_name(self):
        """Gibt den Namen des Structs zurück"""
        return self._name

    def __repr__(self):  # Gibt das Struct lesbar aus
        field_str = ""
        for field_name, field_type in self._fields.items():
            if field_str:
                field_str += ", "
            if get_args(field_type):
                field_str += f"{field_name} = {str(field_type)}"
            else:
                field_str += f"{field_name} = {field_type.__name__}"
        if not field_str:
            return f"Struct('{self._name}')"
        return f"Struct('{self._name}', {field_str})"
