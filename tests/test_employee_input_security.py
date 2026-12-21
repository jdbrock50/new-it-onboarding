"""Security-focused validation for new employee identities and history writes."""

from dataclasses import replace
from datetime import date, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from src import history
from src.config import GOOGLE_DOMAIN
from src.employee import Employee, validate_new_employee
from src.input_validation import (
    clean_text,
    parse_additional_programs,
    parse_start_date,
    validate_email,
)
from src.username import (
    MAX_USERNAME_LENGTH,
    append_numeric_suffix,
    generate_base_username,
    generate_middle_initial_username,
    resolve_username,
)


def make_employee(**overrides):
    """Build a complete fictional employee model, without production data."""
    employee = Employee(
        first_name="José",
        middle_name="Ángel",
        last_name="Muñoz",
        job_title="Teacher",
        program="Educación",
        department="Example Department",
        additional_programs=["Música", "Program, Two"],
        location="Test Campus",
        supervisor="Test Supervisor",
        start_date=date(2027, 1, 11),
        personal_email="jose+onboarding@example.org",
        device_needs=["Chromebook"],
    )
    return replace(employee, **overrides)


class TestInputValidation(TestCase):
    def test_clean_text_preserves_unicode_and_accepts_trimmed_optional_values(self):
        self.assertEqual(clean_text(" José O’Connor "), "José O’Connor")
        self.assertEqual(clean_text("  ", allow_empty=True), "")

    def test_rejects_controls_multiline_formatting_and_invalid_types(self):
        invalid = [
            "Alex\nExample", "Alex\rExample", "Alex\x1b[31m",
            "Alex\x00", "Alex\tExample", "Alex\u202eExample",
            "Alex\u2028Example", "Alex\u2029Example", "Alex\ud800",
            None, 23, "", "x" * 257,
        ]
        for value in invalid:
            with self.subTest(value=repr(value)):
                with self.assertRaises(ValueError):
                    clean_text(value)

    def test_valid_email_preserves_case_plus_addressing_and_idn(self):
        for value in (
            "User+tag@EXAMPLE.ORG", "a.b@example.org",
            "User@ejémplo.org", "o'connor@example.org",
        ):
            with self.subTest(value=value):
                self.assertEqual(validate_email(f" {value} "), value)

    def test_invalid_email_shapes_rejected(self):
        for value in (
            "no-at", "a@@example.org", "@example.org",
            "a..b@example.org", ".a@example.org", "a.@example.org",
            "a b@example.org", "A <a@example.org>", "a@example",
            "a@-example.org", "a@example-.org", "a@example..org",
            "a@exa_mple.org", "a@example.org.",
            "x" * 65 + "@example.org",
            "a" * 64 + "@" + "b" * 63 + "." + "c" * 63 + "." + "d" * 63,
            "a@" + "é" * 64 + ".org",
            "a@\u200bexample.org", "résumé@example.org",
        ):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    validate_email(value)

    def test_strict_start_date_formats_and_calendar_validation(self):
        self.assertEqual(parse_start_date(" 2028-02-29 "), date(2028, 2, 29))
        for value in ("20270111", "2027-W01-1", "2027-1-1", "2027-02-29"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    parse_start_date(value)

    def test_program_list_preserves_unicode_order_and_optional_input(self):
        self.assertEqual(
            parse_additional_programs(" Música, , Arte, Música "),
            ["Música", "Arte", "Música"],
        )
        self.assertEqual(parse_additional_programs(" , , "), [])

    def test_program_list_rejects_excessive_items_or_unsafe_text(self):
        for value in ("x," * 33, "x" * 257, "x" * 2049, "Arts\nScience"):
            with self.subTest(value=repr(value)):
                with self.assertRaises(ValueError):
                    parse_additional_programs(value)


class TestUsernameSecurity(TestCase):
    def test_truncation_preserves_base_middle_order_and_suffixes(self):
        last = "L" * 100
        base = generate_base_username("Avery", last)
        middle = generate_middle_initial_username("Avery", "Beth", last)
        self.assertEqual(len(base), MAX_USERNAME_LENGTH)
        self.assertEqual(len(middle), MAX_USERNAME_LENGTH)
        self.assertEqual(base, "a" + "l" * 63)
        self.assertEqual(middle, "ab" + "l" * 62)
        reserved = {base.upper(), middle, append_numeric_suffix(base, 1)}
        self.assertEqual(
            resolve_username("Avery", last, reserved, "Beth"),
            "a" + "l" * 62 + "2",
        )
        self.assertEqual(
            append_numeric_suffix(base, 10),
            "a" + "l" * 61 + "10",
        )
        self.assertEqual(
            len(make_employee(last_name=last).username_with_number(123)),
            MAX_USERNAME_LENGTH,
        )

    def test_reserved_names_are_skipped_even_when_directory_omits_them(self):
        self.assertEqual(resolve_username("A", "Buse", set()), "abuse1")
        self.assertEqual(resolve_username("P", "Ostmaster", set()), "postmaster1")
        self.assertEqual(
            resolve_username("A", "Buse", {" ABUSE1 "}), "abuse2"
        )

    def test_middle_initial_path_rejects_unusable_required_names(self):
        for first, last in (("", "Example"), ("Avery", ""), ("李", "Example")):
            with self.subTest(first=first, last=last):
                with self.assertRaises(ValueError):
                    generate_middle_initial_username(first, "B", last)

    def test_rejects_digits_only_and_unsafe_name_components(self):
        for value in ("123", "1Alex", "Alex\x1b", "Alex\u202e"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    generate_base_username(value, "Example")

    def test_numeric_suffix_rejects_invalid_numbers_and_base(self):
        for number in (False, 0, -1, "1", 10 ** 63):
            with self.subTest(number=number):
                with self.assertRaises(ValueError):
                    append_numeric_suffix("example", number)
        with self.assertRaises(ValueError):
            append_numeric_suffix("invalid!", 1)

    def test_international_middle_name_preserved_with_fallback_username(self):
        employee = make_employee(middle_name="李")
        validate_new_employee(employee)
        self.assertEqual(employee.full_name, "José 李 Muñoz")
        self.assertEqual(employee.username_with_middle_initial(), "jmunoz")
        self.assertEqual(generate_middle_initial_username("José", "123", "Muñoz"), "jmunoz")


class TestNewEmployeeValidation(TestCase):
    def test_valid_employee_unchanged(self):
        employee = make_employee(department="")
        original = replace(employee)
        validate_new_employee(employee)
        self.assertEqual(employee, original)

    def test_invalid_employee_fields_rejected(self):
        cases = (
            {"first_name": "123"},
            {"last_name": "李"},
            {"middle_name": "A\u202e"},
            {"job_title": "Teacher\nOther"},
            {"program": ""},
            {"location": None},
            {"supervisor": "x" * 257},
            {"department": "a\x00"},
            {"personal_email": "invalid"},
            {"start_date": datetime(2027, 1, 11)},
            {"device_needs": "Windows"},
            {"device_needs": [23]},
            {"device_needs": ["Unsupported"]},
            {"additional_programs": "Arts"},
            {"additional_programs": [""]},
            {"additional_programs": ["x"] * 33},
        )
        for overrides in cases:
            with self.subTest(overrides=overrides):
                with self.assertRaises(ValueError):
                    validate_new_employee(make_employee(**overrides))


class TestNewHistoryValidation(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.data_dir = Path(temp.name) / "data"
        self.history_file = self.data_dir / "history.csv"
        for name, value in (
            ("DATA_DIR", self.data_dir),
            ("HISTORY_FILE", self.history_file),
        ):
            patcher = patch.object(history, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_invalid_employee_does_not_create_directory_or_history(self):
        with self.assertRaises(ValueError):
            history.save_onboarding_record(make_employee(personal_email="invalid"))
        self.assertFalse(self.data_dir.exists())

    def test_invalid_resolved_email_does_not_create_history(self):
        for email in (
            "invalid", "a@example.org", f"abuse@{GOOGLE_DOMAIN}",
            f"a@{GOOGLE_DOMAIN}.example.org", 0,
        ):
            with self.subTest(email=email):
                with self.assertRaises(ValueError):
                    history.save_onboarding_record(make_employee(), shore_email=email)
                self.assertFalse(self.data_dir.exists())

    def test_valid_new_write_preserves_unicode_and_case(self):
        email = f"JMUNOZ@{GOOGLE_DOMAIN.upper()}"
        history.save_onboarding_record(make_employee(), shore_email=email)
        row = history.load_onboarding_history()[0]
        self.assertEqual(row["shore_email"], email)
        self.assertEqual(row["first_name"], "José")
        self.assertEqual(row["last_name"], "Muñoz")
        original = self.history_file.read_bytes()
        with self.assertRaises(ValueError):
            history.save_onboarding_record(make_employee(personal_email="invalid"))
        self.assertEqual(self.history_file.read_bytes(), original)

    def test_reading_legacy_rows_does_not_validate_or_rewrite_them(self):
        history.write_onboarding_history([{"first_name": "Legacy", "personal_email": ""}])
        original = self.history_file.read_bytes()
        self.assertEqual(history.load_onboarding_history()[0]["first_name"], "Legacy")
        self.assertEqual(self.history_file.read_bytes(), original)
