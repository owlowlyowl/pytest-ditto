"""What each pyarrow format keeps, as the plugin's documentation states it."""

import datetime
import decimal

import pyarrow as pa
import pytest

from ditto import recorders


def _round_trip(name: str, table: pa.Table) -> pa.Table:
    recorder = recorders.get(name)
    return recorder.loads(recorder.dumps(table))


FORMATS = ["pyarrow.parquet", "pyarrow.feather", "pyarrow.csv"]


@pytest.mark.parametrize("name", FORMATS)
def test_float_precision_and_null_positions(name: str) -> None:
    table = pa.table({
        "rate": [None, 1.23e-12, 1.0000000000123, None, 0.0],
        "count": [1, 2, 3, 4, 5],
    })

    assert _round_trip(name, table).equals(table)


@pytest.mark.parametrize("name", FORMATS)
def test_empty_table_schema(name: str) -> None:
    table = pa.schema([("rate", pa.float64()), ("count", pa.int64())]).empty_table()
    expected = pa.table({"rate": [], "count": []}) if name == "pyarrow.csv" else table

    assert _round_trip(name, table).equals(expected)


TIME32_S = pa.array([datetime.time(1, 2, 3)], pa.time32("s"))
TIMESTAMP_S = pa.array([1], pa.timestamp("s"))
DATE64 = pa.array([datetime.date(2024, 1, 1)], pa.date64())


@pytest.mark.parametrize(
    "column",
    [TIME32_S, TIMESTAMP_S, DATE64],
    ids=["time32-s", "timestamp-s", "date64"],
)
def test_feather_keeps_a_type_parquet_coerces(column: pa.Array) -> None:
    """Feather loads back a column type that parquet has no exact equivalent for."""
    table = pa.table({"c": column})

    actual = _round_trip("pyarrow.feather", table)

    assert actual.equals(table)


@pytest.mark.parametrize(
    ("column", "expected"),
    [
        (TIME32_S, pa.time32("ms")),
        (TIMESTAMP_S, pa.timestamp("ms")),
        (DATE64, pa.date32()),
    ],
    ids=["time32-s", "timestamp-s", "date64"],
)
def test_parquet_coerces_a_type_it_has_no_exact_equivalent_for(
    column: pa.Array, expected: pa.DataType
) -> None:
    """Parquet loads second-resolution times as milliseconds and date64 as date32."""
    actual = (
        _round_trip("pyarrow.parquet", pa.table({"c": column})).schema.field(0).type
    )

    assert actual == expected


@pytest.mark.parametrize("name", ["pyarrow.parquet", "pyarrow.feather"])
def test_binary_formats_keep_schema_metadata(name: str) -> None:
    """Parquet and feather load back a table's schema metadata."""
    table = pa.table({"a": [1]}).replace_schema_metadata({b"source": b"test"})

    actual = _round_trip(name, table).schema.metadata

    expected = {b"source": b"test"}
    assert actual == expected


@pytest.mark.parametrize(
    ("column", "expected"),
    [
        pytest.param(pa.array([1], pa.int8()), pa.int64(), id="int8"),
        pytest.param(pa.array([1.5], pa.float32()), pa.float64(), id="float32"),
        pytest.param(
            pa.array([decimal.Decimal("1.10")], pa.decimal128(5, 2)),
            pa.float64(),
            id="decimal128",
        ),
        pytest.param(
            pa.array(["a"], pa.large_string()), pa.string(), id="large_string"
        ),
    ],
)
def test_csv_widens_a_narrow_or_specialised_type(
    column: pa.Array, expected: pa.DataType
) -> None:
    """CSV infers types again on load, widening narrow and specialised ones."""
    actual = _round_trip("pyarrow.csv", pa.table({"c": column})).schema.field(0).type

    assert actual == expected


def test_csv_reads_a_number_like_string_back_as_a_number() -> None:
    """CSV loads the string "001" back as the integer 1."""
    table = pa.table({"code": ["001"]})

    actual = _round_trip("pyarrow.csv", table).column("code").to_pylist()

    expected = [1]
    assert actual == expected


@pytest.mark.parametrize("name", FORMATS)
def test_null_and_empty_string(name: str) -> None:
    table = pa.table({"count": [1, 2, 3, 4, 5], "label": [None, "", "a", None, "b"]})
    expected = table
    if name == "pyarrow.csv":
        expected = pa.table({"count": [1, 2, 3, 4, 5], "label": ["", "", "a", "", "b"]})

    assert _round_trip(name, table).equals(expected)


def test_csv_cannot_write_a_list_column() -> None:
    """CSV raises rather than writing a list column."""
    table = pa.table({"c": [[1], [2, 3]]})

    with pytest.raises(pa.ArrowInvalid):
        recorders.get("pyarrow.csv").dumps(table)


@pytest.mark.parametrize(
    "values",
    [[1, None, 3], [None, 1, None, None, 3, None], [None, None]],
    ids=["middle", "edges-and-consecutive", "all-null"],
)
def test_csv_keeps_null_rows_in_a_single_column_table(
    values: list[int | None],
) -> None:
    """CSV preserves each null row in its original position."""
    table = pa.table({"a": values})

    actual = _round_trip("pyarrow.csv", table)

    assert actual.equals(table)
