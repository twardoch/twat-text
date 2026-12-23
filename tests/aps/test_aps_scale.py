# this_file: tests/aps/test_aps_scale.py
"""Operation-scoped acceptance reuse, with mutation and concurrent-write regressions."""

import json
import os
from collections.abc import Callable
from contextlib import closing
from pathlib import Path
import sqlite3
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from quality_fixtures import METADATA, passing, calibrate_fixture, review_fixture
from twat_text.aps import books as books
from twat_text.aps import quality as quality
from twat_text.aps import semantics as semantics
from twat_text.aps import transport as transport


def add_hold(db, identity="new-hold"):
    db.execute(
        "INSERT INTO quality_requests(id,candidate,stage,payload,prompt,model,state,started) VALUES(?,?,?,?,?,?,?,?)",
        (identity, "fiction", "audit", "{}", "prompt", "fixture", "unknown", 0),
    )


def prepare_pair(db: sqlite3.Connection, root: Path) -> None:
    for name in ("first", "second"):
        (root / name).mkdir(parents=True)
        (root / name / "1.md").write_text(f"# {name}")
    books.prepare(db, [root], "prompt", 3000, list, lambda t, n: [t])


@pytest.mark.parametrize(
    ("name", "link"),
    [
        ("../work/aps.sqlite3", Path.symlink_to),
        ("../work/aps.sqlite3", Path.hardlink_to),
        ("first.md", Path.symlink_to),
        ("first.md", Path.hardlink_to),
        ("owner.md", Path.symlink_to),
    ],
)
def test_publication_refuses_linked_destination(tmp_path: Path, name: str, link: Callable[[Path, Path], None]) -> None:
    out = tmp_path / "out"
    out.mkdir()
    target = out / "second.md"
    database = tmp_path / "work/aps.sqlite3"
    with closing(books.connect(database.parent)) as db:
        prepare_pair(db, tmp_path / "source")
        if name.endswith(".md"):
            (out / name).write_text("prior content")
        link(target, Path(name) if link is Path.symlink_to else out / name)

        def contents() -> dict[Path, tuple[int, bytes]]:
            return {p: (p.lstat().st_ino, p.read_bytes()) for p in [database, *out.iterdir()]}

        before = contents()
        for overwrite in (False, True):
            with pytest.raises((ValueError, FileExistsError)):
                books.publish(db, out, overwrite=overwrite)
            assert contents() == before
            assert target.samefile(out / name)


def test_publication_checks_links_through_missing_parent_before_overwrite(tmp_path: Path) -> None:
    out = tmp_path / "out"
    out.mkdir()
    first = out / "first.md"
    first.write_text("prior content")
    second = out / "second.md"
    second.symlink_to(first.name)
    with closing(books.connect(tmp_path / "work")) as db:
        prepare_pair(db, tmp_path / "source")
        with pytest.raises(ValueError, match="non-symlink"):
            books.publish(db, out / "fresh" / "..", overwrite=True)
    assert first.read_text() == "prior content"
    assert second.is_symlink() and second.samefile(first)


def test_publication_respects_output_filesystem_case_rules(tmp_path: Path) -> None:
    roots = [tmp_path / "one", tmp_path / "two"]
    for root, name in zip(roots, ("Manual", "manual"), strict=True):
        (root / name).mkdir(parents=True)
        (root / name / "1.md").write_text(f"# {name}")
    out = tmp_path / "out"
    with closing(books.connect(tmp_path / "work")) as db:
        books.prepare(db, roots, "prompt", 3000, list, lambda t, n: [t])
        if (roots[0] / "manual").exists():
            with pytest.raises(FileExistsError):
                books.publish(db, out, overwrite=True)
            assert not list(out.iterdir())
        else:
            assert books.publish(db, out, overwrite=True) == ["Manual", "manual"]


def test_publication_refuses_escaping_book_id(tmp_path: Path) -> None:
    with closing(books.connect(tmp_path / "work")) as db:
        prepare_pair(db, tmp_path / "source")
        with db:
            db.execute("UPDATE books SET id='../outside' WHERE id='second'")
            db.execute("UPDATE chunks SET book='../outside' WHERE book='second'")
            db.execute(
                """UPDATE preparation SET value=replace(value, '"second"', '"../outside"') WHERE key='inventory'"""
            )
        out = tmp_path / "out"
        with pytest.raises(ValueError):
            books.publish(db, out, overwrite=True)
        assert not list(out.iterdir())
        assert not (tmp_path / "outside.md").exists()


class ScaleTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / "source" / "book" / "1.md"
        self.source.parent.mkdir(parents=True)
        self.text = "".join(f"# Item {i}\n\nFictional item {i} has a blue label.\n\n" for i in range(8))
        self.source.write_text(self.text)
        self.db = books.connect(self.root / "work")
        self.addCleanup(self.db.close)
        books.prepare(self.db, [self.root / "source"], "prompt", 3000, list, lambda t, n: [t])
        books.run(
            self.db,
            ["writer-a", "writer-b"],
            "prompt",
            complete=lambda t, m, p: transport.Completion(t, METADATA),
        )
        review_fixture(self.db)
        self.rows = self.db.execute("SELECT * FROM chunks WHERE attempts>0 ORDER BY ordinal").fetchall()
        self.out = self.root / "out"

    def test_publish_and_task2_share_one_hold_scan_and_source_annotation(self):
        for operation in (
            lambda: books.publish(self.db, self.out),
            lambda: semantics.inspect_task1(self.root / "work/aps.sqlite3", self.out),
        ):
            with (
                patch.object(quality, "holds", wraps=quality.holds) as holds,
                patch.object(books, "annotate_source", wraps=books.annotate_source) as annotate,
                patch.object(books, "markdown_source", wraps=books.markdown_source) as parse,
            ):
                operation()
                self.assertEqual(holds.call_count, 1)
                self.assertEqual(annotate.call_count, 1)
                self.assertEqual(parse.call_count, 3 + len(self.rows))
        self.assertEqual((self.out / "book.md").read_text(), self.text)

    def test_snapshot_expires_and_rejects_same_connection_data_changes(self):
        with quality.acceptance_snapshot(self.db) as snapshot:
            quality.verify_selection(self.db, self.rows[0], snapshot)
        with self.assertRaisesRegex(ValueError, "expired"):
            quality.verify_selection(self.db, self.rows[0], snapshot)
        with self.assertRaisesRegex(ValueError, "changed"):
            with quality.acceptance_snapshot(self.db) as snapshot:
                quality.verify_selection(self.db, self.rows[0], snapshot)
                self.db.execute(
                    "UPDATE chunks SET response='changed' WHERE book=? AND ordinal=?",
                    (self.rows[0]["book"], self.rows[0]["ordinal"]),
                )
                quality.verify_selection(self.db, self.rows[0], snapshot)
        with self.assertRaises(ValueError):
            quality.verify_selection(self.db, self.rows[0])

    def test_snapshot_rechecks_source_and_policy_at_operation_boundary(self):
        with self.assertRaisesRegex(ValueError, "source changed"):
            with quality.acceptance_snapshot(self.db) as snapshot:
                quality.verify_selection(self.db, self.rows[0], snapshot)
                self.source.write_text(self.text + "Changed source.")
        with self.assertRaisesRegex(ValueError, "source hash mismatch"):
            books.publish(self.db, self.out)
        self.source.write_text(self.text)
        current = quality.policy()
        with quality.acceptance_snapshot(self.db) as snapshot:
            with patch.object(quality, "policy", return_value={**current, "version": "changed"}):
                with self.assertRaisesRegex(ValueError, "policy changed"):
                    snapshot.boundary()
        self.assertEqual(books.publish(self.db, self.out), ["book"])

    def test_publication_does_not_commit_or_publish_an_open_caller_transaction(self):
        self.db.execute("INSERT INTO preparation VALUES('owner-note','pending')")
        with self.assertRaisesRegex(ValueError, "caller transaction"):
            books.publish(self.db, self.out)
        self.assertTrue(self.db.in_transaction)
        self.assertFalse(self.out.exists())
        self.db.rollback()
        self.assertIsNone(self.db.execute("SELECT value FROM preparation WHERE key='owner-note'").fetchone())

    def test_publication_preflights_all_destinations_and_other_books_sources(self) -> None:
        root = self.root / "protected"
        db = books.connect(self.root / "protected-work")
        self.addCleanup(db.close)
        prepare_pair(db, root)
        self.out.mkdir()
        target = self.out / "second.md"
        target.write_text("hand-edited")
        with self.assertRaises(FileExistsError):
            books.publish(db, self.out)
        self.assertEqual(target.read_text(), "hand-edited")
        self.assertFalse((self.out / "first.md").exists())
        target.unlink()
        target.hardlink_to(root / "first/1.md")
        with self.assertRaisesRegex(ValueError, "also an input"):
            books.publish(db, self.out, overwrite=True)
        self.assertFalse((self.out / "first.md").exists())
        self.assertTrue(target.samefile(root / "first/1.md"))

    def test_readonly_task2_rejects_concurrent_receipt_commit(self):
        books.publish(self.db, self.out)
        original = quality.verify_selection
        inserted = []

        def verify(db, row, snapshot=None):
            value = original(db, row, snapshot)
            if not inserted:
                with (
                    closing(sqlite3.connect(self.root / "work/aps.sqlite3")) as writer,
                    writer,
                ):
                    add_hold(writer)
                inserted.append(True)
            return value

        with patch.object(quality, "verify_selection", side_effect=verify):
            with self.assertRaisesRegex(ValueError, "changed externally"):
                semantics.inspect_task1(self.root / "work/aps.sqlite3", self.out)
        self.assertTrue(inserted)
        with self.assertRaisesRegex(ValueError, "Unreconciled"):
            books.publish(self.db, self.out)

    def test_publication_refuses_symlink_inserted_after_preflight(self) -> None:
        owner = self.root / "owner.md"
        owner.write_text("owner")
        target = self.out / "book.md"
        mkdtemp = tempfile.mkdtemp

        def redirect(**kwargs: str | Path) -> str:
            target.symlink_to(owner)
            return mkdtemp(**kwargs)

        with patch.object(tempfile, "mkdtemp", redirect), self.assertRaises(ValueError):
            books.publish(self.db, self.out, overwrite=True)
        self.assertEqual(target.resolve(), owner.resolve())
        self.assertEqual(owner.read_text(), "owner")

    def test_publication_reserves_writer_lock_through_replace_and_next_operation_is_fresh(
        self,
    ):
        self.out.mkdir()
        (self.out / "book.md").write_text("Prior owner artifact.")
        original = os.replace
        outcomes = []

        def replace(path, target):
            def writer():
                with (
                    closing(sqlite3.connect(self.root / "work/aps.sqlite3", timeout=0)) as db,
                    db,
                ):
                    try:
                        add_hold(db)
                        outcomes.append("committed")
                    except sqlite3.OperationalError as error:
                        outcomes.append(str(error))

            thread = threading.Thread(target=writer)
            thread.start()
            thread.join(3)
            self.assertFalse(thread.is_alive())
            return original(path, target)

        with patch.object(os, "replace", replace):
            self.assertEqual(books.publish(self.db, self.out, overwrite=True), ["book"])
        self.assertEqual(outcomes, ["database is locked"])
        with closing(sqlite3.connect(self.root / "work/aps.sqlite3")) as writer, writer:
            add_hold(writer)
        with self.assertRaisesRegex(ValueError, "Unreconciled"):
            books.publish(self.db, self.out)
        self.assertEqual((self.out / "book.md").read_text(), self.text)

    def test_source_change_during_replace_preserves_backup_and_reports_occupied_output(
        self,
    ):
        original = os.replace
        for existing in (False, True):
            with self.subTest(existing=existing):
                output = self.root / str(existing)
                output.mkdir()
                target = output / "book.md"
                if existing:
                    target.write_text("Prior owner artifact.")

                def replace(path, destination):
                    original(path, destination)
                    self.source.write_text(self.text + "Changed during replacement.")

                with patch.object(os, "replace", replace):
                    with self.assertRaisesRegex(RuntimeError, "rollback incomplete") as caught:
                        books.publish(self.db, output, overwrite=True)
                self.assertRegex(str(caught.exception.__cause__), "source changed")
                self.assertEqual(target.read_text(), self.text)
                (staging,) = output.glob(".aps-publish-*")
                if existing:
                    self.assertEqual((staging / "0.old").read_text(), "Prior owner artifact.")
                self.assertIn("naccepted output may remain", "\n".join(caught.exception.__notes__))
                self.source.write_text(self.text)

    def test_absent_destination_recovers_prior_artifact_without_overwrite(self):
        original_replace = os.replace
        for prior in (False, True):
            with self.subTest(prior=prior):
                output = self.root / str(prior)
                output.mkdir()
                target = output / "book.md"
                if prior:
                    target.write_text("Prior owner artifact.")

                def replace(path, destination):
                    original_replace(path, destination)
                    target.unlink()  # An owner removed the published file.
                    self.source.write_text("Changed source.")

                with patch.object(os, "replace", replace):
                    with self.assertRaisesRegex(ValueError, "source changed"):
                        books.publish(self.db, output, overwrite=True)
                if prior:
                    self.assertEqual(target.read_text(), "Prior owner artifact.")
                else:
                    self.assertFalse(target.exists())
                self.assertEqual(list(output.glob(".aps-publish-*")), [])
                self.source.write_text(self.text)

    def test_source_alias_retargeted_during_replace_cannot_use_cached_source(self):
        alias = self.root / "alias"
        alias.symlink_to(self.source.parent, target_is_directory=True)
        alternate = self.root / "alternate"
        alternate.mkdir()
        (alternate / "1.md").write_text("Different source.")
        with self.db:
            self.db.execute("UPDATE chunks SET source=? WHERE source!=''", (str(alias / "1.md"),))
        original = os.replace

        def replace(path, target):
            original(path, target)
            alias.unlink()
            alias.symlink_to(alternate, target_is_directory=True)

        with patch.object(os, "replace", replace):
            with self.assertRaisesRegex(RuntimeError, "rollback incomplete") as caught:
                books.publish(self.db, self.out, overwrite=True)
        self.assertRegex(str(caught.exception.__cause__), "source path changed")
        self.assertEqual((self.out / "book.md").read_text(), self.text)

    def test_same_connection_hold_during_replace_reports_output_and_persists_hold(
        self,
    ):
        original = os.replace

        def replace(path, target):
            original(path, target)
            add_hold(self.db)

        with patch.object(os, "replace", replace):
            with self.assertRaisesRegex(RuntimeError, "rollback incomplete") as caught:
                books.publish(self.db, self.out, overwrite=True)
        self.assertRegex(str(caught.exception.__cause__), "snapshot changed")
        self.assertEqual((self.out / "book.md").read_text(), self.text)
        self.assertTrue(quality.holds(self.db))
        with self.assertRaisesRegex(ValueError, "Unreconciled"):
            books.publish(self.db, self.out)

    def test_final_source_read_hold_is_rejected_before_snapshot_finishes(self):
        original_read, original_finish = (
            Path.read_bytes,
            quality.AcceptanceSnapshot.finish,
        )
        final_read = []

        def finish(snapshot):
            final_read.append(True)
            return original_finish(snapshot)

        def read(path):
            content = original_read(path)
            if final_read and path.name == "1.md":
                final_read.clear()
                add_hold(self.db)
            return content

        self.out.mkdir()
        target = self.out / "book.md"
        target.write_text("Prior owner artifact.")
        with (
            patch.object(quality.AcceptanceSnapshot, "finish", finish),
            patch.object(Path, "read_bytes", read),
        ):
            with self.assertRaisesRegex(RuntimeError, "rollback incomplete") as caught:
                books.publish(self.db, self.out, overwrite=True)
        self.assertRegex(str(caught.exception.__cause__), "snapshot changed")
        (staging,) = self.out.glob(".aps-publish-*")
        self.assertEqual((staging / "0.old").read_text(), "Prior owner artifact.")
        self.assertTrue(quality.holds(self.db))

    def test_final_source_read_policy_drift_is_rejected(self):
        original_read, original_finish = (
            Path.read_bytes,
            quality.AcceptanceSnapshot.finish,
        )
        current = quality.policy()
        final_read, drift = [], []

        def finish(snapshot):
            final_read.append(True)
            return original_finish(snapshot)

        def read(path):
            content = original_read(path)
            if final_read and path.name == "1.md":
                drift.append(True)
            return content

        with (
            patch.object(quality.AcceptanceSnapshot, "finish", finish),
            patch.object(Path, "read_bytes", read),
            patch.object(
                quality,
                "policy",
                side_effect=lambda: {**current, "version": "changed"} if drift else current,
            ),
        ):
            with self.assertRaisesRegex(RuntimeError, "rollback incomplete") as caught:
                books.publish(self.db, self.out)
        self.assertRegex(str(caught.exception.__cause__), "policy changed")
        self.assertEqual((self.out / "book.md").read_text(), self.text)

    def test_task2_final_source_read_external_hold_is_rejected(self):
        books.publish(self.db, self.out)
        original_read, original_boundary = (
            Path.read_bytes,
            quality.AcceptanceSnapshot.boundary,
        )
        final_read, inserted = [], []

        def boundary(snapshot, book=None):
            final_read.append(True)
            return original_boundary(snapshot, book)

        def read(path):
            content = original_read(path)
            if final_read and not inserted and path.name == "1.md":
                with (
                    closing(sqlite3.connect(self.root / "work/aps.sqlite3")) as writer,
                    writer,
                ):
                    add_hold(writer)
                inserted.append(True)
            return content

        with (
            patch.object(quality.AcceptanceSnapshot, "boundary", boundary),
            patch.object(Path, "read_bytes", read),
        ):
            with self.assertRaisesRegex(ValueError, "changed externally"):
                semantics.inspect_task1(self.root / "work/aps.sqlite3", self.out)
        self.assertTrue(inserted)
        self.assertTrue(quality.holds(self.db))

    def test_failed_restore_preserves_backup_and_attempts_remaining_restores(self):
        second = self.root / "source" / "book2" / "1.md"
        second.parent.mkdir()
        second.write_text("# Second book\n\nThe fictional label is green.\n")
        db = books.connect(self.root / "two-work")
        self.addCleanup(db.close)
        books.prepare(db, [self.root / "source"], "prompt", 3000, list, lambda t, n: [t])
        books.run(
            db,
            ["writer-a", "writer-b"],
            "prompt",
            complete=lambda t, m, p: transport.Completion(t, METADATA),
        )
        review_fixture(db)
        self.out.mkdir()
        for book in ("book", "book2"):
            (self.out / f"{book}.md").write_text(f"Prior {book} artifact.")
        original_replace, original_link = os.replace, os.link
        restored = []

        def replace(path, target):
            original_replace(path, target)
            if Path(target).name == "book2.md":
                second.write_text("Changed during replacement.")
                (self.out / "book.md").unlink()  # Simulate an owner removing one output.

        def link(source, target, **kwargs):
            if Path(source).suffix == ".old":
                restored.append(Path(target).name)
                if Path(target).name == "book2.md":
                    raise OSError("injected restore failure")
            return original_link(source, target, **kwargs)

        with patch.object(os, "replace", replace), patch.object(os, "link", link):
            with self.assertRaisesRegex(RuntimeError, "rollback incomplete") as caught:
                books.publish(db, self.out, overwrite=True)
        self.assertCountEqual(restored, ["book.md", "book2.md"])
        self.assertEqual((self.out / "book.md").read_text(), "Prior book artifact.")
        self.assertEqual(
            (self.out / "book2.md").read_text(),
            "# Second book\n\nThe fictional label is green.\n",
        )
        (staging,) = self.out.glob(".aps-publish-*")
        self.assertIn(str(staging.resolve()), str(caught.exception))
        self.assertRegex(str(caught.exception.__cause__), "source changed")
        self.assertCountEqual(
            [p.read_text() for p in staging.glob("*.old")],
            ["Prior book artifact.", "Prior book2 artifact."],
        )
        self.assertFalse(list(staging.glob("*.rejected")))
        self.assertIn("injected restore failure", "\n".join(caught.exception.__notes__))

    def test_publication_writer_lock_remains_held_during_final_source_read(self):
        original_read, original_finish = (
            Path.read_bytes,
            quality.AcceptanceSnapshot.finish,
        )
        final_read, observed = [], []

        def finish(snapshot):
            final_read.append(True)
            return original_finish(snapshot)

        def read(path):
            content = original_read(path)
            if final_read and path.name == "1.md":
                with (
                    closing(sqlite3.connect(self.root / "work/aps.sqlite3", timeout=0)) as writer,
                    writer,
                ):
                    with self.assertRaisesRegex(sqlite3.OperationalError, "locked"):
                        add_hold(writer)
                observed.append(True)
            return content

        with (
            patch.object(quality.AcceptanceSnapshot, "finish", finish),
            patch.object(Path, "read_bytes", read),
        ):
            self.assertEqual(books.publish(self.db, self.out), ["book"])
        self.assertEqual(observed, [True])
        self.assertFalse(quality.holds(self.db))

    def test_occupied_output_is_not_withdrawn_and_backup_is_preserved(self):
        self.out.mkdir()
        target = self.out / "book.md"
        target.write_text("Prior owner artifact.")
        original_replace = os.replace

        def replace(path, destination):
            if path.suffix == ".old" or Path(destination).suffix == ".rejected":
                raise AssertionError("Rollback must not replace or withdraw an occupied path")
            original_replace(path, destination)
            raise OSError("interrupted after replacement")

        with patch.object(os, "replace", replace):
            with self.assertRaisesRegex(RuntimeError, "rollback incomplete") as caught:
                books.publish(self.db, self.out, overwrite=True)
        (staging,) = self.out.glob(".aps-publish-*")
        self.assertEqual((staging / "0.old").read_text(), "Prior owner artifact.")
        self.assertEqual(target.read_text(), self.text)
        self.assertIn(
            f"unaccepted output may remain at {target.resolve()}",
            "\n".join(caught.exception.__notes__),
        )

    def test_rollback_preserves_concurrent_owner_replacement_and_previous_backup(self):
        self.out.mkdir()
        target = self.out / "book.md"
        target.write_text("Prior owner artifact.")
        original_replace = os.replace

        def replace(path, destination):
            original_replace(path, destination)
            owner = self.out / "owner.new"
            owner.write_text("Concurrent owner artifact.")
            original_replace(owner, destination)
            self.source.write_text("Changed source.")

        with patch.object(os, "replace", replace):
            with self.assertRaisesRegex(RuntimeError, "rollback incomplete"):
                books.publish(self.db, self.out, overwrite=True)
        (staging,) = self.out.glob(".aps-publish-*")
        self.assertEqual((staging / "0.old").read_text(), "Prior owner artifact.")
        self.assertEqual(target.read_text(), "Concurrent owner artifact.")

    def test_inventory_resolves_each_unique_source_once_and_context_order_is_unchanged(
        self,
    ):
        source = self.root / "many" / "book"
        source.mkdir(parents=True)
        for i in range(30):
            (source / f"{i}.md").write_text("# Heading\n\nFictional prose.\n")
        db = books.connect(self.root / "many-work")
        try:
            books.prepare(db, [self.root / "many"], "prompt", 3000, list, lambda t, n: [t])
            original = Path.resolve
            with patch.object(Path, "resolve", autospec=True, side_effect=original) as resolve:
                books.inventory_rows(db)
                paths = {item["path"] for item in json.loads(db.execute("SELECT manifest FROM books").fetchone()[0])}
                paths.update(r[0] for r in db.execute("SELECT DISTINCT source FROM chunks WHERE source!=''"))
                self.assertEqual(resolve.call_count, len(paths))
                self.assertLessEqual(resolve.call_count, 60)
        finally:
            db.close()
        for row in self.rows:
            _, fragments = books.source_fragments(self.db, row)
            old = sorted(
                (f for f in fragments if f["ordinal"] != row["ordinal"]),
                key=lambda f: abs(f["ordinal"] - row["ordinal"]),
            )[:6]
            self.assertEqual(
                [f["ordinal"] for f in books.source_context(self.db, row, fragments)["neighbors"]],
                sorted(f["ordinal"] for f in old),
            )

    def test_processor_drift_rejects_resume_without_rewriting_existing_fingerprints(
        self,
    ):
        prior = [tuple(row) for row in self.db.execute("SELECT * FROM books ORDER BY id")]
        inventory = self.db.execute("SELECT value FROM preparation WHERE key='inventory'").fetchone()[0]
        changed = [*books.segmentation_identity(), "fixture_processor_drift"]
        with patch.object(books, "segmentation_identity", return_value=changed):
            with self.assertRaisesRegex(ValueError, "use a new work directory"):
                books.prepare(
                    self.db,
                    [self.root / "source"],
                    "prompt",
                    3000,
                    list,
                    lambda t, n: [t],
                )
        self.assertEqual(
            [tuple(row) for row in self.db.execute("SELECT * FROM books ORDER BY id")],
            prior,
        )
        self.assertEqual(
            self.db.execute("SELECT value FROM preparation WHERE key='inventory'").fetchone()[0],
            inventory,
        )

    def test_each_remote_admission_rechecks_holds_after_a_previous_callback(self):
        with self.db:
            self.db.execute("DELETE FROM quality_selections")
        routes = ["freellm:fresh-reviewer", "freellm:fresh-repairer"]
        calibrate_fixture(self.db, routes)
        calls = []

        def complete(payload, route, prompt):
            calls.append(route)
            with self.db:
                add_hold(self.db)
            return passing(payload, route, prompt)

        result = quality.review(self.db, routes, "prompt", complete=complete)
        self.assertIn("unknown", result.values())
        self.assertEqual(len(calls), 1)
        self.assertTrue(quality.holds(self.db))


class PublicationRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.staging = self.root / "staging"
        self.staging.mkdir()

    def record(self, name, prior=True):
        target = self.root / (name + ".md")
        target.write_text("Unaccepted output.")
        backup = self.staging / (name + ".old")
        if prior:
            backup.write_text("Prior owner artifact.")
        return target, backup if prior else None

    def test_rollback_avoids_ownership_reads_that_allow_atomic_replacement_races(
        self,
    ):
        for prior in (False, True):
            with self.subTest(prior=prior):
                record = self.record(str(prior), prior)
                target, backup = record[:2]
                original_read = Path.read_bytes
                owner = self.root / "owner.next"
                owner.write_text("Concurrent owner artifact.")

                def read(path):
                    data = original_read(path)
                    if path == target and owner.exists():
                        owner.replace(target)
                    return data

                with patch.object(Path, "read_bytes", read):
                    failures = books._restore_publication([record], self.staging)
                self.assertTrue(owner.exists(), "Rollback must not inspect target contents")
                self.assertEqual(target.read_text(), "Unaccepted output.")
                self.assertTrue(failures)
                if prior:
                    self.assertEqual(backup.read_text(), "Prior owner artifact.")

    def test_exclusive_restore_cannot_clobber_a_racing_owner_creation(self):
        record = self.record("race")
        target, backup = record[:2]
        target.unlink()
        link = os.link
        called = []

        def race(source, destination, **kwargs):
            called.append(True)
            owner = self.root / "racing-owner.next"
            owner.write_text("Concurrent owner artifact.")
            owner.replace(destination)
            return link(source, destination, **kwargs)

        with patch.object(os, "link", race):
            failures = books._restore_publication([record], self.staging)
        self.assertEqual(called, [True])
        self.assertEqual(target.read_text(), "Concurrent owner artifact.")
        self.assertEqual(backup.read_text(), "Prior owner artifact.")
        self.assertTrue(failures)

    def test_no_prior_output_owner_replacement_during_presence_check_is_untouched(self):
        record = self.record("new-output", prior=False)
        target = record[0]
        original_exists = Path.exists
        replaced = []

        def exists(path: Path, *, follow_symlinks: bool = True) -> bool:
            result = original_exists(path, follow_symlinks=follow_symlinks)
            if path == target and not replaced:
                owner = self.root / "owner.next"
                owner.write_text("Concurrent owner artifact.")
                owner.replace(target)
                replaced.append(True)
            return result

        with patch.object(Path, "exists", exists):
            failures = books._restore_publication([record], self.staging)
        self.assertEqual(replaced, [True])
        self.assertEqual(target.read_text(), "Concurrent owner artifact.")
        self.assertTrue(failures)
        self.assertIn("Unaccepted output may remain", failures[0])

    def test_conflict_does_not_prevent_absent_destination_restore(self):
        absent = self.record("absent")
        occupied = self.record("occupied")
        absent[0].unlink()
        occupied[0].write_text("Concurrent owner artifact.")
        failures = books._restore_publication([absent, occupied], self.staging)
        self.assertEqual(len(failures), 1)
        self.assertEqual(absent[0].read_text(), "Prior owner artifact.")
        self.assertEqual(occupied[0].read_text(), "Concurrent owner artifact.")
        self.assertEqual(occupied[1].read_text(), "Prior owner artifact.")

    def test_dangling_owner_symlink_is_an_occupied_destination(self):
        record = self.record("symlink")
        target, backup = record[:2]
        target.unlink()
        # Resolve first: Windows cannot expand a short folder name through a dangling link.
        missing = self.root.resolve() / "owner-missing"
        target.symlink_to(missing)
        failures = books._restore_publication([record], self.staging)
        self.assertTrue(target.is_symlink())
        self.assertEqual(target.resolve(), missing)
        self.assertEqual(backup.read_text(), "Prior owner artifact.")
        self.assertTrue(failures)


if __name__ == "__main__":
    unittest.main()
