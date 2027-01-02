"""What each pandas format keeps when a frame is recorded and loaded."""

import io

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from ditto import recorders


def _round_trip(name: str, frame: pd.DataFrame) -> pd.DataFrame:
    recorder = recorders.get(name)
    return recorder.loads(recorder.dumps(frame))


FORMATS = ("pandas.parquet", "pandas.json", "pandas.csv")


def test_parquet_preserves_precision_when_rates_are_adjacent_floats() -> None:
    """Parquet keeps adjacent floating-point rates distinct."""
    expected = pd.DataFrame({
        "rate": [1.23e-12, 1.0000000000123, 0.0, 0.3, 0.30000000000000004]
    })

    actual = _round_trip("pandas.parquet", expected)

    pd.testing.assert_frame_equal(actual, expected, rtol=1e-16, atol=0.0)


def test_csv_loses_precision_when_rates_are_adjacent_floats() -> None:
    """CSV reads the next float above 0.3 back as 0.3."""
    frame = pd.DataFrame({
        "rate": [1.23e-12, 1.0000000000123, 0.0, 0.3, 0.30000000000000004]
    })

    actual = _round_trip("pandas.csv", frame)

    expected = pd.DataFrame({"rate": [1.23e-12, 1.0000000000123, 0.0, 0.3, 0.3]})
    pd.testing.assert_frame_equal(actual, expected, rtol=1e-16, atol=0.0)


def test_json_rounds_when_rates_exceed_ten_decimal_places() -> None:
    """Table JSON rounds rates to ten decimal places (#195)."""
    frame = pd.DataFrame({"rate": [1.23e-12, 1.0000000000123, 0.0]})

    actual = _round_trip("pandas.json", frame)

    expected = pd.DataFrame({"rate": [0.0, 1.0, 0.0]})
    pd.testing.assert_frame_equal(actual, expected, check_exact=True)


@pytest.mark.parametrize("name", FORMATS)
def test_keeps_null_positions_when_rates_are_missing(name: str) -> None:
    """Missing rates stay in their original rows, distinct from zero."""
    expected = pd.DataFrame({"rate": [None, 1.5, 2.5, None, 0.0]})

    actual = _round_trip(name, expected)

    pd.testing.assert_frame_equal(actual, expected)


@pytest.mark.parametrize(
    ("name", "missing"), (("pandas.parquet", None), ("pandas.json", np.nan))
)
def test_distinguishes_empty_strings_when_labels_are_missing(
    name: str, missing: float | None
) -> None:
    """An empty label stays distinct from a missing label."""
    frame = pd.DataFrame({"label": [None, "", "a", None, "b"]})

    actual = _round_trip(name, frame)

    expected = pd.DataFrame({"label": [missing, "", "a", missing, "b"]})
    pd.testing.assert_frame_equal(actual, expected)


def test_csv_reads_empty_strings_as_missing_when_loading_text() -> None:
    """CSV loads both empty and missing labels as missing values."""
    frame = pd.DataFrame({"label": [None, "", "a", None, "b"]})

    actual = _round_trip("pandas.csv", frame)

    expected = pd.DataFrame({"label": [np.nan, np.nan, "a", np.nan, "b"]})
    pd.testing.assert_frame_equal(actual, expected)


@pytest.mark.parametrize("name", ("pandas.parquet", "pandas.json"))
def test_preserves_column_types_when_frame_is_empty(name: str) -> None:
    """Numeric columns retain their types even without rows."""
    expected = pd.DataFrame({
        "rate": pd.Series(dtype="float64"),
        "count": pd.Series(dtype="int64"),
    })

    actual = _round_trip(name, expected)

    pd.testing.assert_frame_equal(actual, expected)


def test_csv_infers_object_columns_when_frame_is_empty() -> None:
    """CSV infers the object type for every column without values."""
    frame = pd.DataFrame({
        "rate": pd.Series(dtype="float64"),
        "count": pd.Series(dtype="int64"),
    })

    actual = _round_trip("pandas.csv", frame)

    expected = frame.astype(object)
    pd.testing.assert_frame_equal(actual, expected, check_index_type=False)


@pytest.mark.parametrize(
    ("columns", "index"),
    [
        (["a", 0, 1.5, True], pd.RangeIndex(1)),
        (["3", 3], pd.Index([5], name=3)),
        (["a"], pd.Index([5], name=0)),
        (["a"], pd.Index([5], name=1.5)),
        (["a", (2, "x")], pd.MultiIndex.from_tuples([(5, 6)], names=[0, True])),
        (pd.Index(["a", 0], name=5), pd.RangeIndex(1)),
        (["a"], pd.RangeIndex(1, name=("group", 1))),
        (
            ["a"],
            pd.MultiIndex.from_tuples([(5, 6)], names=["__ditto_index_1__", 0]),
        ),
    ],
)
def test_parquet_preserves_mixed_labels_and_numeric_index_names(
    columns: list | pd.Index, index: pd.Index
) -> None:
    expected = pd.DataFrame([range(len(columns))], columns=columns, index=index)
    frame = expected.copy()
    actual = _round_trip("pandas.parquet", frame)
    pd.testing.assert_frame_equal(actual, expected)
    pd.testing.assert_frame_equal(frame, expected)
    for got, want in (
        (actual.columns, expected.columns),
        (actual.index.names, expected.index.names),
    ):
        assert list(got) == list(want)
        assert [type(n) for n in got] == [type(n) for n in want]


@pytest.mark.parametrize(
    "columns", [["a", None], [1, 2], [1.5, 2.5], ["a", "b"], ["a", np.nan]]
)
def test_parquet_keeps_unaffected_snapshot_bytes(columns: list) -> None:
    frame = pd.DataFrame([[1, 2]], columns=columns, index=pd.RangeIndex(1, name=0))
    raw = recorders.get("pandas.parquet").dumps(frame)
    assert raw == frame.to_parquet()
    assert b"ditto" not in (pq.read_schema(io.BytesIO(raw)).metadata or {})


def test_parquet_preserves_multiindex_columns() -> None:
    """MultiIndex columns use pandas' own metadata without a ditto marker."""
    columns = pd.MultiIndex.from_tuples(
        [("group", "a"), ("group", "b")], names=["group", "metric"]
    )
    frame = pd.DataFrame([[1, 2]], columns=columns)
    recorder = recorders.get("pandas.parquet")
    raw = recorder.dumps(frame)

    assert raw == frame.to_parquet()
    pd.testing.assert_frame_equal(recorder.loads(raw), frame)


def test_parquet_defers_to_pandas_for_an_axis_with_an_unsupported_label() -> None:
    """One unsupported label prevents restoring all labels on that axis."""
    frame = pd.DataFrame([[1, 2, 3]], columns=["a", 0, pd.Timestamp("2020-01-01")])
    recorder = recorders.get("pandas.parquet")
    raw = recorder.dumps(frame)
    native = frame.to_parquet()

    assert raw == native
    pd.testing.assert_frame_equal(
        recorder.loads(raw), pd.read_parquet(io.BytesIO(native))
    )


@pytest.mark.parametrize(
    "column",
    [[1 + 2j], [1, "a"]],
    ids=["complex", "mixed-object"],
)
def test_parquet_cannot_write_a_column_arrow_cannot_represent(column: list) -> None:
    """Parquet raises rather than writing a column with no Arrow type."""
    frame = pd.DataFrame({"c": column})

    with pytest.raises(pa.ArrowException):
        recorders.get("pandas.parquet").dumps(frame)


def test_parquet_reads_tuple_cells_back_as_arrays() -> None:
    """Parquet loads a cell holding a tuple back as a NumPy array."""
    frame = pd.DataFrame({"t": [(1, 2)]})

    actual = _round_trip("pandas.parquet", frame)["t"].iloc[0]

    assert isinstance(actual, np.ndarray)
