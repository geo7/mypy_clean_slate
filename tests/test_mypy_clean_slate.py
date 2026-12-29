from __future__ import annotations

import pathlib
import textwrap

from mypy_clean_slate import __version__, main


def test_version() -> None:
    # Ensure toml version is in sync with package version.
    with open("pyproject.toml") as f:
        pyproject_version = [line for line in f if line.startswith("version = ")]
    assert len(pyproject_version) == 1
    assert pyproject_version[0].strip().split(" = ")[-1].replace('"', "") == __version__


def test_mypy_clean_slate_usage(tmp_path: pathlib.Path) -> None:
    # atm this is a pretty broad usage test - just checks that things are, pretty much,
    # working as expected.
    py_file_before_fix = textwrap.dedent(
        """
    from __future__ import annotations


    def add(*, arg_1, arg_2):
        return arg_1 + arg_2


    add(arg_1=1, arg_2="s") # inline comment.


    def useless_sub(*, arg_1: float, arg_2: Sequence):
        return add(arg_1=arg_1, arg_2="what") - arg_2


    useless_sub(arg_1=3, arg_2=4)
    useless_sub(arg_1=3, arg_2="4")


    def has_preexisting_ignore(arg_1: Sequence):  # type: ignore[name-defined]
        return None
    """,
    ).strip()

    py_file_after_fix = textwrap.dedent(
        """
from __future__ import annotations


def add(*, arg_1, arg_2):  # type: ignore[no-untyped-def]
    return arg_1 + arg_2


add(arg_1=1, arg_2="s")  # type: ignore[no-untyped-call] # inline comment.


def useless_sub(*, arg_1: float, arg_2: Sequence):  # type: ignore[name-defined, no-untyped-def]
    return add(arg_1=arg_1, arg_2="what") - arg_2  # type: ignore[no-untyped-call]


useless_sub(arg_1=3, arg_2=4)
useless_sub(arg_1=3, arg_2="4")


def has_preexisting_ignore(arg_1: Sequence):  # type: ignore[name-defined, no-untyped-def]
    return None
    """.strip(),
    )

    python_file = pathlib.Path(tmp_path, "file_to_check.py")
    python_file.write_text(py_file_before_fix, encoding="utf8")

    # there's probably a much nicer way to write these tests.
    report_output = pathlib.Path(tmp_path, "testing_report_output.txt")
    report_output.write_text(
        main.generate_mypy_error_report(path_to_code=python_file, mypy_flags=[""]),
        encoding="utf8",
    )

    main.add_type_ignores(report_output=report_output)
    assert python_file.read_text(encoding="utf8").strip() == py_file_after_fix


def test_no_duplicate_codes_added(tmp_path: pathlib.Path) -> None:
    """Ensure duplicate ignore messages aren't applied."""
    py_file_before_fix = textwrap.dedent(
        """
    from __future__ import annotations

    object().foo, object().bar
    """,
    ).strip()

    py_file_after_fix = textwrap.dedent(
        """
    from __future__ import annotations

    object().foo, object().bar  # type: ignore[attr-defined]
    """,
    ).strip()

    python_file = pathlib.Path(tmp_path, "file_to_check.py")
    python_file.write_text(py_file_before_fix, encoding="utf8")

    report_output = pathlib.Path(tmp_path, "testing_report_output.txt")
    report_output.write_text(
        main.generate_mypy_error_report(path_to_code=python_file, mypy_flags=[""]),
        encoding="utf8",
    )

    main.add_type_ignores(report_output=report_output)
    assert python_file.read_text(encoding="utf8").strip() == py_file_after_fix


def test_custom_mypy_flags(tmp_path: pathlib.Path) -> None:
    """Ensure custom mypy flags are respected."""
    py_file_before_fix = textwrap.dedent(
        """
    def f(x):
        return x ** 2

    def main() -> int:
        y = f(12)
        return 0

    if __name__ == '__main__':
        raise SystemExit(main())
    """,
    ).strip()

    py_file_after_fix = textwrap.dedent(
        """
    def f(x):
        return x ** 2

    def main() -> int:
        y = f(12)  # type: ignore[no-untyped-call]
        return 0

    if __name__ == '__main__':
        raise SystemExit(main())
    """,
    ).strip()

    python_file = pathlib.Path(tmp_path, "file_to_check.py")
    python_file.write_text(py_file_before_fix, encoding="utf8")

    # there's probably a much nicer way to write these tests.
    report_output = pathlib.Path(tmp_path, "testing_report_output.txt")
    report_output.write_text(
        main.generate_mypy_error_report(
            path_to_code=python_file,
            mypy_flags=["--disallow-untyped-calls"],
        ),
        encoding="utf8",
    )

    main.add_type_ignores(report_output=report_output)
    assert python_file.read_text(encoding="utf8").strip() == py_file_after_fix


def test_cli_option_aliases() -> None:
    """Ensure hyphenated and underscored long options both work."""
    parser = main.create_parser()
    args_hyphen = parser.parse_args(
        [
            "--generate-mypy-error-report",
            "--path-to-code",
            "src",
            "--add-type-ignore",
            "--remove-unused",
            "--mypy-report-output",
            "report.txt",
            "--mypy-flags=--disallow-untyped-calls",
        ],
    )

    assert args_hyphen.generate_mypy_error_report is True
    assert args_hyphen.path_to_code == "src"
    assert args_hyphen.add_type_ignore is True
    assert args_hyphen.remove_unused is True
    assert args_hyphen.mypy_report_output == "report.txt"
    assert args_hyphen.mypy_flags == "--disallow-untyped-calls"

    args_underscore = parser.parse_args(
        [
            "--generate_mypy_error_report",
            "--path_to_code",
            "src",
            "--add_type_ignore",
            "--remove_unused",
            "--mypy_report_output",
            "report.txt",
            "--mypy_flags=--disallow-untyped-calls",
        ],
    )

    assert args_underscore.generate_mypy_error_report is True
    assert args_underscore.path_to_code == "src"
    assert args_underscore.add_type_ignore is True
    assert args_underscore.remove_unused is True
    assert args_underscore.mypy_report_output == "report.txt"
    assert args_underscore.mypy_flags == "--disallow-untyped-calls"


def test_custom_mypy_config_file(tmp_path: pathlib.Path) -> None:
    """
    Ensure passing --config-file uses mypy settings from that file.

    Default behaviour is to use --strict, but if arguments are passed they're
    used instead. One of the arguments might be a config file (which might make
    things easier if there are a lot of arguments to pass).

    This test is just making explicit the use of config file being passed in as
    an argument.
    """
    py_file_before_fix = textwrap.dedent(
        """
    def f(x):
        return x ** 2

    def main() -> int:
        y = f(12)
        return 0

    if __name__ == '__main__':
        raise SystemExit(main())
    """,
    ).strip()

    py_file_after_fix = textwrap.dedent(
        """
    def f(x):
        return x ** 2

    def main() -> int:
        y = f(12)  # type: ignore[no-untyped-call]
        return 0

    if __name__ == '__main__':
        raise SystemExit(main())
    """,
    ).strip()

    mypy_config_file = pathlib.Path(tmp_path, "mypy.toml")

    # Config that enables only disallow_untyped_calls, for the python above
    # we'd typically get a couple of errors, using this config (instead of
    # --strict) will raise only the no-untyped-def error.
    mypy_config_file.write_text(
        textwrap.dedent(
            """
            [tool.mypy]
            disallow_untyped_calls = true
            """,
        ).strip()
        + "\n",
        encoding="utf8",
    )

    python_file = pathlib.Path(tmp_path, "file_to_check.py")
    python_file.write_text(py_file_before_fix, encoding="utf8")

    report_output = pathlib.Path(tmp_path, "testing_report_output.txt")
    report_output.write_text(
        main.generate_mypy_error_report(
            path_to_code=python_file,
            mypy_flags=["--config-file", str(mypy_config_file)],
        ),
        encoding="utf8",
    )

    main.add_type_ignores(report_output=report_output)
    assert python_file.read_text(encoding="utf8").strip() == py_file_after_fix


def test_remove_used_ignores(tmp_path: pathlib.Path) -> None:
    """Ensure unused ignores raised as errors are removed."""
    py_file_before_fix = textwrap.dedent(
        """
    def f(x : float) -> float:
        return x ** 2  # type: ignore

    def main() -> int:
        x = f(12)  # type: ignore[no-untyped-call]
        y = f("foo")  # type: ignore[no-untyped-call, arg-type]
        z = f("foo")  # type: ignore[arg-type, no-untyped-call]
        return 0

    if __name__ == '__main__':
        raise SystemExit(main())
    """,
    ).strip()

    py_file_after_fix = textwrap.dedent(
        """
    def f(x : float) -> float:
        return x ** 2

    def main() -> int:
        x = f(12)
        y = f("foo")  # type: ignore[arg-type]
        z = f("foo")  # type: ignore[arg-type]
        return 0

    if __name__ == '__main__':
        raise SystemExit(main())
    """,
    ).strip()

    python_file = pathlib.Path(tmp_path, "file_to_check.py")
    python_file.write_text(py_file_before_fix, encoding="utf8")

    # there's probably a much nicer way to write these tests.
    report_output = pathlib.Path(tmp_path, "testing_report_output.txt")
    report_output.write_text(
        main.generate_mypy_error_report(
            path_to_code=python_file,
            mypy_flags=[""],
        ),
        encoding="utf8",
    )
    main.remove_unused_ignores(report_output=report_output)
    main.add_type_ignores(report_output=report_output)
    assert python_file.read_text(encoding="utf8").strip() == py_file_after_fix


def test_hash_in_string_literal() -> None:
    """Ensure that '#' in a string literal is not treated as a comment."""
    line = 'my_string = "hello #world"'
    code, comment = main.extract_code_comment(line=line)
    assert code == line
    assert comment == ""


def test_comments_in_multiline_statements(tmp_path: pathlib.Path) -> None:
    source = tmp_path / "example.py"
    source.write_text(
        "class Foo:\n"
        "    bar: dict = {  # noqa: RUF012\n"
        '        "int": int,\n'
        "    }\n"
        "items: list[int] = [\n"
        '    "#",  # second comment\n'
        "]\n",
        encoding="utf8",
    )

    main.update_files(file_updates=[(str(source), 1, "type-arg"), (str(source), 5, "list-item")])

    assert source.read_text(encoding="utf8") == (
        "class Foo:\n"
        "    bar: dict = {  # type: ignore[type-arg] # noqa: RUF012\n"
        '        "int": int,\n'
        "    }\n"
        "items: list[int] = [\n"
        '    "#",  # type: ignore[list-item] # second comment\n'
        "]\n"
    )
