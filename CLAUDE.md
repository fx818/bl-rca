# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

This is a Root Cause Analysis (RCA) data project. The primary artifact is `data.xlsx` — a single Excel workbook containing the analysis data.

## Working with the Data

To inspect or process the workbook programmatically, use Python:

```bash
pip install pandas openpyxl
python - <<'EOF'
import pandas as pd
xl = pd.ExcelFile("data.xlsx")
print(xl.sheet_names)
EOF
```

To read a specific sheet:

```python
import pandas as pd
df = pd.read_excel("data.xlsx", sheet_name="SheetName")
print(df.head())
```

## Notes

- No build system, test suite, or lint configuration exists in this repo.
- All analysis is contained within `data.xlsx`.
