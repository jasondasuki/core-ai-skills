# Board profile

The board profile is one card in the table that holds the board's recording
conventions. Everyone who can file on the board can read its rules, with no extra
repo to keep in sync.

## The profile card

- **Summary:** `Board profile: recording conventions (do not close)`.
- **Label:** `space-keeper-profile`. This is how the profile is found, so it is
  fixed. When the labels field lacks the option, adding it is a preview row.
- **Type and status:** a plain task-like type, and the initial status.
- **Description:** three lines for people, then exactly one fenced block of JSON:

  ````text
  - Recording conventions for this board. lark-base-space-keeper reads them before every write.
  - Each label is explained under labels.known.
  - Edit through lark-base-space-keeper, or keep the JSON valid. Do not close.

  ```
  { ... }
  ```
  ````

JSON, not YAML, because the helper checks it with nothing to install.

The board's views show this card unless someone filters the label out. Suggest it
once; changing a view is a separate request.

## Schema

`fields` maps each role to the table's real field name, so one skill serves tables
with different columns. Roles without a column are left out.

```json
{
  "format": "lark-base/1",
  "version": 1,
  "board": "OPS",
  "purpose": "Findings from SRE investigations and follow-up tasks, triaged weekly.",
  "fields": {
    "key": "Key",
    "summary": "Summary",
    "type": "Type",
    "status": "Status",
    "description": "Description",
    "labels": "Labels",
    "priority": "Priority",
    "parent": "Parent",
    "assignee": "Assignee",
    "reporter": "Reporter",
    "created": "Created"
  },
  "read_only_fields": ["Imported history"],
  "key": {"mode": "sequential", "prefix": "OPS-"},
  "statuses": {
    "initial": "To Do",
    "complete_as": "In Review",
    "done": ["Done"],
    "done_by": "the team lead"
  },
  "kinds": {
    "finding": {"type": "Bug", "summary_format": "[{source}] {title}", "labels": ["finding"], "template": "finding"},
    "task": {"type": "Task", "summary_format": "{title}", "labels": ["task"], "template": "task"}
  },
  "defaults": {"Priority": ["Medium"]},
  "severity": {
    "scale": ["critical", "high", "medium", "low", "info"],
    "target": "labels",
    "map": {"critical": "sev-critical", "high": "sev-high", "medium": "sev-medium", "low": "sev-low", "info": "sev-info"}
  },
  "epics": {
    "type": "Epic",
    "parent_format": "{key} {summary}",
    "naming": "<Impact> - <Item> <Subject>",
    "inbox": {"key": "OPS-1", "summary": "Pending - Missing Epic"}
  },
  "labels": {
    "prefixes": {
      "area": "Permanent platform area",
      "sev": "Severity of a finding; set from severity.map, never by hand",
      "src": "What produced the record"
    },
    "exactly_one": ["area"],
    "known": {
      "finding": "Something observed that people should triage",
      "task": "Work someone should do",
      "agent-recorded": "An agent, not a person, supplied the record",
      "area-checkout": "Checkout services",
      "sev-high": "Major degradation, or a risk that needs action this week"
    },
    "source_prefix": "src-",
    "agent_label": "agent-recorded"
  },
  "dedupe": {"similar_window_days": 180},
  "triage": {
    "untriaged": {"conditions": [["Status", "intersects", ["To Do"]], ["Assignee", "empty"]]},
    "open_findings": {"conditions": [["Status", "disjoint", ["Done"]], ["Labels", "intersects", ["finding"]]]},
    "old": {"older_than_days": 30, "conditions": [["Status", "disjoint", ["Done"]]]}
  },
  "manage": {"assign": true, "status": true, "comment": true}
}
```

| Key | Notes |
|---|---|
| `fields` | `key`, `summary`, `type`, `status`, `description`, and `labels` are required |
| `read_only_fields` | Never written, such as columns that hold imported data |
| `key.mode` | `sequential`: the skill writes `<prefix><n>`. `auto`: Lark sets it, through an auto-number field or a formula on one; the skill never writes it |
| `statuses.done` | Closes a card: dedupe and triage treat every other status as open |
| `severity.target` | `labels`, `priority`, `severity`, or `none`. `severity` writes the option from `severity.map` to the select field named in `fields.severity` |
| `kinds.*.requires` | Optional list of table fields, such as `["Risk Type"]`, that every new card of this kind must fill, besides the roles above |
| `epics` | Leave the whole key out for a board without Epics |
| `epics.parent_format` | Only for a text parent field. For a link field, leave it out and send `[{"id": "<record_id>"}]` of the parent |
| `labels.exactly_one` | Prefixes every created card needs exactly one label from |
| `defaults` | Cell values for fields the record does not set, in lark-cli's value shape |

The helper's `profile` command checks the JSON against the table: field names, type
and status options, labels used but not explained, and the inbox Epic. It cannot
check that `exactly_one` was followed; do that while shaping records.

## Labels

Each board grows its own set. Never carry labels over from another board or from
memory.

- **Naming.** Lowercase kebab-case, prefix first: `area-checkout`, not
  `checkout-area`. A label in no family is one word, like `finding`.
- **Picking.** A card gets its kind's `labels`, its severity label, one label for
  each `exactly_one` prefix, a source label, `agent_label` when an agent supplied
  the records, and any other `known` label whose meaning fits. Choose by meaning,
  not by a similar name, and list these under "Inferred".
- **Source labels.** `src-<source>` needs no entry in `known`, but it does need a
  select option. Prefer an existing `src-` option that means the same thing; a new
  one is an `add option` row.
- **Caller labels** are hints. Map each to the known label it means, and never add
  a near-duplicate.
- **New labels.** When a record needs a label the profile lacks, name it by the
  convention, write one line saying when to use it, and add both an `add option`
  row and an `update profile` row. Only when the user or caller asked for it, or
  for a category that will clearly recur.

## Select options

Labels, types, and statuses are select options, and an option must exist before a
card uses it. Adding one is the most dangerous write in this skill: `+field-update`
replaces the whole field, so an option missing from the request is deleted from the
field and from every card. `+field-get` returns only the first 50 options, so its
output is not a safe starting point.

Always build the request with the helper, from files read just before the write:

```bash
lark-cli base +field-get --base-token "$B" --table-id "$T" --field-id "<labels field>" --as user > work/<board>/field-get.json
lark-cli base +field-search-options --base-token "$B" --table-id "$T" --field-id "<labels field>" --limit 200 --as user > work/<board>/labels.json
python3 {{CORE_DIR}}/scripts/board_keeper.py add-option \
  --field work/<board>/field-get.json --options work/<board>/labels.json --name area-checkout > work/<board>/field.json
```

- It stops when the two reads disagree. Never write the definition by hand to get
  around that.
- Show the option count before and after in the preview (`51 -> 52`), then read the
  options again after the write and confirm the count.
- Only labels are added this way. A new type or status changes how the board works:
  say it is missing and let the user add it in Lark.
- If the user would rather not run this, adding the option in Lark's own field
  editor is just as good.

## Epics

- **Choosing.** Match a record to an open Epic only when its work clearly belongs
  there. Similar words are not enough. Otherwise use the inbox.
- **Inbox.** One Epic, `Pending - Missing Epic`, for work that must be recorded now
  and has no clear home.
- **New Epics.** Propose one only for a durable outcome that no Epic covers, named
  by `epics.naming`. It is its own row ahead of the cards, and they take its key,
  or its `record_id` when the parent field is a link.
- A text parent field holds the Epic's name as typed. If an Epic was renamed, its
  cards keep the old text; mention it, do not fix it unasked. A link shows the
  Epic's current name.

### Parent as a link

When someone asks how to get a parent link and an Epic tree, this is what works.
Changing the table is a separate request (Rule 9).

- Use a one-way link to the same table, limited to one record
  (`"multiple": false`). The tree needs a single-record link.
- Do not create a two-way link to the same table with lark-cli: 1.0.101 returns an
  ID for the second field, but that field does not exist.
- The tree is a setting of a grid view, and lark-cli has no command for it. In the
  browser: View Settings, "Select parent field".
- A view filter hides a closed card, but a closed parent still shows in the tree
  while one of its children matches.

## Triage filters

`conditions` are lark-cli filter conditions, combined with "and". Build the
`--filter-json` value as `{"logic": "and", "conditions": [...]}` and:

- add `["<labels field>", "disjoint", ["space-keeper-profile"]]` to each;
- when `epics` is set, add `["<type field>", "disjoint", ["<Epic type>"]]`, so
  Epics do not fill a list of work;
- for `older_than_days`, add `["<created field>", "<", "ExactDate(<date> 00:00:00)"]`.

A filter cannot say "assigned to me"; use the person's `open_id`. Age counts from
creation, because a table has no last-changed date unless someone added that field.

## Bootstrap (no profile yet)

1. Read the fields, their options, and the last 50 or so cards.
2. Draft a profile from the schema, adjusted to what exists:
   - map each role to a real field; a required role with no field means this table
     cannot be a board yet, so say which field is missing and stop;
   - `key`: `auto` for an auto-number field or a formula, `sequential` for a text
     field whose keys follow `<prefix><n>`;
   - `known` from the labels cards use, each with a guessed meaning;
   - `epics` only when the type field has an Epic-like option. Find the inbox; when
     there is none, creating it is a preview row before any card;
   - no `defaults` except ones nearly every card has.
3. Check the draft with `profile --profile <draft>.json`.
4. Show the draft and every guess, as row 0 "create profile". After approval it is
   written first, and gets a key like any other card.

## Upgrade from Jira (`legacy`)

A board imported from Jira usually brings its jira-space-keeper profile along as a
card with YAML. Draft the Lark version from it, as row 0 "update profile" on that
same card:

| Jira profile | Lark profile |
|---|---|
| `space` | `board`, and `key.prefix` as `<SPACE>-` |
| `kinds.*.issue_type` | `kinds.*.type` |
| `severity.target: label` | `"labels"` |
| `workflow.on_complete`, `done_transition_restricted_to` | `statuses.complete_as`, `statuses.done_by` |
| `labels.fingerprint_prefix`, the `rec` prefix | Dropped: the fingerprint is in the description only |
| `triage` (JQL) | Filter conditions; spell out the statuses behind each `statusCategory` |
| `manage.transition`; `link`, `sprint` | `manage.status`; dropped, Base has neither |
| `severity.target: customfield_<n>` | `"severity"`, with `fields.severity` naming the column |
| A custom field the prose calls required | `kinds.*.requires`, once the table has that column |
| `fields.components`, `epics.field` | Dropped; `fields.parent` names the column |

Keep `version` counting up from the Jira number. Ask about anything the table
cannot settle, such as which statuses count as done.

## Editing the profile

1. Read the profile card fresh. Someone else may have changed it.
2. Show the change as a diff and say what it changes for future cards.
3. Check the new JSON with `profile --profile <draft>.json`.
4. After approval, raise `version`, replace only the fenced block, keep the text
   for people, and comment on the card:
   `YYYY-MM-DD v<old> -> v<new>: <one-line summary>`. Lark records who wrote it.
5. Run the `profile` command on a fresh read to confirm it parses, then update
   `known-boards.json`.
