#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Tools zur Serialisierung
"""

from abc import ABC, abstractmethod
import base64
from collections.abc import Callable
from typing import Union, Self

_serializables: dict[str, type] = {}
_special_methods: dict[
    str, tuple[Callable[[object], bytes], Callable[[bytes], object]]
] = {}


PRIMITIVES = [int, str, bytes, float, type(None)]
type Primitive = Union[*PRIMITIVES]


type TreePart = list[Union[Tree, bytes]]
type Tree = tuple[bytes, TreePart]


class Serializable(ABC):
    """Markerklasse für serialisierbare Objekte"""

    @abstractmethod
    def serialize(self) -> bytes:
        """Serialisiert das Objekt"""

    @classmethod
    @abstractmethod
    def deserialize(cls, data: TreePart) -> Self:
        """Deserialisiert das Objekt"""

    def __init_subclass__(cls):
        super().__init_subclass__()
        _serializables[cls.__name__] = cls


def _generate_tree(data: bytes) -> Tree:
    """Parst serialisierte Daten in eine Baumstruktur:
    b"list(list(str(1), int(2)), bytes(3))"
                     ↓
    (b"list", [(b"list", [(b"str", [b"1"]), (b"int", [b"2"])]), (b"bytes", [b"3"])])
    """
    if not data.endswith(b")") or data.count(b"(") != data.count(b")"):
        raise ValueError("Can't parse data")
    data = data[:-1]
    parenthesis = data.find(b"(")
    node_name = data[:parenthesis]
    node_values = []
    data = data[parenthesis + 1 :]
    while b")" in data:
        next_rparenthesis = data.find(b")")
        next_lparenthesis = data.find(b"(")
        while (
            next_lparenthesis := data.find(b"(", next_lparenthesis + 1)
        ) < next_rparenthesis:
            next_rparenthesis = data.find(b")", next_rparenthesis + 1)
        if next_rparenthesis == -1:  # Es gibt nur ein Element
            node_values.append(_generate_tree(data))
            data = b""
            break
        else:
            inner = data[: next_rparenthesis + 1]
            if b"(" in inner:
                node_values.append(_generate_tree(inner))
            else:
                node_values.append(inner[:-1])  # Einzelner Wert
        data = data[next_rparenthesis + 1 :]
        if data.startswith(b","):
            data = data[1:]
        data = data.strip()
    if data:
        node_values.append(data)
    return (node_name, node_values)


def _serialize_primitive(primitive: Primitive) -> bytes:
    """Serialisiert Primitive wie int"""
    if primitive is None:
        return b'None'
    if isinstance(primitive, bytes):
        return base64.b64encode(primitive)
    if isinstance(primitive, str):
        return base64.b64encode(primitive.encode("utf-8"))
    if isinstance(primitive, (int, float)):
        return base64.b64encode(str(primitive).encode("utf-8"))


def _deserialize_primitive(data: Tree) -> Primitive:
    if not len(data[1]) == 1:
        raise ValueError("Invalid data")
    target = _serializables[data[0].decode("utf-8")]
    if data[1][0] == b"None":
        return None
    data = base64.b64decode(data[1][0])  # Primitive haben nur ein Argument
    if target in (int, float):
        return target(data)
    if target is bytes:
        return data
    if target is str:
        return data.decode("utf-8")
    raise ValueError(f"Invalid primitive class: {target}")


for primitive in PRIMITIVES:
    _serializables[primitive.__name__] = primitive
    _special_methods[primitive.__name__] = (
        _serialize_primitive,
        _deserialize_primitive,
    )
del primitive


def _serialize_tuple(_tuple: tuple) -> bytes:
    out = b""
    for element in _tuple:
        if out:
            out += b", "
        out += serialize(element)
    return out


def _deserialize_tuple(data: Tree) -> tuple:
    elements = data[1]
    out = ()
    for element in elements:
        out = out + (deserialize_tree(element),)
    return out


_serializables["tuple"] = tuple
_special_methods["tuple"] = (_serialize_tuple, _deserialize_tuple)


def _serialize_list(_list: list) -> bytes:
    return _serialize_tuple(tuple(_list))


def _deserialize_list(data: TreePart) -> list:
    return list(_deserialize_tuple(data))


_serializables["list"] = list
_special_methods["list"] = (_serialize_list, _deserialize_list)


def _serialize_set(_set: set) -> bytes:
    out = b""
    for element in _set:
        if out:
            out += b", "
        out += serialize(element)
    return out


def _deserialize_set(data: Tree):
    out = set()
    for element in data[1]:
        out.add(deserialize_tree(element))
    return out


_serializables["set"] = set
_special_methods["set"] = (_serialize_set, _deserialize_set)


def _serialize_frozenset(_set: frozenset) -> bytes:
    out = b""
    for element in _set:
        if out:
            out += b", "
        out += serialize(element)
    return out


def _deserialize_frozenset(data: Tree) -> frozenset:
    return frozenset(_deserialize_set(data))


_serializables["frozenset"] = frozenset
_special_methods["frozenset"] = (_serialize_frozenset, _deserialize_frozenset)


def _serialize_dict(_dict: dict) -> bytes:
    out = b""
    for key, value in _dict.items():
        if out:
            out += b"), tuple("
        else:
            out = b"tuple("
        out += serialize(key)
        out += b", "
        out += serialize(value)
    if out:
        out += b")"
    return out


def _deserialize_dict(data: Tree) -> dict:
    out = {}
    tuples = data[1]
    for _tuple in tuples:
        elements = _deserialize_tuple(_tuple)
        if not len(elements) == 2:
            raise ValueError("Invalid data")
        out[elements[0]] = elements[1]
    return out


_serializables["dict"] = dict
_special_methods["dict"] = (_serialize_dict, _deserialize_dict)


def serialize(element: object) -> bytes:
    """Serialisiert ein Objekt"""
    class_name = type(element).__name__
    if class_name in _special_methods:
        data = _special_methods[class_name][0](element)
    elif isinstance(element, Serializable):
        data = element.serialize()
    else:
        raise TypeError(f"Can't serialize object of type '{class_name}'")
    return class_name.encode("utf-8") + b"(" + data + b")"


def deserialize_tree(tree: Tree) -> object:
    """Nimmt ein durch _generate_tree erstellten Baum und deserialisiert ihn."""
    if not len(tree) == 2:
        raise ValueError("Invalid data")
    class_name = tree[0].decode("utf-8")
    if class_name not in _serializables:
        raise ValueError(f"Unrecognized class: '{class_name}'")
    if class_name in _special_methods:
        return _special_methods[class_name][1](tree)
    return _serializables[class_name].deserialize(tree)


def deserialize(data: bytes) -> object:
    """Deserialisiert ein Objekt"""
    if not isinstance(data, bytes):
        raise TypeError(f"Expected bytes, got {type(data)}")
    tree = _generate_tree(data)
    return deserialize_tree(tree)
