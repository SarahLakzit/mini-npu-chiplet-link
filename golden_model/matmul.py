"""Exact integer matrix multiplication for the Mini-NPU golden model."""


def _validate_matrix(matrix, name):
    """Return (rows, columns), or raise a useful error for invalid input."""
    if not isinstance(matrix, list):
        raise TypeError(f"{name} must be a two-dimensional list of integers")
    if not matrix:
        raise ValueError(f"{name} must not be empty")
    if not all(isinstance(row, list) for row in matrix):
        raise TypeError(f"every row of {name} must be a list")
    if not matrix[0]:
        raise ValueError(f"{name} must not contain empty rows")

    columns = len(matrix[0])
    for row_index, row in enumerate(matrix):
        if not row:
            raise ValueError(f"{name} row {row_index} is empty")
        if len(row) != columns:
            raise ValueError(
                f"{name} is ragged: row 0 has {columns} columns, "
                f"but row {row_index} has {len(row)}"
            )
        for column_index, value in enumerate(row):
            if not isinstance(value, int) or isinstance(value, bool):
                raise TypeError(
                    f"{name}[{row_index}][{column_index}] must be an integer"
                )
    return len(matrix), columns


def matmul(a, b):
    """Multiply A (M x K) by B (K x N) using exact Python integers.

    Each output element C[i][j] is the sum of all K products
    A[i][k] * B[k][j]. There is no rounding, saturation, overflow
    simulation, or quantization.
    """
    a_rows, a_columns = _validate_matrix(a, "A")
    b_rows, b_columns = _validate_matrix(b, "B")

    if a_columns != b_rows:
        raise ValueError(
            "Inner dimensions do not agree: "
            f"A has {a_columns} columns but B has {b_rows} rows"
        )

    result = []
    for i in range(a_rows):
        output_row = []
        for j in range(b_columns):
            total = 0
            for k in range(a_columns):
                total += a[i][k] * b[k][j]
            output_row.append(total)
        result.append(output_row)
    return result
