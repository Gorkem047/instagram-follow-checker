# Instagram Follow Checker

Privacy-first Python utility for checking Instagram follower/following relationships from a locally downloaded Instagram data export.

The script compares the accounts you follow with the accounts that follow you back, then writes local CSV/TXT reports. Real Instagram export files and generated reports are intentionally ignored by git.

## Privacy Notice

Do not commit your actual Instagram export or generated outputs.

This repository is designed to contain only:

- the parser/checker script
- documentation about the expected export format
- privacy-safe setup instructions

It should not contain follower names, usernames, profile links, timestamps from a personal export, or generated result files.

## What It Checks

The script can produce these local reports:

- `01_not_following_back`: accounts you follow that do not follow you back
- `02_you_do_not_follow_back`: accounts that follow you but you do not follow back
- `07_pending_follow_requests`: pending follow requests you sent
- `11_removed_suggestions`: removed/dismissed suggestions

Each report is written as both `.txt` and `.csv` under `outputs/`.

## Expected Local Folder Layout

Create this structure locally after downloading your Instagram data:

```text
instagram-follow-checker/
|-- instagram_check.py
|-- instagram_export/
|   |-- following.html
|   |-- followers_1.html
|   |-- pending_follow_requests.html
|   `-- removed_suggestions.html
`-- outputs/
```

The `instagram_export/` and `outputs/` folders are ignored by git.

## Supported Export Files

The script supports both HTML and JSON exports. If HTML files are present, it uses them first. If not, it falls back to JSON.

| Category | HTML files | JSON files | JSON key |
| --- | --- | --- | --- |
| Following | `following.html` | `following.json` | `relationships_following` |
| Followers | `followers_*.html` | `followers_*.json` | `relationships_followers` |
| Pending follow requests | `pending_follow_requests.html` | `pending_follow_requests.json` | `relationships_follow_requests_sent` |
| Removed suggestions | `removed_suggestions.html` | `removed_suggestions.json` | `relationships_dismissed_suggested_users` |

## Parsed Record Format

Internally, every Instagram relationship entry is normalized to this shape:

```text
username
href
timestamp
date_readable
source_file
category
```

The same columns are used in generated CSV files:

```csv
username,href,timestamp,date_readable,source_file,category
```

Example with fake placeholder data:

```csv
username,href,timestamp,date_readable,source_file,category
example_user,https://www.instagram.com/example_user/,1700000000,2023-11-14 22:13:20,following.html,not_following_back
```

## HTML Export Shape

Instagram HTML exports usually store each relationship entry as a repeated card-like block that contains:

- an Instagram profile link
- visible profile/user text
- sometimes a readable date

Simplified privacy-safe example:

```html
<div class="pam _a6-g">
  <a href="https://www.instagram.com/example_user/">example_user</a>
  <div>Jan 1, 2025, 12:00 AM</div>
</div>
```

## JSON Export Shape

Instagram JSON exports usually store relationship data under category-specific keys. Entries often contain `string_list_data` items.

Simplified privacy-safe example:

```json
{
  "relationships_following": [
    {
      "title": "example_user",
      "string_list_data": [
        {
          "href": "https://www.instagram.com/example_user/",
          "value": "example_user",
          "timestamp": 1700000000
        }
      ]
    }
  ]
}
```

## Usage

Run the script from the repository folder:

```bash
python instagram_check.py
```

The script searches for an `instagram_export/` folder next to `instagram_check.py`. It then writes local result files into `outputs/`.

## Dependencies

The project uses only the Python standard library:

- `csv`
- `json`
- `datetime`
- `html.parser`
- `pathlib`

No external package installation is required.
