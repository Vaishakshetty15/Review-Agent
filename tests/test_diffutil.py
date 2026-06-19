from diffutil import changed_line_numbers


def test_modified_line_is_reported():
    base = "a\nb\nc"
    head = "a\nB\nc"
    assert changed_line_numbers(base, head) == {2}


def test_inserted_line_is_reported():
    base = "a\nb"
    head = "a\nx\nb"
    assert changed_line_numbers(base, head) == {2}


def test_deletion_only_reports_nothing():
    base = "a\nb\nc"
    head = "a\nc"
    assert changed_line_numbers(base, head) == set()


def test_new_file_reports_all_lines():
    assert changed_line_numbers("", "x\ny\nz") == {1, 2, 3}


def test_identical_files_report_nothing():
    assert changed_line_numbers("a\nb\n", "a\nb\n") == set()
