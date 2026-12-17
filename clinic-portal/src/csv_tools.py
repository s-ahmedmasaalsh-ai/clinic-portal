def safe_csv_cell(value):
    """Prevent text cells from being evaluated as spreadsheet formulas."""
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return f"'{value}"
    return value
