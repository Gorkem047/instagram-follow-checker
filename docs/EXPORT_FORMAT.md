# Instagram Export Format

This document describes the expected Instagram data-export shape without including any personal data.

## Folder

Place downloaded relationship export files under a local, untracked folder named:

```text
instagram_export/
```

## Files Used

The script reads:

- `following.html` or `following.json`
- `followers_*.html` or `followers_*.json`
- `pending_follow_requests.html` or `pending_follow_requests.json`
- `removed_suggestions.html` or `removed_suggestions.json`

HTML is preferred when both HTML and JSON are present.

## Normalized Output Columns

Every parsed item becomes:

```text
username
href
timestamp
date_readable
source_file
category
```

Generated CSV reports use the same columns.

All sample names in this repository are placeholders.
