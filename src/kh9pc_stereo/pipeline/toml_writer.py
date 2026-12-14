"""Commented TOML rendering of a configuration model, adapted from aspy (aspy/config/writer.py)."""

import textwrap

import tomlkit
from pydantic import BaseModel
from pydantic_core import to_jsonable_python
from tomlkit.items import Table

MAX_LINE_LENGTH = 100


def model_to_toml(model: BaseModel, header: str, exclude: set[str] = frozenset()) -> str:
    """Render a model as a TOML document where each key is followed by its field description as a comment.

    :param model: model to render, nested models becoming tables
    :param header: comment at the top of the document
    :param exclude: names of the fields of `model` to leave out
    :return: the TOML text
    """
    document = tomlkit.document()
    _add_comment(document, header)
    document.add(tomlkit.nl())
    _fill(document, model, exclude)
    return tomlkit.dumps(document)


def _add_comment(container: tomlkit.TOMLDocument | Table, text: str) -> None:
    """Add `text` as comment lines, rewrapped."""
    for line in textwrap.wrap(" ".join(text.split()), MAX_LINE_LENGTH - 2):
        container.add(tomlkit.comment(line))


def _fill(container: tomlkit.TOMLDocument | Table, model: BaseModel, exclude: set[str] = frozenset()) -> None:
    """Add the fields of a model to a TOML container, recursing into nested models."""
    for name, field in type(model).model_fields.items():
        if name in exclude:
            continue
        value = getattr(model, name)
        # Inline comments can't span lines
        description = " ".join((field.description or "").split())
        if value is None:
            # TOML has no null: a commented-out key reloads as the field's None default
            container.add(tomlkit.comment(f"{name} =  # {description}" if description else f"{name} ="))
            continue
        if isinstance(value, BaseModel):
            item = tomlkit.table()
            _fill(item, value)
        else:
            item = tomlkit.item(to_jsonable_python(value))
        if description:
            item.comment(description)
        container.add(name, item)
