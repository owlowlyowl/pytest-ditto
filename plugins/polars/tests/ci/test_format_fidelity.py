"""What each polars format keeps, as the plugin's documentation states it."""

import polars as pl
import pytest

from ditto import recorders


def _round_trip(name: str, frame: pl.DataFrame) -> pl.DataFrame:
    recorder = recorders.get(name)
    return recorder.loads(recorder.dumps(frame))


NARROW_TYPES = [
    pytest.param(pl.Series("c", [1.5], dtype=pl.Float32), pl.Float64, id="float32"),
    pytest.param(pl.Series("c", [1], dtype=pl.Int8), pl.Int64, id="int8"),
]


@pytest.mark.parametrize("name", ["polars.parquet", "polars.ipc"])
@pytest.mark.parametrize(
    "column",
    [
        pl.Series("c", [1.5], dtype=pl.Float32),
        pl.Series("c", [1], dtype=pl.Int8),
        pl.Series("c", ["001"]),
    ],
    ids=["float32", "int8", "number-like-string"],
)
def test_binary_formats_keep_a_column_type(name: str, column: pl.Series) -> None:
    """Parquet and IPC load back each column with its type and values."""
    frame = column.to_frame()

    actual = _round_trip(name, frame)

    assert actual.equals(frame)
    assert actual.schema == frame.schema


@pytest.mark.parametrize("name", ["polars.csv", "polars.ndjson"])
@pytest.mark.parametrize(("column", "expected"), NARROW_TYPES)
def test_text_formats_widen_a_narrow_type(
    name: str, column: pl.Series, expected: pl.DataType
) -> None:
    """CSV and NDJSON infer types again on load, widening narrow ones."""
    actual = _round_trip(name, column.to_frame()).schema["c"]

    assert actual == expected


def test_csv_reads_a_number_like_string_back_as_a_number() -> None:
    """CSV loads the string "001" back as the integer 1."""
    frame = pl.DataFrame({"code": ["001"]})

    actual = _round_trip("polars.csv", frame)["code"].to_list()

    expected = [1]
    assert actual == expected


def test_ndjson_keeps_a_number_like_string() -> None:
    """NDJSON loads the string "001" back as a string, since JSON quotes it."""
    frame = pl.DataFrame({"code": ["001"]})

    actual = _round_trip("polars.ndjson", frame)

    assert actual.equals(frame)


FORMATS = ("polars.parquet", "polars.ipc", "polars.csv", "polars.ndjson")


@pytest.mark.parametrize("name", FORMATS)
def test_preserves_precision_when_round_tripping_floats(name: str) -> None:
    """A lossless round trip must preserve even the last bit of each rate."""
    expected = pl.DataFrame({"rate": [1.23e-12, 1.0000000000123, 0.0]})

    actual = _round_trip(name, expected)

    assert actual.equals(expected)
    assert actual.schema == expected.schema


@pytest.mark.parametrize("name", FORMATS)
def test_keeps_null_positions_when_rates_are_missing(name: str) -> None:
    """Missing rates stay in their original rows, distinct from zero."""
    expected = pl.DataFrame({"rate": [None, 1.5, 2.5, None, 0.0]})

    actual = _round_trip(name, expected)

    assert actual.equals(expected)
    assert actual.schema == expected.schema


@pytest.mark.parametrize("name", FORMATS)
def test_distinguishes_empty_strings_when_labels_are_missing(name: str) -> None:
    """An empty label stays distinct from a missing label."""
    expected = pl.DataFrame({"label": [None, "", "a", None, "b"]})

    actual = _round_trip(name, expected)

    assert actual.equals(expected)
    assert actual.schema == expected.schema


@pytest.mark.parametrize("name", ("polars.parquet", "polars.ipc"))
def test_preserves_column_types_when_frame_is_empty(name: str) -> None:
    """Numeric columns retain their types even without rows."""
    expected = pl.DataFrame(schema={"rate": pl.Float64, "count": pl.Int64})

    actual = _round_trip(name, expected)

    assert actual.equals(expected)
    assert actual.schema == expected.schema


def test_csv_infers_string_columns_when_frame_is_empty() -> None:
    """CSV infers the string type for every column without values."""
    frame = pl.DataFrame(schema={"rate": pl.Float64, "count": pl.Int64})

    actual = _round_trip("polars.csv", frame)

    expected = pl.DataFrame(schema={"rate": pl.String, "count": pl.String})
    assert actual.equals(expected)
    assert actual.schema == expected.schema


def test_ndjson_raises_when_there_are_no_records() -> None:
    """NDJSON needs at least one record to infer a schema."""
    frame = pl.DataFrame(schema={"rate": pl.Float64, "count": pl.Int64})
    recorder = recorders.get("polars.ndjson")
    raw = recorder.dumps(frame)

    with pytest.raises(pl.exceptions.ComputeError):
        recorder.loads(raw)


def test_csv_keeps_null_rows_when_frame_has_one_column() -> None:
    """A null in the only column still occupies a row in CSV."""
    expected = pl.DataFrame({"count": [None, 1, None, None, 3, None]})

    actual = _round_trip("polars.csv", expected)

    assert actual.equals(expected)
