"""What each pandas format keeps when a frame is recorded and loaded."""

import numpy as np
import pandas as pd
import pyarrow as pa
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


def test_parquet_stringifies_labels_when_axes_include_numbers() -> None:
    """Parquet converts mixed column labels and the numeric index name to strings."""
    frame = pd.DataFrame(
        [[1, 2, 3]], columns=["a", 0, 1.5], index=pd.Index([1], name=7)
    )

    with pytest.warns(UserWarning, match="roundtrip"):
        actual = _round_trip("pandas.parquet", frame)

    expected = frame.rename(columns=str).rename_axis("7")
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
