import copy
import datetime
import unittest

import board_keeper as keeper

NOW = datetime.datetime(2026, 12, 16, tzinfo=datetime.timezone.utc)

PROFILE = {
    "format": "lark-base/1",
    "version": 1,
    "board": "OPS",
    "fields": {
        "key": "Key",
        "summary": "Summary",
        "type": "Type",
        "status": "Status",
        "description": "Description",
        "labels": "Labels",
        "created": "Created",
    },
    "key": {"mode": "sequential", "prefix": "OPS-"},
    "statuses": {"initial": "To Do", "done": ["Done"], "complete_as": "In Review"},
    "kinds": {"task": {"type": "Task", "labels": ["task"]}},
    "severity": {"target": "labels", "map": {"high": "sev-high"}},
    "epics": {"type": "Epic", "inbox": {"key": "OPS-1", "summary": "Pending - Missing Epic"}},
    "labels": {"known": {"task": "Work", "sev-high": "High"}},
}

FIELDS = [
    {"name": "Key", "type": "text"},
    {"name": "Summary", "type": "text"},
    {"name": "Description", "type": "text"},
    {"name": "Created", "type": "datetime"},
    {"name": "Type", "type": "select", "options": [{"name": "Task"}, {"name": "Epic"}]},
    {"name": "Status", "type": "select", "options": [{"name": "To Do"}, {"name": "In Review"}, {"name": "Done"}]},
    {"name": "Labels", "type": "select", "options": [{"name": "task"}]},
]


def card(number, summary, **changes):
    values = {
        "record_id": f"rec{number}",
        "Key": f"OPS-{number}",
        "Summary": summary,
        "Type": ["Task"],
        "Status": ["To Do"],
        "Labels": ["task"],
        "Description": None,
        "Created": "2026-12-01T10:00:00.000+07:00",
    }
    values.update(changes)
    return values


INBOX = card(1, "Pending - Missing Epic", Type=["Epic"])


def batch(*records):
    return {"source": "sre-investigation", "records": list(records)}


class FingerprintTest(unittest.TestCase):
    def test_matches_the_label_jira_space_keeper_gives_the_same_record(self):
        record = {"title": "p99 latency doubled on checkout-api", "resource": "checkout-api"}
        self.assertEqual(keeper.fingerprint("sre-investigation", record), ("rec-5b43b5690053", "title+resource"))

    def test_stable_id_wins_over_a_reworded_title(self):
        record = {"title": "any wording", "stable_id": "INV-2026-10-06-03"}
        self.assertEqual(keeper.fingerprint("sre-investigation", record), ("rec-148c9113066d", "stable_id"))


class PlanTest(unittest.TestCase):
    def test_finds_a_card_by_the_fingerprint_in_its_description(self):
        record = {"title": "Rotate staging TLS certificates"}
        label, _ = keeper.fingerprint("sre-investigation", record)
        filed = card(7, "Reworded since", Status=["Done"], Description=f"Why:\n- x\n\nFingerprint: {label}")
        result = keeper.plan(batch(record), [INBOX, filed], PROFILE, NOW)["records"][0]
        self.assertEqual([(match["key"], match["open"]) for match in result["exact"]], [("OPS-7", False)])

    def test_next_key_follows_the_highest_number_not_the_row_count(self):
        cards = [INBOX, card(9, "a"), card(10, "b")]
        self.assertEqual(keeper.next_key(cards, PROFILE), "OPS-11")

    def test_reports_a_key_given_to_two_cards(self):
        self.assertEqual(keeper.duplicate_keys([INBOX, card(9, "a"), card(9, "b")], PROFILE), ["OPS-9"])

    def test_similar_keeps_old_open_cards_and_drops_old_closed_ones(self):
        old = "2025-01-01T10:00:00.000+07:00"
        cards = [
            card(2, "Rotate TLS certificates on staging", Created=old),
            card(3, "Rotate TLS certificates on staging", Created=old, Status=["Done"]),
            card(4, "Upgrade the broker"),
        ]
        similar = keeper.find_similar({"title": "Rotate staging TLS certificates"}, cards, PROFILE, NOW)
        self.assertEqual([match["key"] for match in similar], ["OPS-2"])

    def test_marks_the_second_of_two_identical_records(self):
        record = {"title": "Disk full on db-2"}
        records = keeper.plan(batch(record, dict(record)), [INBOX], PROFILE, NOW)["records"]
        self.assertEqual(records[1]["same_as_index"], 0)

    def test_open_epics_leave_out_closed_ones(self):
        closed = card(5, "Cost - Old", Type=["Epic"], Status=["Done"])
        self.assertEqual([epic["key"] for epic in keeper.open_epics([INBOX, closed], PROFILE)], ["OPS-1"])


class ProfileTest(unittest.TestCase):
    def profile_card(self, block):
        return card(8, "Board profile", Labels=["space-keeper-profile"], Description=f"Intro\n\n```\n{block}\n```")

    def validate(self, profile):
        return keeper.validate_profile(profile, [INBOX], FIELDS, keeper.option_names(FIELDS, []))

    def test_reads_json_from_the_profile_card(self):
        status, profile, _ = keeper.read_profile([self.profile_card('{"format": "lark-base/1", "version": 4}')])
        self.assertEqual((status, profile["version"]), ("ok", 4))

    def test_recognizes_a_profile_imported_from_jira(self):
        block = "schema: 2\nkinds:\n  task:\n    issue_type: Task"
        self.assertEqual(keeper.read_profile([self.profile_card(block)])[0], "legacy")

    def test_a_label_without_an_option_is_reported_apart_from_problems(self):
        self.assertEqual(self.validate(PROFILE), ([], ["sev-high"]))

    def test_a_renamed_field_is_a_problem(self):
        profile = copy.deepcopy(PROFILE)
        profile["fields"]["status"] = "State"
        self.assertEqual(self.validate(profile)[0], ["fields.status: the table has no field 'State'"])

    def test_a_type_the_table_lacks_is_a_problem(self):
        profile = copy.deepcopy(PROFILE)
        profile["kinds"]["task"]["type"] = "Chore"
        self.assertEqual(self.validate(profile)[0], ["'Chore' is not an option of Type"])

    def severity_field_profile(self, option):
        profile = copy.deepcopy(PROFILE)
        profile["fields"]["severity"] = "Severity"
        profile["severity"] = {"target": "severity", "map": {"high": option}}
        profile["labels"]["known"] = {"task": "Work"}
        return profile

    def validate_with_severity_field(self, profile):
        fields = FIELDS + [{"name": "Severity", "type": "select", "options": [{"name": "High"}]}]
        return keeper.validate_profile(profile, [INBOX], fields, keeper.option_names(fields, []))

    def test_severity_can_live_in_its_own_field(self):
        self.assertEqual(self.validate_with_severity_field(self.severity_field_profile("High")), ([], []))

    def test_a_severity_the_field_lacks_is_a_problem(self):
        problems, _ = self.validate_with_severity_field(self.severity_field_profile("Critical"))
        self.assertEqual(problems, ["'Critical' is not an option of Severity"])

    def test_a_severity_target_without_its_field_is_a_problem(self):
        profile = self.severity_field_profile("High")
        del profile["fields"]["severity"]
        problems, _ = self.validate_with_severity_field(profile)
        self.assertEqual(problems, ["severity.target is 'severity' but fields.severity is not set"])

    def test_a_required_field_the_table_lacks_is_a_problem(self):
        profile = copy.deepcopy(PROFILE)
        profile["kinds"]["task"]["requires"] = ["Risk Type"]
        self.assertEqual(self.validate(profile)[0], ["kinds.task.requires: the table has no field 'Risk Type'"])


class AddOptionTest(unittest.TestCase):
    FIELD = {
        "name": "Labels",
        "type": "select",
        "multiple": True,
        "default_value": None,
        "options": [{"name": "a", "hue": "Red"}],
        "remaining_options_count": 1,
        "truncated": True,
    }

    def search(self, *names):
        return {"field_name": "Labels", "total": len(names), "options": [{"name": name} for name in names]}

    def test_keeps_the_option_field_get_truncated(self):
        definition = keeper.field_with_options(self.FIELD, self.search("a", "b"), ["c"])
        self.assertEqual([option["name"] for option in definition["options"]], ["a", "b", "c"])

    def test_refuses_an_incomplete_list_because_the_update_would_delete_options(self):
        with self.assertRaises(keeper.InputError):
            keeper.field_with_options(self.FIELD, self.search("a"), ["c"])

    def test_refuses_an_option_that_differs_only_in_case(self):
        with self.assertRaises(keeper.InputError):
            keeper.field_with_options(self.FIELD, self.search("a", "b"), ["B"])


class VerifyTest(unittest.TestCase):
    def test_ignores_option_order_and_the_name_added_to_a_person(self):
        stored = card(2, "T", Labels=["task", "x"], Owner=[{"id": "ou_1", "name": "A"}])
        payload = {"create_records": [{"Key": "OPS-2", "Labels": ["x", "task"], "Owner": [{"id": "ou_1"}]}]}
        self.assertTrue(keeper.verify(payload, [stored], PROFILE)[0]["ok"])

    def test_reports_a_dropped_label(self):
        payload = {"update_records": {"rec2": {"Labels": ["task", "x"]}}}
        result = keeper.verify(payload, [card(2, "T")], PROFILE)[0]
        self.assertEqual([mismatch["field"] for mismatch in result["mismatches"]], ["Labels"])

    def test_a_key_taken_by_two_cards_is_not_ok(self):
        payload = {"create_records": [{"Key": "OPS-2"}]}
        result = keeper.verify(payload, [card(2, "mine"), card(2, "theirs")], PROFILE)[0]
        self.assertEqual((result["found"], result["ok"]), (2, False))


class VerifyAutoKeyTest(unittest.TestCase):
    PROFILE = {**PROFILE, "key": {"mode": "auto", "prefix": "OPS-"}}
    PAYLOAD = {"create_records": [{"Summary": "Rotate certificates", "Parent": [{"id": "rec1"}]}]}

    def test_finds_the_card_by_the_record_id_lark_returned_and_reads_its_key(self):
        stored = card(42, "Rotate certificates", Parent=[{"id": "rec1"}])
        result = keeper.verify(self.PAYLOAD, [INBOX, stored], self.PROFILE, {"record_id_list": ["rec42"]})[0]
        self.assertEqual((result["found"], result["key"], result["ok"]), (1, "OPS-42", True))

    def test_reports_a_parent_that_was_not_stored(self):
        stored = card(42, "Rotate certificates", Parent=[])
        result = keeper.verify(self.PAYLOAD, [stored], self.PROFILE, {"record_id_list": ["rec42"]})[0]
        self.assertEqual([mismatch["field"] for mismatch in result["mismatches"]], ["Parent"])

    def test_refuses_a_create_without_the_response(self):
        with self.assertRaises(keeper.InputError):
            keeper.verify(self.PAYLOAD, [INBOX], self.PROFILE)

    def test_refuses_a_response_that_lists_fewer_cards_than_were_sent(self):
        with self.assertRaises(keeper.InputError):
            keeper.verify(self.PAYLOAD, [INBOX], self.PROFILE, {"record_id_list": []})

    def test_an_update_needs_no_create_response(self):
        payload = {"update_records": {"rec42": {"Status": ["Done"]}}}
        self.assertTrue(keeper.verify(payload, [card(42, "T", Status=["Done"])], self.PROFILE)[0]["ok"])


class ScanTest(unittest.TestCase):
    def test_masks_a_password_in_a_connection_string(self):
        text = "connects with postgres://app:" + "hunter2" + "@db.internal/orders"
        hits = keeper.scan(batch({"title": "x", "evidence": [text]}))
        self.assertEqual([hit["masked"] for hit in hits], ["postgres://****:****@"])


if __name__ == "__main__":
    unittest.main()
