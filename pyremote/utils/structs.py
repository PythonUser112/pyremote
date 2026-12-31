#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Hilfskalsse 'Struct' und 'StructInstance', die technisch wie typing.TypedDict funktionieren,
aber einen Laufzeit-Typcheck nutzen.
"""

from copy import deepcopy
from typing import Any, Union, get_args

from .serialize import deserialize_tree, Serializable, serialize, Tree
from .typesafety import check_type


class Struct(Serializable):
    """Klasse für strukturierte Daten"""

    __slots__ = ()  # Optimiert den Speicherverbrauch

    _fields: dict[str, list[Union[type, Any]]] = {}
    _name: str = "Struct"

    def __init__(self, **fields_with_values):
        super().__setattr__("_fields", deepcopy(self._fields))
        for field_name, field_value in fields_with_values.items():
            if field_name not in self._fields:
                raise AttributeError(
                    f"Struct '{self._name}' has no field '{field_name}'"
                )
            self._fields[field_name] = [self._fields[field_name][0], None]
            self[field_name] = field_value  # Macht, dass ich den Typcheck
            # Nicht noch einmal schreiben muss
        for field_name, field_value in self._fields.items():
            if not len(field_value) == 2:
                raise TypeError(
                    f"Missing value for struct field '{field_name}'"
                )

    def __init_subclass__(cls):
        super().__init_subclass__()
        cls._fields = {}
        for field, field_type in cls.__annotations__.items():
            cls._fields[field] = [field_type]
            if hasattr(cls, field):
                cls._fields[field].append(getattr(cls, field))
        cls._name = cls.__name__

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
        if not check_type(value, self._fields[item][0]):  # Prüft die Typen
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
        return self.__getitem__(name)

    def __setattr__(self, name: str, value: Any) -> Any:
        if name in ["_fields", "_name"]:  # Verhindert Überschreiben der Typen
            raise AttributeError(f"Cannot overwrite constant field '{name}'")
        self.__setitem__(name, value)

    def __eq__(self, other: Union["Struct", Any]):
        if not isinstance(other, Struct):
            return False
        return (
            other.get_name() == self._name
            and other.get_fields() == self._fields
        )

    def __ne__(self, other: Union["Struct", Any]):
        return not self.__eq__(other)

    @classmethod
    def is_instance(cls, instance: Union[object, "Struct"]) -> bool:
        """Gibt zurück, ob instance eine Instanz dieser Structklasse ist"""
        if not isinstance(instance, Struct):
            return False
        if not instance.get_name() == cls._name:
            return False
        if set(cls._fields.keys()) != set(instance._fields.keys()):
            return False
        for field, field_type_and_default in cls._fields.items():
            if (
                instance._fields.get(field, [None])[0]
                != field_type_and_default[0]
            ):
                return False
        return True

    def serialize(self) -> bytes:
        values = {}
        for field, (_type, value) in self._fields.items():
            values[field] = value
        return serialize(values)

    @classmethod
    def deserialize(cls, tree: Tree) -> "Struct":
        return cls(**deserialize_tree(tree[1][0]))  # Deserialisiert die Felder

    def get_name(self):
        """Gibt den Namen des Structs zurück"""
        return self._name

    def get_fields(self):
        """Gibt das zugrundeliegende Feld-Dictionary zurück.
        Achtung: Dieses kann ohne Typchecks manipuliert werden!"""
        return self._fields

    def __repr__(self):  # Gibt die StructInstance lesbar aus
        return f"<{self._name}({self._fields})>"
