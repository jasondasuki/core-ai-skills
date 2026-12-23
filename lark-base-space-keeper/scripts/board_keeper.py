#!/usr/bin/env python3
"""Deterministic helpers for the lark-base-space-keeper skill.

Usage:
  board_keeper.py profile    --cards cards.ndjson --fields fields.json [--options options.json ...]
  board_keeper.py plan       --cards cards.ndjson --batch batch.json [--profile draft.json]
  board_keeper.py scan       --batch batch.json
  board_keeper.py add-option --field field.json --options options.json --name <option> [--name <option> ...]
  board_keeper.py verify     --cards readback.ndjson --payload payload.json [--created response.json]
                             [--profile draft.json]

Inputs are lark-cli outputs saved as files:
  cards.ndjson   base +record-list (whole table, all fields)
  fields.json    base +field-list
  field.json     base +field-get
  options.json   base +field-search-options --limit 200
  payload.json   the --json body sent to +record-batch-create or +record-batch-update
  response.json  the output of +record-batch-create; needed when the profile's key.mode is auto
  batch.json     the record batch described in references/records.md

Every command prints JSON. Exit status: 0 ok, 1 something needs attention, 2 bad input.
Python 3 standard library only. Fingerprints match jira-space-keeper, so cards imported from Jira still dedupe.
"""
import argparse
import datetime
import hashlib
import json
import re
import sys
import unicodedata

PROFILE_FORMAT = "lark-base/1"
PROFILE_LABEL = "space-keeper-profile"
REQUIRED_ROLES = ["key", "summary", "type", "status", "description", "labels"]
SEVERITY_FIELD_ROLES = ("priority", "severity")

FINGERPRINT_VERSION = "v1"
FINGERPRINT_PREFIX = "rec-"
FINGERPRINT_HEX = 12

SIMILAR_MIN_SCORE = 0.4
SIMILAR_LIMIT = 5
STOPWORDS = set("a an and are at be by for from in is it not of on or the to with issue error problem add fix".split())


class InputError(Exception):
    """The input cannot be used; the message says why."""


# ---- reading --------------------------------------------------------------


def load_json(path):
    try:
        with open(path, encoding="utf-8") as stream:
            return json.load(stream)
    except json.JSONDecodeError as exc:
        raise InputError(f"{path} is not valid JSON: {exc}") from exc


def load_cards(path):
    cards = []
    with open(path, encoding="utf-8") as stream:
        for line in stream:
            if line.strip():
                cards.append(json.loads(line))
    return cards


def load_data(path):
    """The `data` object of a saved lark-cli response."""
    response = load_json(path)
    if response.get("ok") is False:
        raise InputError(f"{path} holds a failed lark-cli response")
    return response.get("data", response)


def load_options(path):
    """The complete option list of one field, from +field-search-options."""
    data = load_data(path)
    if "options" not in data or "field_name" not in data:
        raise InputError(f"{path} is not +field-search-options output")
    if data.get("total") != len(data["options"]):
        raise InputError(f"{path} is incomplete: {len(data['options'])} of {data.get('total')} options")
    return data


def load_batch(path):
    batch = load_json(path)
    if not isinstance(batch, dict) or not isinstance(batch.get("records"), list):
        raise InputError('expected {"source": ..., "records": [...]}')
    return batch


def select_values(card, field):
    """A select cell as a list of option names; an empty cell is []."""
    value = card.get(field)
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    return list(value)


def first_value(card, field):
    values = select_values(card, field)
    return values[0] if values else None


# ---- profile --------------------------------------------------------------


def find_profile_cards(cards):
    """Cards carrying the profile label, whatever the label column is called."""
    found = []
    for card in cards:
        if any(isinstance(value, list) and PROFILE_LABEL in value for value in card.values()):
            found.append(card)
    return found


def extract_block(card):
    """The text of the card's one fenced block, or None."""
    for value in card.values():
        if isinstance(value, str):
            match = re.search(r"```[a-z]*\s*\n(.*?)\n\s*```", value, re.DOTALL)
            if match:
                return match.group(1)
    return None


def read_profile(cards):
    """(status, profile, card): status is ok, missing, legacy, or invalid."""
    found = find_profile_cards(cards)
    if not found:
        return "missing", None, None

    for card in found:
        block = extract_block(card)
        if block is None:
            continue
        try:
            profile = json.loads(block)
        except json.JSONDecodeError:
            continue
        if isinstance(profile, dict) and profile.get("format") == PROFILE_FORMAT:
            return "ok", profile, card

    block = extract_block(found[0]) or ""
    if "issue_type:" in block:
        return "legacy", None, found[0]
    return "invalid", None, found[0]


def resolve_profile(cards, draft_path):
    if draft_path:
        return load_json(draft_path)
    status, profile, _ = read_profile(cards)
    if status != "ok":
        raise InputError(f"board profile is {status}; pass a draft with --profile")
    return profile


def option_names(fields, option_files):
    """Field name -> set of its option names, or None when the list is truncated and no full list was given."""
    names = {}
    for field in fields:
        if field.get("type") == "select":
            truncated = field.get("truncated", False)
            names[field["name"]] = None if truncated else {option["name"] for option in field.get("options", [])}

    for path in option_files:
        data = load_options(path)
        names[data["field_name"]] = {option["name"] for option in data["options"]}
    return names


def check_roles(profile, fields):
    real = {field["name"] for field in fields}
    roles = profile.get("fields", {})
    problems = [f"fields.{role} is required" for role in REQUIRED_ROLES if not roles.get(role)]
    for role, name in roles.items():
        if name not in real:
            problems.append(f"fields.{role}: the table has no field '{name}'")
    for name in profile.get("defaults", {}):
        if name not in real:
            problems.append(f"defaults: the table has no field '{name}'")
    for kind, definition in profile.get("kinds", {}).items():
        for name in definition.get("requires", []):
            if name not in real:
                problems.append(f"kinds.{kind}.requires: the table has no field '{name}'")

    target = profile.get("severity", {}).get("target")
    if target in SEVERITY_FIELD_ROLES and not roles.get(target):
        problems.append(f"severity.target is '{target}' but fields.{target} is not set")
    return problems


def check_options(profile, names):
    """(problems, missing labels). A missing label option can be added; any other missing option is a problem."""
    roles = profile["fields"]
    statuses = profile.get("statuses", {})
    severity = profile.get("severity", {})
    wanted = [("type", kind["type"]) for kind in profile.get("kinds", {}).values()]
    wanted += [("status", statuses[name]) for name in ("initial", "complete_as") if statuses.get(name)]
    wanted += [("status", name) for name in statuses.get("done", [])]
    if severity.get("target") in SEVERITY_FIELD_ROLES:
        wanted += [(severity["target"], value) for value in severity.get("map", {}).values()]

    problems = []
    for role, value in wanted:
        known = names.get(roles.get(role))
        if known is not None and value not in known:
            problems.append(f"'{value}' is not an option of {roles.get(role)}")

    label_options = names.get(roles["labels"])
    if label_options is None:
        return problems + [f"pass the full option list of {roles['labels']} with --options"], []
    missing = sorted(set(profile.get("labels", {}).get("known", {})) - label_options)
    return problems, missing


def check_labels(profile):
    known = profile.get("labels", {}).get("known", {})
    used = [label for kind in profile.get("kinds", {}).values() for label in kind.get("labels", [])]
    if profile.get("severity", {}).get("target") == "labels":
        used += profile["severity"].get("map", {}).values()
    return [f"label '{label}' is used but not in labels.known" for label in sorted(set(used) - set(known))]


def check_inbox(profile, cards):
    epics = profile.get("epics")
    if not epics:
        return []

    roles = profile["fields"]
    inbox = epics.get("inbox", {})
    matches = [card for card in cards if card.get(roles["key"]) == inbox.get("key")]
    if len(matches) != 1:
        return [f"epics.inbox: {len(matches)} cards have key {inbox.get('key')}"]

    problems = []
    card = matches[0]
    if first_value(card, roles["type"]) != epics["type"]:
        problems.append(f"epics.inbox: {inbox['key']} is not an {epics['type']}")
    if not is_open(card, profile):
        problems.append(f"epics.inbox: {inbox['key']} is closed")
    if card.get(roles["summary"]) != inbox.get("summary"):
        problems.append(f"epics.inbox: {inbox['key']} is titled '{card.get(roles['summary'])}'")
    return problems


def validate_profile(profile, cards, fields, names):
    """(problems, missing labels)"""
    problems = check_roles(profile, fields)
    if problems:
        return problems, []

    option_problems, missing = check_options(profile, names)
    problems = option_problems + check_labels(profile) + check_inbox(profile, cards)
    return problems, missing


# ---- fingerprints and duplicates -------------------------------------------


def normalize(value):
    """Lowercase, NFKC-normalize, replace punctuation with spaces, collapse whitespace."""
    text = unicodedata.normalize("NFKC", str(value or "")).lower()
    text = re.sub(r"[^\w\s]", " ", text)
    return " ".join(text.split())


def fingerprint(source, record):
    """(label, basis)"""
    stable_id = normalize(record.get("stable_id"))
    title = normalize(record.get("title"))
    if stable_id:
        identity, basis = f"id:{stable_id}", "stable_id"
    elif title:
        identity, basis = f"t:{title}|r:{normalize(record.get('resource'))}", "title+resource"
    else:
        raise InputError("a record has neither title nor stable_id")

    key = f"{FINGERPRINT_VERSION}|{normalize(source)}|{identity}"
    digest = hashlib.sha256(key.encode("utf-8")).hexdigest()[:FINGERPRINT_HEX]
    return FINGERPRINT_PREFIX + digest, basis


def is_open(card, profile):
    return first_value(card, profile["fields"]["status"]) not in profile["statuses"]["done"]


def card_ref(card, profile):
    roles = profile["fields"]
    return {
        "key": card.get(roles["key"]),
        "record_id": card["record_id"],
        "summary": card.get(roles["summary"]),
        "status": first_value(card, roles["status"]),
        "open": is_open(card, profile),
    }


def find_exact(label, cards, profile):
    field = profile["fields"]["description"]
    pattern = re.compile(rf"\b{re.escape(label)}\b")
    return [card_ref(card, profile) for card in cards if pattern.search(card.get(field) or "")]


def words(text):
    return {word for word in normalize(text).split() if word not in STOPWORDS and not word.isdigit()}


def created_after(card, profile, cutoff):
    created = card.get(profile["fields"].get("created", ""))
    if not created:
        return True
    return datetime.datetime.fromisoformat(created) >= cutoff


def find_similar(record, cards, profile, now):
    """Open cards of any age and recent closed ones, ranked by how many title words their summary shares."""
    roles = profile["fields"]
    cutoff = now - datetime.timedelta(days=profile.get("dedupe", {}).get("similar_window_days", 180))
    title = words(record.get("title"))
    resource = normalize(record.get("resource"))

    similar = []
    for card in cards:
        if not is_open(card, profile) and not created_after(card, profile, cutoff):
            continue
        summary = card.get(roles["summary"])
        score = len(title & words(summary)) / len(title) if title else 0
        names_resource = bool(resource) and f" {resource} " in f" {normalize(summary)} "
        if score >= SIMILAR_MIN_SCORE or names_resource:
            similar.append({**card_ref(card, profile), "score": round(score, 2), "same_resource": names_resource})

    similar.sort(key=lambda match: (match["score"], match["same_resource"], match["open"]), reverse=True)
    return similar[:SIMILAR_LIMIT]


def key_numbers(cards, profile):
    pattern = re.compile(re.escape(profile["key"]["prefix"]) + r"(\d+)")
    numbers = []
    for card in cards:
        match = pattern.fullmatch(card.get(profile["fields"]["key"]) or "")
        if match:
            numbers.append(int(match.group(1)))
    return numbers


def next_key(cards, profile):
    if profile["key"]["mode"] == "auto":
        return None
    return f"{profile['key']['prefix']}{max(key_numbers(cards, profile), default=0) + 1}"


def duplicate_keys(cards, profile):
    if profile["key"]["mode"] == "auto":
        return []
    numbers = key_numbers(cards, profile)
    return sorted(f"{profile['key']['prefix']}{number}" for number in set(numbers) if numbers.count(number) > 1)


def open_epics(cards, profile):
    epics = profile.get("epics")
    if not epics:
        return []
    type_field = profile["fields"]["type"]
    return [
        card_ref(card, profile)
        for card in cards
        if first_value(card, type_field) == epics["type"] and is_open(card, profile)
    ]


def plan(batch, cards, profile, now):
    source = batch.get("source")
    if not normalize(source):
        raise InputError("batch has no source; fingerprints would not be stable")

    profile_ids = {card["record_id"] for card in find_profile_cards(cards)}
    work = [card for card in cards if card["record_id"] not in profile_ids]

    first_seen = {}
    records = []
    for index, record in enumerate(batch["records"]):
        label, basis = fingerprint(source, record)
        exact = find_exact(label, work, profile)
        exact_ids = {match["record_id"] for match in exact}
        similar = [match for match in find_similar(record, work, profile, now) if match["record_id"] not in exact_ids]
        entry = {
            "index": index,
            "title": record.get("title"),
            "fingerprint": label,
            "basis": basis,
            "exact": exact,
            "similar": similar,
        }
        if label in first_seen:
            entry["same_as_index"] = first_seen[label]
        first_seen.setdefault(label, index)
        records.append(entry)

    return {
        "cards_read": len(cards),
        "next_key": next_key(cards, profile),
        "duplicate_keys": duplicate_keys(cards, profile),
        "open_epics": open_epics(work, profile),
        "records": records,
    }


# ---- secrets and personal data ----------------------------------------------

# Broad on purpose: a false positive costs one look in the preview, a miss leaks a credential or a customer record.
SECRET_PATTERNS = [
    ("aws-access-key-id", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("github-token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})")),
    ("slack-token", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}")),
    ("api-key-prefixed", re.compile(r"\b(?:sk|pk|rk)[-_](?:live|test|proj)?[-_]?[A-Za-z0-9_-]{20,}")),
    ("google-api-key", re.compile(r"\bAIza[0-9A-Za-z_-]{30,}")),
    ("private-key-block", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY")),
    ("jwt", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}")),
    ("bearer-token", re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/-]{16,}=*")),
    ("credential-in-url", re.compile(r"\b[a-z][a-z0-9+.-]*://[^/\s:@]+:[^/\s@]+@")),
    ("secret-assignment", re.compile(
        r"(?i)\b(?:password|passwd|pwd|secret|token|api[_-]?key|access[_-]?key|client[_-]?secret)"
        r"\b\s*[:=]\s*['\"]?[^\s'\",;]{4,}")),
]
PII_PATTERNS = [
    ("email", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
    ("phone", re.compile(r"(?<![\w+])\+\d{1,3}[\s.-]?\(?\d{1,4}\)?(?:[\s.-]?\d{2,4}){2,4}(?!\w)")),
]
CARD_CANDIDATE = re.compile(r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)")


def luhn_ok(digits):
    total = 0
    for position, char in enumerate(reversed(digits)):
        number = int(char)
        if position % 2 == 1:
            number *= 2
            if number > 9:
                number -= 9
        total += number
    return total % 10 == 0


def mask(text, pattern):
    """Enough to locate the value, never enough to reuse it."""
    if pattern == "email":
        local, _, domain = text.partition("@")
        return f"{local[:1]}***@{domain}"
    if pattern == "credential-in-url":
        return text.split("://", 1)[0] + "://****:****@"
    return f"{text[:4]}****({len(text)} chars)"


def walk(value, path):
    """(field path, string) for every string inside a record."""
    if isinstance(value, str):
        yield path, value
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from walk(item, f"{path}[{index}]")
    elif isinstance(value, dict):
        for key, item in value.items():
            yield from walk(item, f"{path}.{key}" if path else key)


def scan_text(text):
    hits, secret_spans = [], []
    for name, pattern in SECRET_PATTERNS:
        for match in pattern.finditer(text):
            secret_spans.append(match.span())
            hits.append({"type": "secret", "pattern": name, "masked": mask(match.group(0), name)})

    def inside_secret(span):
        return any(start < span[1] and span[0] < end for start, end in secret_spans)

    for name, pattern in PII_PATTERNS:
        for match in pattern.finditer(text):
            if not inside_secret(match.span()):
                hits.append({"type": "pii", "pattern": name, "masked": mask(match.group(0), name)})
    for match in CARD_CANDIDATE.finditer(text):
        digits = re.sub(r"\D", "", match.group(0))
        if luhn_ok(digits) and not inside_secret(match.span()):
            hits.append({"type": "pii", "pattern": "payment-card", "masked": mask(digits, "payment-card")})
    return hits


def scan(batch):
    hits = []
    for index, record in enumerate(batch["records"]):
        for path, text in walk(record, ""):
            for hit in scan_text(text):
                hits.append({"index": index, "field": path, **hit})
    return hits


# ---- adding a select option --------------------------------------------------


def field_with_options(field, search, new_names):
    """The full definition for +field-update, which replaces the field: an option left out is deleted from the board.

    +field-get truncates long option lists, so the options come from +field-search-options and the two must agree.
    """
    options = search["options"]
    names = [option["name"] for option in options]
    expected = len(field.get("options", [])) + field.get("remaining_options_count", 0)

    if field["type"] != "select":
        raise InputError(f"{field['name']} is a {field['type']} field, not a select")
    if search["field_name"] != field["name"]:
        raise InputError(f"options are for {search['field_name']}, the field is {field['name']}")
    if len(options) != expected:
        raise InputError(f"option list is incomplete: {len(options)} read, {expected} on the field")
    absent = {option["name"] for option in field.get("options", [])} - set(names)
    if absent:
        raise InputError(f"options missing from the full list: {sorted(absent)}")
    taken = {name.lower() for name in names}
    for name in new_names:
        if name.lower() in taken:
            raise InputError(f"option already exists: {name}")
        taken.add(name.lower())

    definition = {
        "name": field["name"],
        "type": "select",
        "multiple": field.get("multiple", False),
        "default_value": field.get("default_value"),
        "options": options + [{"name": name} for name in new_names],
    }
    if field.get("description"):
        definition["description"] = field["description"]
    return definition


# ---- read-back ----------------------------------------------------------------


def comparable(value):
    """One form for what was sent and what comes back: people and links by id, options as a sorted list."""
    if value is None or value == "" or value == []:
        return None
    if isinstance(value, list):
        return sorted(str(item["id"]) if isinstance(item, dict) and "id" in item else str(item) for item in value)
    if isinstance(value, str):
        return value.replace("\r\n", "\n").strip()
    return value


def created_record_ids(payload, created):
    """The record_id of each created card, in the order sent. The only handle on a card whose key Lark sets."""
    if created is None:
        raise InputError("Lark sets the keys on this board; pass the +record-batch-create output with --created")

    record_ids = created.get("record_id_list", [])
    expected = len(payload["create_records"])
    if len(record_ids) != expected:
        raise InputError(f"the create response lists {len(record_ids)} cards, the payload has {expected}")
    return record_ids


def sent_cards(payload, profile, created):
    """(how to find the card, the fields sent) for a create or an update payload."""
    key_field = profile["fields"]["key"]
    creates = payload.get("create_records", [])

    if creates and profile["key"]["mode"] == "auto":
        for record_id, sent in zip(created_record_ids(payload, created), creates):
            yield ("record_id", record_id), sent
    else:
        for sent in creates:
            yield (key_field, sent.get(key_field)), sent

    for record_id, sent in payload.get("update_records", {}).items():
        yield ("record_id", record_id), sent


def verify(payload, cards, profile, created=None):
    key_field = profile["fields"]["key"]
    results = []
    for (field, value), sent in sent_cards(payload, profile, created):
        found = [card for card in cards if value is not None and card.get(field) == value]
        result = {"card": value, "found": len(found), "mismatches": []}
        if len(found) == 1:
            result["key"] = found[0].get(key_field)
            for name, expected in sent.items():
                if comparable(found[0].get(name)) != comparable(expected):
                    result["mismatches"].append({"field": name, "sent": expected, "stored": found[0].get(name)})
        result["ok"] = len(found) == 1 and not result["mismatches"]
        results.append(result)
    return results


# ---- commands -------------------------------------------------------------------


def run_profile(args):
    cards = load_cards(args.cards)
    fields = load_data(args.fields)["fields"]
    status, profile, card = read_profile(cards)
    if args.profile:
        status, profile = "draft", load_json(args.profile)

    out = {"status": status, "record_id": card["record_id"] if card else None, "problems": [], "missing_labels": []}
    if profile:
        out["problems"], out["missing_labels"] = validate_profile(
            profile,
            cards,
            fields,
            option_names(fields, args.options),
        )
        out["profile"] = profile
    extra = len(find_profile_cards(cards)) - 1
    if extra > 0:
        out["problems"].append(f"{extra} more card(s) carry the {PROFILE_LABEL} label")
    return out, bool(profile) and not out["problems"]


def run_plan(args):
    cards = load_cards(args.cards)
    now = datetime.datetime.now(datetime.timezone.utc)
    return plan(load_batch(args.batch), cards, resolve_profile(cards, args.profile), now), True


def run_scan(args):
    hits = scan(load_batch(args.batch))
    return hits, not hits


def run_add_option(args):
    field = load_data(args.field)["field"]
    return field_with_options(field, load_options(args.options), args.name), True


def run_verify(args):
    cards = load_cards(args.cards)
    created = load_data(args.created) if args.created else None
    results = verify(load_json(args.payload), cards, resolve_profile(cards, args.profile), created)
    return results, all(result["ok"] for result in results)


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)

    command = commands.add_parser("profile", help="find the board profile and check it against the table")
    command.add_argument("--cards", required=True)
    command.add_argument("--fields", required=True)
    command.add_argument("--options", action="append", default=[])
    command.add_argument("--profile", help="check this draft instead of the stored profile")
    command.set_defaults(run=run_profile)

    command = commands.add_parser("plan", help="fingerprints, duplicates, open Epics, and the next key")
    command.add_argument("--cards", required=True)
    command.add_argument("--batch", required=True)
    command.add_argument("--profile")
    command.set_defaults(run=run_plan)

    command = commands.add_parser("scan", help="secret- and PII-shaped strings, masked")
    command.add_argument("--batch", required=True)
    command.set_defaults(run=run_scan)

    command = commands.add_parser("add-option", help="full field definition that adds options and keeps the rest")
    command.add_argument("--field", required=True)
    command.add_argument("--options", required=True)
    command.add_argument("--name", action="append", required=True)
    command.set_defaults(run=run_add_option)

    command = commands.add_parser("verify", help="compare what was sent with what the table stored")
    command.add_argument("--cards", required=True)
    command.add_argument("--payload", required=True)
    command.add_argument("--created", help="saved +record-batch-create output, for boards where Lark sets the keys")
    command.add_argument("--profile")
    command.set_defaults(run=run_verify)
    return parser.parse_args()


def main():
    args = parse_args()
    try:
        result, ok = args.run(args)
    except (InputError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    json.dump(result, sys.stdout, indent=2, ensure_ascii=False)
    sys.stdout.write("\n")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
