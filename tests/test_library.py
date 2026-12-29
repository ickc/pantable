"""pantable as a library: its own representations, in process.

Unlike the rest of the suite, these tests use pantable's API to the AST
library it is built on (panflute), so they change with it.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from panflute import CodeBlock, convert_text

from pantable.ast import PanCodeBlock, PanTable, PanTableOption
from pantable.util import convert_texts, convert_texts_fast, eq_panflute_elems, parse_markdown_codeblock

from .conftest import GOLDEN


def to_markdown(elem) -> str:
    return convert_text(elem, input_format="panflute", output_format="markdown")


def to_native(elem) -> str:
    return convert_text(elem, input_format="panflute", output_format="native")


def read_table(path: Path):
    doc = convert_text(path.read_text(), input_format="native")
    # each file holds a single table
    assert len(doc) == 1
    return doc[0]


NATIVE = sorted((GOLDEN / "pantable2csvx").glob("*.native"))
# pantable leaves a code block with invalid YAML as is
CODEBLOCKS = sorted(p for p in (GOLDEN / "pantable").glob("*.md") if p.stem != "invalid_yaml")


def codeblock_round_trip(text: str) -> str:
    kwargs = parse_markdown_codeblock(text)
    return to_markdown(PanCodeBlock.from_yaml_filter(**kwargs).to_panflute_ast())


@pytest.mark.parametrize("path", CODEBLOCKS, ids=lambda p: p.stem)
def test_codeblock_idempotent(path: Path) -> None:
    """PanCodeBlock writes a code block that it reads back into the same code block."""
    once = codeblock_round_trip(path.read_text())
    assert once.strip() == codeblock_round_trip(once).strip()


@pytest.mark.parametrize("path", NATIVE, ids=lambda p: p.stem)
def test_table_identity(path: Path) -> None:
    """Table -> PanTable -> ... -> Table, through each of pantable's representations."""
    table = read_table(path)
    pan_table = PanTable.from_panflute_ast(table)
    # PanTableMarkdown
    pan_table_markdown = pan_table.to_pantablemarkdown()
    # PanCodeBlock
    pan_codeblock = pan_table_markdown.to_pancodeblock(fancy_table=True)
    tables = (
        pan_table.to_panflute_ast(),
        pan_table_markdown.to_pantable().to_panflute_ast(),
        pan_codeblock.to_pantablestr().to_pantable().to_panflute_ast(),
    )
    native = to_native(table)
    for table_idem in tables:
        assert to_native(table_idem) == native


@pytest.mark.parametrize("path", NATIVE, ids=lambda p: p.stem)
def test_pantablestr(path: Path) -> None:
    """PanTableStr, without markdown, is lossy: check that it runs."""
    pan_table_str = PanTable.from_panflute_ast(read_table(path)).to_pantablestr()
    pan_table_str.to_pancodeblock()
    pan_table_str.to_pantable()


TEXTS_1 = ["some **markdown** here", "and ~~some~~ other?"]
TEXTS_2 = [
    "some *very* intersting markdown [example]{#so_fancy}",
    """# Comical

Text

# Totally comical

Text""",
]
TEXTSS = [TEXTS_1, TEXTS_2, TEXTS_1 + TEXTS_2]


@pytest.mark.parametrize("texts", TEXTSS)
def test_convert_texts_markdown_to_panflute(texts: list[str]) -> None:
    assert eq_panflute_elems(convert_texts(texts), convert_texts_fast(texts))


@pytest.mark.parametrize("texts", TEXTSS)
def test_convert_texts_panflute_to_markdown(texts: list[str]) -> None:
    elems = convert_texts(texts)
    assert texts == convert_texts_fast(elems, input_format="panflute", output_format="markdown")


@pytest.mark.parametrize("markdown", [False, True])
@pytest.mark.parametrize("transpose", [None, False, True], ids=["default", "false", "true"])
@pytest.mark.parametrize(
    "data,expected",
    [
        ("Planet,Earth,Mars\nMoons,1,2\n", [["Planet", "Earth", "Mars"], ["Moons", "1", "2"]]),
        ("Planet,Earth,Mars\nMoons,1\n", [["Planet", "Earth", "Mars"], ["Moons", "1", ""]]),
    ],
    ids=["rectangular", "ragged"],
)
def test_csv_transpose(data: str, expected: list[list[str]], transpose: bool | None, markdown: bool) -> None:
    options = {"markdown": markdown}
    if transpose is not None:
        options["transpose"] = transpose
    table = PanCodeBlock.from_yaml_filter(data=data, options=options).to_pantablestr()
    expected_array = np.array(expected)
    if transpose:
        expected_array = expected_array.T
    np.testing.assert_array_equal(table.contents, expected_array)
    assert table.shape == expected_array.shape


def test_transpose_option() -> None:
    options = PanTableOption.from_kwargs(transpose=True)
    assert options.kwargs == {"transpose": True}
    assert PanTableOption.from_kwargs(**options.kwargs) == options
    assert "transpose" not in PanTableOption().kwargs


@pytest.mark.parametrize("markdown", [False, True])
@pytest.mark.parametrize(
    "structure,expected_ms",
    [({}, [1, 0, 2, 0]), ({"ms": [0, 0, 3, 0]}, [0, 0, 3, 0]), ({"ms": [2, 0, 1, 0]}, [2, 0, 1, 0])],
    ids=["default-header", "no-header", "explicit-ms"],
)
def test_transpose_output_options(markdown: bool, structure: dict, expected_ms: list[int]) -> None:
    table = PanCodeBlock.from_yaml_filter(
        data="Planet,Earth,Mars\nMoons,1,2\n",
        element=CodeBlock(""),
        options={
            "transpose": True,
            "markdown": markdown,
            "ns-head": [1],
            "width": [0.25, 0.75],
            "alignment": "LR",
            "alignment-cells": "LR\nCD\nRL",
            **structure,
        },
    ).to_pantablestr()
    assert table.shape == (3, 2)
    np.testing.assert_array_equal(table.ms, expected_ms)
    np.testing.assert_array_equal(table.ns_head, [1])
    np.testing.assert_array_equal(table.spec.col_widths, [0.25, 0.75])
    assert table.spec.aligns.aligns_string == "LR"
    assert table.aligns.aligns_string == "LR\nCD\nRL"
    ast = table.to_pantable().to_panflute_ast()
    assert len(ast.head.content) == expected_ms[0]
    assert ast.colspec == [("AlignLeft", 0.25), ("AlignRight", 0.75)]


@pytest.mark.parametrize("markdown", [False, True])
def test_transpose_include(tmp_path: Path, markdown: bool) -> None:
    path = tmp_path / "table.csv"
    path.write_text("Planet;Earth;Mars\nMoons;1;2\n")
    table = PanCodeBlock.from_yaml_filter(
        data="ignored",
        options={"include": str(path), "csv-kwargs": {"delimiter": ";"}, "transpose": True, "markdown": markdown},
    ).to_pantablestr()
    np.testing.assert_array_equal(table.contents, [["Planet", "Moons"], ["Earth", "1"], ["Mars", "2"]])


def test_transpose_before_markdown_spans() -> None:
    table = PanCodeBlock.from_yaml_filter(
        data='"(2,1)\n**Planet**",Earth,Mars\nMoons,1,2\n',
        element=CodeBlock(""),
        options={"transpose": True, "markdown": True, "ms": [0, 0, 3, 0]},
    ).to_pantablestr()
    assert table.shape == (3, 2)
    np.testing.assert_array_equal(table.cells.shape_at(0, 0), (2, 1))
    assert table.contents[0, 0] == "**Planet**"
    assert "Strong" in to_native(table.to_pantable().to_panflute_ast())
