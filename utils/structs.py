#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Hilfskalsse 'Struct' und 'StructInstance', die technisch wie typing.TypedDict funktionieren,
aber einen Laufzeit-Typcheck nutzen.
"""

from copy import deepcopy
from typing import Any, Union, get_args

from .typesafety import check_type

class StructInstance:
    """Klasse für Instanzen von strukturierten Daten"""

    __slots__ = (
        "_fields",
        "_name",
    )  # Optimiert den Speicherverbrauch
    _fields: dict[str, list[Union[type, Any]]]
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
    _fields: dict[str, type]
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
