"""What each pandas format keeps when a frame is recorded and loaded."""

import numpy as np
import pandas as pd
import pyarrow as pa
import pytest

from ditto import recorders


FORMATS = ["pandas.parquet", "pandas.json", "pandas.csv"]


def _round_trip(name: str, frame: pd.DataFrame) -> pd.DataFrame:
    recorder = recorders.get(name)
    return recorder.loads(recorder.dumps(frame))


@pytest.mark.parametrize("name", FORMATS)
def test_float_precision_and_null_positions(name: str) -> None:
    frame = pd.DataFrame({"rate": [None, 1.23e-12, 1.0000000000123, None, 0.0]})
    expected = frame
    if name == "pandas.json":
        # Table JSON rounds to ten decimal places (#195).
        expected = pd.DataFrame({"rate": [None, 0.0, 1.0, None, 0.0]})

    pd.testing.assert_frame_equal(_round_trip(name, frame), expected, check_exact=True)


@pytest.mark.parametrize("name", FORMATS)
def test_null_and_empty_string(name: str) -> None:
    frame = pd.DataFrame({"label": [None, "", "a", None, "b"]})
    missing = None if name == "pandas.parquet" else np.nan
    empty = np.nan if name == "pandas.csv" else ""
    expected = pd.DataFrame({"label": [missing, empty, "a", missing, "b"]})

    pd.testing.assert_frame_equal(_round_trip(name, frame), expected)


@pytest.mark.parametrize("name", FORMATS)
def test_empty_frame_schema(name: str) -> None:
    frame = pd.DataFrame({
        "rate": pd.Series(dtype="float64"),
        "count": pd.Series(dtype="int64"),
    })
    expected = frame.astype(object) if name == "pandas.csv" else frame

    pd.testing.assert_frame_equal(
        _round_trip(name, frame),
        expected,
        check_index_type=False if name == "pandas.csv" else "equiv",
    )


def test_parquet_stringifies_mixed_column_names_and_numeric_index_name() -> None:
    frame = pd.DataFrame(
        [[1, 2, 3]], columns=["a", 0, 1.5], index=pd.Index([1], name=7)
    )
    expected = frame.rename(columns=str).rename_axis("7")

    with pytest.warns(UserWarning, match="roundtrip"):
        actual = _round_trip("pandas.parquet", frame)

    pd.testing.assert_frame_equal(actual, expected)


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
