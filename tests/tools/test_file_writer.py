
import asyncio
from pathlib import Path
from types import SimpleNamespace

import pytest

from tools import file_writer as fw


# ─────────────────────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────────────────────

def text_of(result) -> str:
    """Check the MCP response shape and return the message text."""
    assert isinstance(result, list), "tool must return a list"
    assert len(result) == 1, "tool must return exactly one item"
    assert result[0].type == "text"
    return result[0].text


def write(path, content="hello"):
    """Call the synchronous core function and return the message text."""
    return text_of(fw._write_file(str(path), content))


def assert_nothing_created(sandbox):
    """A rejected write must leave no file or folder behind."""
    assert list(sandbox.docs.rglob("*")) == [], "rejected write left files behind"


# ─────────────────────────────────────────────────────────────
# FIXTURES
# ─────────────────────────────────────────────────────────────

@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    """
    Point the writer at a temporary world.

    Replaces the module variables the writer reads, plus the one
    config setting it reads. monkeypatch restores all of them
    automatically after each test.
    """
    docs = (tmp_path / "docs").resolve()
    outside = (tmp_path / "outside").resolve()
    docs.mkdir()
    outside.mkdir()

    monkeypatch.setattr(fw, "_resolved_allowed_dirs", [docs])
    monkeypatch.setattr(fw, "_allowed_extensions", {".txt", ".md"})
    monkeypatch.setattr(fw, "_excluded_dirs", {"__pycache__"})
    monkeypatch.setattr(fw.config, "MAX_PATH_LENGTH", 260)

    return SimpleNamespace(root=tmp_path.resolve(), docs=docs, outside=outside)


@pytest.fixture
def init_env(sandbox, monkeypatch):
    """A fully valid config, used by the initialize_writer_tool tests."""
    cfg = fw.config
    monkeypatch.setattr(cfg, "ALLOWED_DIRECTORIES", [sandbox.docs])
    monkeypatch.setattr(cfg, "WRITE_ALLOWED_DIRECTORIES", [sandbox.docs])
    monkeypatch.setattr(cfg, "ALLOWED_WRITE_EXTENSIONS", [".TXT", ".md"])
    monkeypatch.setattr(cfg, "EXCLUDED_DIRECTORIES", ["__PyCache__"])
    monkeypatch.setattr(cfg, "MAX_PATH_LENGTH", 260)
    return sandbox


# ═════════════════════════════════════════════════════════════
# 0. SANITY: is the isolation setup working?
# ═════════════════════════════════════════════════════════════

@pytest.mark.unit
class TestSandboxSetup:

    def test_path_inside_docs_is_allowed(self, sandbox):
        assert fw._is_path_allowed(sandbox.docs / "a.txt") is True

    def test_path_outside_docs_is_not_allowed(self, sandbox):
        assert fw._is_path_allowed(sandbox.outside / "a.txt") is False


# ═════════════════════════════════════════════════════════════
# 1. HAPPY PATH
# ═════════════════════════════════════════════════════════════

@pytest.mark.correctness
class TestHappyPath:

    def test_new_file_is_created_with_correct_content(self, sandbox):
        target = sandbox.docs / "report.txt"

        message = write(target, "hello world")

        assert "File written successfully" in message
        assert "Overwritten: False" in message
        assert target.exists()
        assert target.read_bytes() == b"hello world"

    def test_overwrite_reports_true_and_replaces_content(self, sandbox):
        target = sandbox.docs / "report.txt"

        first = write(target, "first version")
        second = write(target, "second version")

        assert "Overwritten: False" in first
        assert "Overwritten: True" in second
        assert target.read_bytes() == b"second version"

    def test_missing_parent_folders_are_created(self, sandbox):
        target = sandbox.docs / "a" / "b" / "c" / "deep.md"

        message = write(target, "deep content")

        assert "File written successfully" in message
        assert target.read_bytes() == b"deep content"

    def test_reported_bytes_match_size_on_disk(self, sandbox):
        target = sandbox.docs / "unicode.txt"
        content = "héllo ✓\nsecond line\n"   # multi-byte characters
        expected = len(content.encode("utf-8"))

        message = write(target, content)

        assert f"Bytes written: {expected}" in message
        assert target.stat().st_size == expected

    def test_newlines_are_preserved_exactly(self, sandbox):
        """newline='' means \\n must NOT become \\r\\n on Windows."""
        target = sandbox.docs / "lines.txt"

        write(target, "a\nb\nc")

        assert target.read_bytes() == b"a\nb\nc"

    def test_empty_content_is_allowed(self, sandbox):
        target = sandbox.docs / "empty.txt"

        message = write(target, "")

        assert "File written successfully" in message
        assert target.read_bytes() == b""

    def test_surrounding_whitespace_in_path_is_stripped(self, sandbox):
        target = sandbox.docs / "trim.txt"

        message = text_of(fw._write_file(f"   {target}   ", "x"))

        assert "File written successfully" in message
        assert target.exists()

    def test_response_contains_the_path(self, sandbox):
        target = sandbox.docs / "where.txt"

        message = write(target, "x")

        assert str(target) in message


# ═════════════════════════════════════════════════════════════
# 2. INPUT VALIDATION
# ═════════════════════════════════════════════════════════════

@pytest.mark.edge_case
class TestInputValidation:

    @pytest.mark.parametrize(
        "bad_path, bad_content",
        [
            (123, "text"),
            (None, "text"),
            (["a.txt"], "text"),
            ("ok.txt", 123),
            ("ok.txt", None),
            ("ok.txt", {"k": "v"}),
        ],
    )
    def test_non_string_inputs_are_rejected(self, sandbox, bad_path, bad_content):
        message = text_of(fw._write_file(bad_path, bad_content))

        assert message.startswith("Error:")
        assert "must both be text" in message
        assert_nothing_created(sandbox)

    @pytest.mark.parametrize("empty_path", ["", "   ", "\t\n"])
    def test_empty_or_whitespace_path_is_rejected(self, sandbox, empty_path):
        message = text_of(fw._write_file(empty_path, "x"))

        assert message.startswith("Error:")
        assert "cannot be empty" in message
        assert_nothing_created(sandbox)

    def test_path_longer_than_limit_is_rejected(self, sandbox):
        long_path = "a" * 300 + ".txt"

        message = text_of(fw._write_file(long_path, "x"))

        assert message.startswith("Error:")
        assert "too long" in message
        assert_nothing_created(sandbox)

    def test_null_character_in_path_is_rejected(self, sandbox):
        message = text_of(fw._write_file(str(sandbox.docs / "a\x00.txt"), "x"))

        assert message.startswith("Error:")
        assert "null" in message.lower()
        assert_nothing_created(sandbox)

    def test_null_character_in_content_is_rejected(self, sandbox):
        target = sandbox.docs / "a.txt"

        message = write(target, "bad\x00content")

        assert message.startswith("Error:")
        assert "null" in message.lower()
        assert not target.exists()


# ═════════════════════════════════════════════════════════════
# 3. CONTENT SIZE LIMITS
# ═════════════════════════════════════════════════════════════

@pytest.mark.edge_case
class TestContentLimits:

    def test_content_exactly_at_limit_is_allowed(self, sandbox):
        target = sandbox.docs / "max.txt"
        content = "a" * fw.MAX_CONTENT_BYTES

        message = write(target, content)

        assert "File written successfully" in message
        assert target.stat().st_size == fw.MAX_CONTENT_BYTES

    def test_content_one_byte_over_limit_is_rejected(self, sandbox):
        target = sandbox.docs / "over.txt"
        content = "a" * (fw.MAX_CONTENT_BYTES + 1)

        message = write(target, content)

        assert message.startswith("Error:")
        assert "too large" in message
        assert not target.exists()

    def test_limit_counts_bytes_not_characters(self, sandbox):
        """'é' is 2 bytes in UTF-8, so half the characters can still exceed the limit."""
        target = sandbox.docs / "multibyte.txt"
        content = "é" * (fw.MAX_CONTENT_BYTES // 2 + 1)

        assert len(content) <= fw.MAX_CONTENT_BYTES   # fine by characters...
        message = write(target, content)

        assert "too large" in message                 # ...but too big in bytes
        assert not target.exists()


# ═════════════════════════════════════════════════════════════
# 4. FILE EXTENSIONS
# ═════════════════════════════════════════════════════════════

@pytest.mark.security
class TestExtensions:

    @pytest.mark.parametrize("name", ["evil.py", "run.exe", "script.bat"])
    def test_disallowed_extensions_are_rejected(self, sandbox, name):
        target = sandbox.docs / name

        message = write(target, "x")

        assert message.startswith("Error:")
        assert "not allowed" in message
        assert not target.exists()

    def test_file_with_no_extension_is_rejected(self, sandbox):
        target = sandbox.docs / "README"

        message = write(target, "x")

        assert "not allowed" in message
        assert not target.exists()

    def test_uppercase_extension_is_accepted(self, sandbox):
        target = sandbox.docs / "REPORT.TXT"

        message = write(target, "x")

        assert "File written successfully" in message
        assert target.exists()

    def test_double_extension_uses_the_last_one(self, sandbox):
        """'notes.txt.py' must be judged as .py, not .txt."""
        target = sandbox.docs / "notes.txt.py"

        message = write(target, "x")

        assert "not allowed" in message
        assert not target.exists()


# ═════════════════════════════════════════════════════════════
# 5. SECURITY
# ═════════════════════════════════════════════════════════════

@pytest.mark.security
class TestSecurity:

    def test_path_outside_write_directory_is_denied(self, sandbox):
        target = sandbox.outside / "stolen.txt"

        message = write(target, "x")

        assert "Access denied" in message
        assert not target.exists()

    def test_dot_dot_traversal_is_denied(self, sandbox):
        sneaky = sandbox.docs / ".." / "outside" / "escaped.txt"

        message = write(sneaky, "x")

        assert "Access denied" in message
        assert not (sandbox.outside / "escaped.txt").exists()

    def test_sibling_folder_with_similar_name_is_denied(self, sandbox):
        """'docs_evil' starts with 'docs' but is a different folder."""
        evil = sandbox.root / "docs_evil" / "a.txt"

        message = write(evil, "x")

        assert "Access denied" in message
        assert not evil.parent.exists()

    def test_excluded_folder_name_is_denied(self, sandbox):
        target = sandbox.docs / "__pycache__" / "a.txt"

        message = write(target, "x")

        assert "Access denied" in message
        assert not target.parent.exists()

    def test_path_pointing_at_a_directory_is_rejected(self, sandbox):
        folder = sandbox.docs / "folder.txt"
        folder.mkdir()

        message = write(folder, "x")

        assert message.startswith("Error:")
        assert "directory" in message
        assert folder.is_dir()

    def test_symlink_escape_is_denied(self, sandbox):
        link = sandbox.docs / "link"
        try:
            link.symlink_to(sandbox.outside, target_is_directory=True)
        except (OSError, NotImplementedError):
            pytest.skip("Symlink creation not permitted on this system")

        message = write(link / "escaped.txt", "x")

        assert "Access denied" in message
        assert not (sandbox.outside / "escaped.txt").exists()

    def test_access_denied_message_does_not_reveal_allowed_paths(self, sandbox):
        message = write(sandbox.outside / "a.txt", "x")

        assert str(sandbox.docs) not in message


# ═════════════════════════════════════════════════════════════
# 6. SETUP AND FAILURE HANDLING
# ═════════════════════════════════════════════════════════════

@pytest.mark.unit
class TestInitialization:

    def test_tool_refuses_to_run_before_initialization(self, sandbox, monkeypatch):
        monkeypatch.setattr(fw, "_resolved_allowed_dirs", [])

        message = write(sandbox.docs / "a.txt", "x")

        assert message.startswith("Error:")
        assert "not initialized" in message

    def test_initializer_loads_and_normalizes_settings(self, init_env):
        fw.initialize_writer_tool()

        assert fw._resolved_allowed_dirs == [init_env.docs]
        assert fw._allowed_extensions == {".txt", ".md"}      # lowercased
        assert fw._excluded_dirs == {"__pycache__"}           # lowercased

    def test_write_dir_inside_a_read_dir_is_accepted(self, init_env, monkeypatch):
        sub = init_env.docs / "sub"
        monkeypatch.setattr(fw.config, "WRITE_ALLOWED_DIRECTORIES", [sub])

        fw.initialize_writer_tool()

        assert fw._resolved_allowed_dirs == [sub.resolve()]

    def test_initializer_fails_when_setting_is_missing(self, init_env, monkeypatch):
        monkeypatch.delattr(fw.config, "EXCLUDED_DIRECTORIES")

        with pytest.raises(RuntimeError, match="EXCLUDED_DIRECTORIES"):
            fw.initialize_writer_tool()

    def test_initializer_fails_when_setting_has_wrong_type(self, init_env, monkeypatch):
        monkeypatch.setattr(fw.config, "MAX_PATH_LENGTH", "260")

        with pytest.raises(RuntimeError, match="wrong type"):
            fw.initialize_writer_tool()

    def test_initializer_fails_when_write_dirs_are_empty(self, init_env, monkeypatch):
        monkeypatch.setattr(fw.config, "WRITE_ALLOWED_DIRECTORIES", [])

        with pytest.raises(RuntimeError, match="empty"):
            fw.initialize_writer_tool()

    def test_initializer_fails_when_write_dir_is_outside_read_dirs(
        self, init_env, monkeypatch
    ):
        monkeypatch.setattr(
            fw.config, "WRITE_ALLOWED_DIRECTORIES", [init_env.outside]
        )

        with pytest.raises(RuntimeError, match="outside the read"):
            fw.initialize_writer_tool()


@pytest.mark.edge_case
class TestFailureHandling:

    def test_permission_error_returns_clean_message(self, sandbox, monkeypatch):
        def boom(self, *args, **kwargs):
            raise PermissionError("denied")

        monkeypatch.setattr(Path, "mkdir", boom)

        message = write(sandbox.docs / "sub" / "a.txt", "x")

        assert message.startswith("Error:")
        assert "permission denied" in message

    def test_os_error_returns_clean_message(self, sandbox, monkeypatch):
        def boom(self, *args, **kwargs):
            raise OSError("disk full")

        monkeypatch.setattr(Path, "mkdir", boom)

        message = write(sandbox.docs / "sub" / "a.txt", "x")

        assert message.startswith("Error:")
        assert "operating system error" in message
        assert "disk full" not in message        # internals must not leak


# ═════════════════════════════════════════════════════════════
# 7. THE PUBLIC ASYNC ENTRY POINT
# ═════════════════════════════════════════════════════════════

@pytest.mark.correctness
class TestAsyncWrapper:

    def test_async_entry_point_writes_a_file(self, sandbox):
        target = sandbox.docs / "async.txt"

        result = asyncio.run(fw.file_writer(str(target), "via async"))

        assert "File written successfully" in text_of(result)
        assert target.read_bytes() == b"via async"

    def test_async_entry_point_returns_error_not_exception(self, sandbox):
        result = asyncio.run(fw.file_writer("", "x"))

        assert text_of(result).startswith("Error:")

    def test_unexpected_exception_is_caught(self, sandbox, monkeypatch):
        def boom(path, content):
            raise RuntimeError("something nobody predicted")

        monkeypatch.setattr(fw, "_write_file", boom)

        result = asyncio.run(fw.file_writer(str(sandbox.docs / "a.txt"), "x"))
        message = text_of(result)

        assert message.startswith("Error:")
        assert "unexpected error" in message
        assert "nobody predicted" not in message 