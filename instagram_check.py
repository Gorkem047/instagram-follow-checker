import csv
import json
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path


CSV_COLUMNS = [
    "username",
    "href",
    "timestamp",
    "date_readable",
    "source_file",
    "category",
]


FILE_SPECS = {
    "following": {
        "json_files": ["following.json"],
        "html_files": ["following.html"],
        "json_key": "relationships_following",
    },
    "followers": {
        "json_files": ["followers_*.json"],
        "html_files": ["followers_*.html"],
        "json_key": "relationships_followers",
    },
    "pending_follow_requests": {
        "json_files": ["pending_follow_requests.json"],
        "html_files": ["pending_follow_requests.html"],
        "json_key": "relationships_follow_requests_sent",
    },
    "removed_suggestions": {
        "json_files": ["removed_suggestions.json"],
        "html_files": ["removed_suggestions.html"],
        "json_key": "relationships_dismissed_suggested_users",
    },
}


OUTPUTS = [
    ("01_not_following_back", "not_following_back"),
    ("02_you_do_not_follow_back", "you_do_not_follow_back"),
    ("07_pending_follow_requests", "pending_follow_requests"),
    ("11_removed_suggestions", "removed_suggestions"),
]


def find_export_folder(base_folder):
    direct = base_folder / "instagram_export"
    if direct.is_dir():
        return direct

    matches = sorted(path for path in base_folder.rglob("instagram_export") if path.is_dir())
    if matches:
        return matches[0]

    return None


def normalize_username(value):
    if value is None:
        return ""
    return str(value).strip().lower()


def normalize_href(value):
    if value is None:
        return ""
    return str(value).strip()


def repair_mojibake(text):
    text = str(text or "")

    for encoding in ("latin1", "cp1252"):
        try:
            return text.encode(encoding).decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            pass

    return text


def username_from_href(href):
    href = normalize_href(href)
    if not href:
        return ""

    clean = href.split("?", 1)[0].split("#", 1)[0].rstrip("/")
    if not clean:
        return ""

    username = clean.rsplit("/", 1)[-1]
    if username in {"", "_u", "instagram.com", "www.instagram.com"}:
        return ""

    return normalize_username(username)


def normalize_timestamp(value):
    if value in (None, ""):
        return ""

    text = str(value).strip()
    if not text:
        return ""

    try:
        number = float(text)
    except ValueError:
        return text

    if number.is_integer():
        return str(int(number))

    return text


def timestamp_to_readable(value):
    timestamp = normalize_timestamp(value)
    if not timestamp:
        return ""

    try:
        number = float(timestamp)
    except ValueError:
        return ""

    if number > 10_000_000_000:
        number = number / 1000

    try:
        return datetime.fromtimestamp(number).strftime("%Y-%m-%d %H:%M:%S")
    except (OSError, OverflowError, ValueError):
        return ""


def make_record(username, href, timestamp, date_readable, source_file, category):
    username = normalize_username(username) or username_from_href(href)
    href = normalize_href(href)
    timestamp = normalize_timestamp(timestamp)

    if not username:
        return None

    if not date_readable and timestamp:
        date_readable = timestamp_to_readable(timestamp)

    return {
        "username": username,
        "href": href,
        "timestamp": timestamp,
        "date_readable": str(date_readable or "").strip(),
        "source_file": source_file,
        "category": category,
    }


def timestamp_number(record):
    value = record.get("timestamp", "")
    if not value:
        return None

    try:
        return float(value)
    except ValueError:
        return None


def choose_better_record(current, candidate):
    current_ts = timestamp_number(current)
    candidate_ts = timestamp_number(candidate)

    if current_ts is None and candidate_ts is not None:
        return candidate

    if current_ts is not None and candidate_ts is not None and candidate_ts > current_ts:
        return candidate

    if not current.get("href") and candidate.get("href"):
        merged = dict(current)
        merged["href"] = candidate["href"]
        return merged

    if not current.get("date_readable") and candidate.get("date_readable"):
        merged = dict(current)
        merged["date_readable"] = candidate["date_readable"]
        return merged

    return current


def dedupe_records(records):
    unique = {}

    for record in records:
        if not record:
            continue

        username = normalize_username(record.get("username", ""))
        if not username:
            continue

        record["username"] = username

        if username in unique:
            unique[username] = choose_better_record(unique[username], record)
        else:
            unique[username] = record

    return [unique[key] for key in sorted(unique.keys())]


class InstagramHTMLParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.cards = []
        self.in_card = False
        self.card_div_depth = 0
        self.current_card = None
        self.current_link_href = ""
        self.current_link_text = []

    def handle_starttag(self, tag, attrs):
        attrs_dict = dict(attrs)

        if tag == "div":
            classes = attrs_dict.get("class", "")
            if "pam" in classes and "_a6-g" in classes and not self.in_card:
                self.in_card = True
                self.card_div_depth = 1
                self.current_card = {"texts": [], "links": []}
                return

            if self.in_card:
                self.card_div_depth += 1

        if self.in_card and tag == "a":
            href = attrs_dict.get("href", "")
            if "instagram.com" in href:
                self.current_link_href = href
                self.current_link_text = []

    def handle_data(self, data):
        text = repair_mojibake(" ".join(data.split()))
        if not text:
            return

        if self.current_link_href:
            self.current_link_text.append(text)

        if self.in_card and self.current_card is not None:
            self.current_card["texts"].append(text)

    def handle_endtag(self, tag):
        if tag == "a" and self.current_link_href and self.current_card is not None:
            self.current_card["links"].append(
                {
                    "href": self.current_link_href,
                    "text": " ".join(self.current_link_text).strip(),
                }
            )
            self.current_link_href = ""
            self.current_link_text = []

        if tag == "div" and self.in_card:
            self.card_div_depth -= 1
            if self.card_div_depth <= 0:
                if self.current_card is not None:
                    self.cards.append(self.current_card)
                self.in_card = False
                self.card_div_depth = 0
                self.current_card = None


def is_date_like(text):
    text = str(text or "").strip()
    if not text:
        return False

    if text.startswith("http"):
        return False

    lower = text.lower()
    parts = lower.split()
    has_year = any(str(year) in text for year in range(2000, 2031))
    ends_with_time_marker = bool(parts) and parts[-1] in {"am", "pm"}

    return has_year and ("," in text or ends_with_time_marker)


def card_to_record(card, source_file, category):
    links = card.get("links", [])
    texts = card.get("texts", [])
    instagram_link = None

    for link in links:
        if "instagram.com" in link.get("href", ""):
            instagram_link = link
            break

    if instagram_link is None:
        return None

    href = instagram_link.get("href", "")
    link_text = instagram_link.get("text", "")

    username = ""
    if link_text and not link_text.startswith("http"):
        username = link_text

    if not username:
        for text in texts:
            if text.startswith("http"):
                continue
            if is_date_like(text):
                continue
            username = text
            break

    if not username:
        username = username_from_href(href)

    date_readable = ""
    for text in texts:
        if is_date_like(text):
            date_readable = text
            break

    return make_record(username, href, "", date_readable, source_file, category)


def parse_html_file(path, category):
    try:
        html_text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        html_text = path.read_text(encoding="utf-8-sig", errors="replace")

    parser = InstagramHTMLParser()
    parser.feed(html_text)

    records = [
        card_to_record(card, path.name, category)
        for card in parser.cards
    ]

    return dedupe_records(records)


def load_json_file(path):
    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def find_string_list_records(data, source_file, category):
    records = []

    def visit(obj, parent_title=""):
        if isinstance(obj, dict):
            title = normalize_username(obj.get("title", "")) or parent_title
            string_list = obj.get("string_list_data")

            if isinstance(string_list, list):
                for item in string_list:
                    if not isinstance(item, dict):
                        continue

                    record = make_record(
                        item.get("value", "") or title,
                        item.get("href", ""),
                        item.get("timestamp", ""),
                        "",
                        source_file,
                        category,
                    )
                    if record:
                        records.append(record)

            for key, value in obj.items():
                if key != "string_list_data":
                    visit(value, title)

        elif isinstance(obj, list):
            for item in obj:
                visit(item, parent_title)

    visit(data)
    return records


def parse_json_file(path, category, json_key):
    data = load_json_file(path)

    if category == "followers" and isinstance(data, list):
        payload = data
    elif isinstance(data, dict) and json_key in data:
        payload = data[json_key]
    else:
        payload = data

    return dedupe_records(find_string_list_records(payload, path.name, category))


def find_files(export_folder, patterns):
    files = []

    for pattern in patterns:
        files.extend(export_folder.rglob(pattern))

    return sorted(set(path for path in files if path.is_file()))


def parse_category(export_folder, category):
    spec = FILE_SPECS[category]
    records = []
    files_used = []

    html_files = find_files(export_folder, spec["html_files"])
    json_files = find_files(export_folder, spec["json_files"])

    # HTML export gorunuyorsa onu kullan; yoksa JSON exporta dus.
    files = html_files if html_files else json_files

    for path in files:
        try:
            if path.suffix.lower() == ".html":
                file_records = parse_html_file(path, category)
            else:
                file_records = parse_json_file(path, category, spec["json_key"])

            records.extend(file_records)
            files_used.append(path.name)
        except (OSError, json.JSONDecodeError) as error:
            print(f"UYARI: {path.name} okunamadi: {error}")

    return dedupe_records(records), files_used


def records_by_username(records):
    return {record["username"]: record for record in records if record.get("username")}


def comparison_records(usernames, lookup, category):
    records = []

    for username in sorted(usernames):
        base = lookup.get(username, {})
        records.append(
            {
                "username": username,
                "href": base.get("href", ""),
                "timestamp": base.get("timestamp", ""),
                "date_readable": base.get("date_readable", ""),
                "source_file": base.get("source_file", ""),
                "category": category,
            }
        )

    return records


def clean_output_folder(output_folder):
    output_folder.mkdir(exist_ok=True)

    for path in output_folder.iterdir():
        if path.is_file() and path.suffix.lower() in {".txt", ".csv"}:
            path.unlink()


def write_txt(path, records):
    with path.open("w", encoding="utf-8", newline="") as file:
        if not records:
            file.write("Kayit bulunamadi.\n")
            return

        for record in records:
            username = record.get("username", "")
            date_readable = record.get("date_readable", "")
            href = record.get("href", "")

            parts = [username]
            if date_readable:
                parts.append(date_readable)
            if href:
                parts.append(href)

            file.write(" | ".join(parts) + "\n")


def write_csv(path, records):
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=CSV_COLUMNS)
        writer.writeheader()

        for record in records:
            writer.writerow({column: record.get(column, "") for column in CSV_COLUMNS})


def print_line():
    print("-" * 60)


def main():
    script_folder = Path(__file__).resolve().parent
    export_folder = find_export_folder(script_folder)
    output_folder = script_folder / "outputs"

    if export_folder is None:
        print("instagram_export klasoru bulunamadi.")
        print(f"Aranan ana klasor: {script_folder}")
        return

    clean_output_folder(output_folder)

    print_line()
    print("Instagram kontrol basladi")
    print_line()
    print(f"Export klasoru: {export_folder}")
    print(f"Cikti klasoru: {output_folder}")
    print()

    following_records, following_files = parse_category(export_folder, "following")
    followers_records, followers_files = parse_category(export_folder, "followers")
    pending_records, pending_files = parse_category(export_folder, "pending_follow_requests")
    removed_records, removed_files = parse_category(export_folder, "removed_suggestions")

    following_lookup = records_by_username(following_records)
    followers_lookup = records_by_username(followers_records)

    following = set(following_lookup.keys())
    followers = set(followers_lookup.keys())

    not_following_back = comparison_records(
        following - followers,
        following_lookup,
        "not_following_back",
    )
    you_do_not_follow_back = comparison_records(
        followers - following,
        followers_lookup,
        "you_do_not_follow_back",
    )

    output_data = {
        "01_not_following_back": not_following_back,
        "02_you_do_not_follow_back": you_do_not_follow_back,
        "07_pending_follow_requests": pending_records,
        "11_removed_suggestions": removed_records,
    }

    for output_prefix, _category in OUTPUTS:
        records = output_data[output_prefix]
        write_txt(output_folder / f"{output_prefix}.txt", records)
        write_csv(output_folder / f"{output_prefix}.csv", records)

    print(f"following: {len(following_records)} kayit ({', '.join(following_files) or 'bulunamadi'})")
    print(f"followers: {len(followers_records)} kayit ({', '.join(followers_files) or 'bulunamadi'})")
    print(f"01_not_following_back: {len(not_following_back)} kayit")
    print(f"02_you_do_not_follow_back: {len(you_do_not_follow_back)} kayit")
    print(f"07_pending_follow_requests: {len(pending_records)} kayit ({', '.join(pending_files) or 'bulunamadi'})")
    print(f"11_removed_suggestions: {len(removed_records)} kayit ({', '.join(removed_files) or 'bulunamadi'})")

    print()
    print("Sadece bu ciktilar yazildi:")
    for output_prefix, _category in OUTPUTS:
        print(output_folder / f"{output_prefix}.txt")
        print(output_folder / f"{output_prefix}.csv")


if __name__ == "__main__":
    main()
