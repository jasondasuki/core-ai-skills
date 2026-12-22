# Records: input, templates, fingerprints

## Input from an agent

An agent that wants findings recorded passes one batch in this shape. A person can
just describe the record in words; normalize what they say to the same shape. It
is the batch format of jira-space-keeper, with `board` in place of `site` and
`space`, so a caller written for one needs only that change.

```yaml
board: OPS                     # optional: a known board's name, or a Base link; defaults to the handler's
source: sre-investigation      # required, kebab-case: what produced these records
source_ref: "<link or path to the investigation, report, or incident>"
caller: datadog-investigate    # the agent or skill handing over the batch
dry_run: false                 # true = preview only, no writes
records:
  - kind: finding              # required: a kind the profile defines
    title: "p99 latency doubled on checkout-api after 14:02 UTC"   # required, <= 120 chars, no trailing period
    stable_id: INV-2026-10-06-03   # optional: the caller's own ID for this exact finding
    resource: checkout-api     # optional: the affected service, host, queue, account...
    severity: high             # optional: a value from the profile's severity scale
    fields:                    # optional: values for the fields the kind requires, by column name
      Risk Type: External
    what:                      # facts only, one per item
      - "..."
    evidence:                  # links and short facts, each one checkable
      - "error rate 0.4% -> 6.1% between 14:02 and 14:20 UTC"
    impact: "..."              # who or what is affected, and how much
    confidence: medium         # optional: high | medium | low, as the source stated it
    next_step: "..."           # one suggested action; the triager decides
    still_open: []             # optional: what the source could not verify
    labels: [area-checkout]    # optional hints; mapped to the profile's known labels
    links: []                  # optional related card keys or URLs
  - kind: task
    title: "Add a burn-rate alert for checkout-api availability SLO"
    why: ["..."]               # why this work matters
    done_when: ["..."]         # checkable conditions: "alert on X above Y exists", not "improve monitoring"
    next_step: "..."           # optional: the first small step
    context: []                # optional: facts and links
    epic: OPS-9                # optional hint; must be an open Epic
```

Rules for callers:

- One record per distinct problem or piece of work.
- `title` states the problem, not the investigation step ("disk 95% on db-2",
  not "checked disk usage").
- Never put secrets, customer data, or raw log dumps in any field. Link to the
  source instead.
- Give a `stable_id` whenever you have one. It keeps dedupe exact across reruns
  and rewording.
- Pass a cause and `confidence` exactly as your analysis stated them.

The helper reads this batch as JSON.

## Card templates

The description is a plain-text cell: bold, headings, and tables show as raw
characters. Use labels with a colon, `-` bullets, and numbered steps.

- Start with the next action, so a reader can act without reading on. Leave the
  line out when the source gave none; never invent one.
- At most 5 items per list; split a longer one. No prose paragraphs, no recap.
- Drop an optional group that is empty. A required one (finding: What, Impact;
  task: Why, Done when) the source did not establish reads `not established`.
- Write every time with its zone (`14:02 UTC`).
- `Possible regression of` appears only when a closed card has the same
  fingerprint.

**finding**

```text
Next action: <next_step>
Possible regression of: <KEY>

What:
- <fact>

Impact: <impact> (confidence: <confidence>)

Still open:
1. <what is not verified>

Evidence:
- <link or fact>

Recorded on <YYYY-MM-DD>.
Fingerprint: <rec-label>
```

**task**

```text
Next action: <next_step>

Why:
- <why>

Done when:
1. <checkable condition>

Context:
- <link, fact, or related card key>

Evidence:
- <supporting number or run ID>

Recorded on <YYYY-MM-DD>.
Fingerprint: <rec-label>
```

**comment** (new evidence on an existing card)

```text
New:
- <evidence, or a new time window>
Impact change: <only if it changed>
Recorded on <YYYY-MM-DD>.
```

A comment says only what is new. The card already has the fingerprint.

Keep the last two lines of a card when editing it: the fingerprint is how a later
run finds it. It lives in the description and not in a label because every label
is a select option, and one option per card would fill the board's label list.

## Fingerprint

`board_keeper.py plan` computes it from the source plus the `stable_id`, or the
title and resource. It gives the same value as jira-space-keeper, so a card
imported from Jira with its `Fingerprint:` line still matches. A reworded title
changes it, which is why `plan` also returns similar titles.
