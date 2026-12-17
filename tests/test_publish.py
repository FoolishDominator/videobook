"""Publication integration checks using isolated source and personal-site repositories."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import publish
from site_index import build_course_pages, build_index_html, build_series_pages


class PublishTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.source = self.root / "source"
        self.site = self.root / "site"
        for repo in (self.source, self.site):
            repo.mkdir()
            self.git(repo, "init", "-b", "main")
            self.git(repo, "config", "user.name", "Publication test")
            self.git(repo, "config", "user.email", "test@example.invalid")
            self.git(repo, "config", "core.autocrlf", "false")
        self.write(self.source, "README.md", "Generator source\n")
        self.commit(self.source)
        self.write(self.site, "index.html", "Personal homepage\n")
        self.write(self.site, "assets/site.css", "body { color: #25272b; }\n")
        self.write(self.site, "lessons/older/book.html", "Existing notes\n")
        self.write(self.site, "lessons/manifest.json", json.dumps({
            "older": {"folder": "older", "title": "Older notes", "updated": "2026-01-01"},
        }))
        self.commit(self.site)
        self.video = self.source / "output" / "test-video"
        self.write(self.video, "transcript.json", json.dumps({"title": "Course & notes"}))
        self.write(self.video, "book.html", '<h1>Course notes</h1><img src="images/frame.png">\n')
        self.write(self.video, "book.md", "# Course notes\n")
        self.write(self.video, "transcript.corrected.txt", "Reviewed transcript\n")
        self.write(self.video, "images/frame.png", "image fixture")
        self.write(self.video, "run.json", "private checkpoint")

    def git(self, repo, *args):
        return subprocess.run(["git", *args], cwd=repo, capture_output=True,
                              text=True, encoding="utf-8", check=True).stdout.strip()

    def write(self, root, name, content):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", newline="\n")

    def commit(self, repo):
        self.git(repo, "add", "-A")
        self.git(repo, "commit", "-m", "Fixture")

    def prepare(self, *extra_args):
        with patch.object(publish, "BASE", str(self.source)), patch.object(sys, "argv", [
            "publish.py", "test-video", "--site-repo", str(self.site), *extra_args,
        ]), patch("builtins.print"):
            publish.main()

    def migrate(self):
        with patch.object(publish, "BASE", str(self.source)), patch.object(sys, "argv", [
            "publish.py", "--migrate-layout", "--site-repo", str(self.site),
        ]), patch("builtins.print"):
            publish.main()

    def test_publication_preserves_site_and_existing_notes_without_touching_checkout(self):
        original = self.git(self.site, "rev-parse", "HEAD")
        self.write(self.site, "draft.txt", "Uncommitted work\n")
        self.prepare()
        ref = "codex/publish-lessons"
        self.assertEqual(self.git(self.site, "rev-parse", "HEAD"), original)
        self.assertEqual(self.git(self.site, "status", "--porcelain"), "?? draft.txt")
        self.assertEqual(self.git(self.site, "show", f"{ref}:index.html"), "Personal homepage")
        self.assertEqual(self.git(self.site, "show", f"{ref}:lessons/older/book.html"), "Existing notes")
        files = self.git(self.site, "ls-tree", "-r", "--name-only", ref).splitlines()
        self.assertIn("lessons/notes/test-video/book.html", files)
        self.assertIn("lessons/notes/test-video/transcript.corrected.txt", files)
        self.assertNotIn("lessons/notes/test-video/run.json", files)
        self.assertNotIn("draft.txt", files)
        page = self.git(self.site, "show", f"{ref}:lessons/index.html")
        self.assertIn('href="/lessons/notes/test-video/book.html"', page)
        self.assertIn("Course &amp; notes", page)

    def test_repeat_after_merge_is_idempotent(self):
        self.prepare()
        self.git(self.site, "merge", "--ff-only", "codex/publish-lessons")
        tip = self.git(self.site, "rev-parse", "codex/publish-lessons")
        self.prepare()
        self.assertEqual(self.git(self.site, "rev-parse", "codex/publish-lessons"), tip)
        self.assertEqual(self.git(self.site, "status", "--porcelain"), "")

    def test_podcast_publication_is_separate_linked_and_repeatable(self):
        self.write(self.video, "book.html", '<html><head><title>Pi</title></head><body>'
                   '<article class="book-content"><h1>Pi</h1><img src="images/frame.png">'
                   '</article></body></html>\n')
        self.write(self.video, "book.md", "# Pi：让编程代理适应你\n")
        lessons_tree = self.git(self.site, "rev-parse", "HEAD:lessons")
        self.prepare("--section", "podcast")
        ref = "codex/publish-podcast"
        self.assertEqual(self.git(self.site, "rev-parse", f"{ref}:lessons"), lessons_tree)
        self.assertEqual(self.git(self.site, "status", "--porcelain"), "")
        files = self.git(self.site, "ls-tree", "-r", "--name-only", ref).splitlines()
        folder = "podcast/episodes/test-video"
        self.assertIn(f"{folder}/book.html", files)
        self.assertIn(f"{folder}/images/frame.png", files)
        self.assertNotIn(f"{folder}/run.json", files)
        self.assertNotIn(f"{folder}/transcript.json", files)
        page = self.git(self.site, "show", f"{ref}:podcast/index.html")
        self.assertIn("Pi：让编程代理适应你", page)
        self.assertIn('href="/podcast/" aria-current="page">Podcast</a>', page)
        for filename in ("book.html", "book.md", "transcript.corrected.txt"):
            self.assertIn(f'href="/{folder}/{filename}"', page)
        book = self.git(self.site, "show", f"{ref}:{folder}/book.html")
        self.assertIn(f'rel="canonical" href="https://foolishdominator.github.io/{folder}/book.html"', book)
        self.assertIn('href="/podcast/">Podcast</a>', book)
        self.assertIn('href="/">首页</a>', book)
        self.git(self.site, "merge", "--ff-only", ref)
        tip = self.git(self.site, "rev-parse", ref)
        self.prepare("--section", "podcast")
        self.assertEqual(self.git(self.site, "rev-parse", ref), tip)
        self.write(self.video, "book.md", "# Updated Pi title\n")
        self.prepare("--section", "podcast")
        meta = json.loads(self.git(self.site, "show", f"{ref}:podcast/manifest.json"))["test-video"]
        self.assertEqual(meta["folder"], "episodes/test-video")
        self.assertEqual(meta["title"], "Updated Pi title")

    def test_podcast_rejects_course_membership(self):
        with self.assertRaises(SystemExit), patch("sys.stderr"):
            self.prepare("--section", "podcast", "--course", "Finance")
        self.assertIsNone(publish.branch_tip("codex/publish-podcast", str(self.site)))

    def test_podcast_series_links_survive_updates_and_keep_episode_urls(self):
        self.write(self.video, "book.html", '<html><head></head><body><article class="book-content">'
                   '<h1>Wayfinder</h1></article></body></html>')
        self.prepare("--section", "podcast", "--series", "matt pocock")
        ref = "codex/publish-podcast"
        meta = json.loads(self.git(self.site, "show", f"{ref}:podcast/manifest.json"))["test-video"]
        self.assertEqual(meta["folder"], "episodes/test-video")
        self.assertEqual(meta["series_slug"], "matt-pocock")
        listing = self.git(self.site, "show", f"{ref}:podcast/index.html")
        self.assertIn('href="/podcast/series/matt-pocock/">matt pocock</a>', listing)
        self.assertNotIn("Course notes", listing)
        series = self.git(self.site, "show", f"{ref}:podcast/series/matt-pocock/index.html")
        for filename in ("book.html", "book.md", "transcript.corrected.txt"):
            self.assertIn(f'href="/podcast/episodes/test-video/{filename}"', series)
        book = self.git(self.site, "show", f"{ref}:podcast/episodes/test-video/book.html")
        self.assertIn('href="/podcast/series/matt-pocock/">matt pocock</a>', book)
        self.git(self.site, "merge", "--ff-only", ref)
        original = self.git(self.site, "rev-parse", ref)
        self.prepare("--section", "podcast")
        self.assertEqual(self.git(self.site, "rev-parse", ref), original)
        self.write(self.video, "book.md", "# Updated Wayfinder notes\n")
        self.prepare("--section", "podcast")
        meta = json.loads(self.git(self.site, "show", f"{ref}:podcast/manifest.json"))["test-video"]
        self.assertEqual(meta["series"], "matt pocock")
        self.assertEqual(meta["folder"], "episodes/test-video")
        self.assertIn("Updated Wayfinder notes", self.git(self.site, "show", f"{ref}:podcast/series/matt-pocock/index.html"))
        self.git(self.site, "merge", "--ff-only", ref)
        self.prepare("--section", "podcast", "--series", "Another creator")
        files = self.git(self.site, "ls-tree", "-r", "--name-only", ref).splitlines()
        self.assertNotIn("podcast/series/matt-pocock/index.html", files)
        self.assertIn("podcast/series/another-creator/index.html", files)
        self.assertIn("podcast/episodes/test-video/book.html", files)

    def test_series_rejects_invalid_membership_and_colliding_pages(self):
        for args in (("--series", "matt pocock"), ("--section", "podcast", "--series", " ")):
            with self.subTest(args=args), self.assertRaises(SystemExit), patch("sys.stderr"):
                self.prepare(*args)
        with self.assertRaises(ValueError):
            build_series_pages({"one": {"series": "Matt Pocock"}, "two": {"series": "Matt-Pocock"}})
        self.write(self.site, "podcast/manifest.json", json.dumps({
            "older": {"folder": "series/matt-pocock", "title": "Older episode"},
        }))
        self.write(self.site, "podcast/series/matt-pocock/book.html", "Existing episode")
        self.commit(self.site)
        with self.assertRaises(ValueError):
            self.prepare("--section", "podcast", "--series", "matt pocock")
        self.assertIsNone(publish.branch_tip("codex/publish-podcast", str(self.site)))

    def test_series_page_escapes_titles_and_orders_notes_newest_first(self):
        manifest = {
            "old": {"folder": "episodes/old", "title": "Old note", "series": "Matt <Pocock>", "updated": "2026-01-01"},
            "new": {"folder": "episodes/new", "title": "New note", "series": "Matt <Pocock>", "updated": "2026-10-16"},
            "other": {"folder": "episodes/other", "title": "Ungrouped note"},
        }
        listing = build_index_html(manifest, "podcast")
        self.assertIn("Matt &lt;Pocock&gt;", listing)
        self.assertIn("Ungrouped note", listing)
        page = build_series_pages(manifest)["matt-pocock"]
        self.assertLess(page.index("New note"), page.index("Old note"))
        self.assertNotIn("Ungrouped note", page)

    def test_podcast_lists_newest_notes_first(self):
        page = build_index_html({
            "old": {"folder": "episodes/old", "title": "Old episode", "updated": "2026-01-01"},
            "new": {"folder": "episodes/new", "title": "New episode", "updated": "2026-10-14"},
        }, "podcast")
        self.assertLess(page.index("New episode"), page.index("Old episode"))

    def test_pending_publication_is_not_overwritten(self):
        self.prepare()
        tip = self.git(self.site, "rev-parse", "codex/publish-lessons")
        with self.assertRaises(SystemExit):
            self.prepare()
        self.assertEqual(self.git(self.site, "rev-parse", "codex/publish-lessons"), tip)

    def test_title_changes_preserve_published_urls(self):
        self.prepare()
        self.git(self.site, "merge", "--ff-only", "codex/publish-lessons")
        self.write(self.video, "transcript.json", json.dumps({"title": "Renamed notes"}))
        self.prepare()
        files = self.git(self.site, "ls-tree", "-r", "--name-only", "codex/publish-lessons")
        self.assertNotIn("Renamed notes/", files)
        self.assertIn("lessons/notes/test-video/book.html", files)
        self.assertIn("lessons/older/book.html", files)
        manifest = json.loads(self.git(self.site, "show", "codex/publish-lessons:lessons/manifest.json"))
        self.assertEqual(manifest["test-video"]["title"], "Renamed notes")

    def test_course_membership_survives_unchanged_and_updated_publications(self):
        course = "MIT 15.401 Finance Theory"
        self.prepare("--course", course)
        ref = "codex/publish-lessons"
        self.git(self.site, "merge", "--ff-only", ref)
        original = self.git(self.site, "rev-parse", ref)
        self.prepare()
        self.assertEqual(self.git(self.site, "rev-parse", ref), original)

        self.write(self.video, "book.html", "<h1>Updated course notes</h1>\n")
        self.prepare()
        manifest = json.loads(self.git(self.site, "show", f"{ref}:lessons/manifest.json"))
        self.assertEqual(manifest["test-video"]["course"], course)
        page = self.git(self.site, "show", f"{ref}:lessons/index.html")
        self.assertIn('href="/lessons/courses/mit-15-401-finance-theory/"', page)
        self.assertNotIn("Course &amp; notes", page)
        self.assertIn("Older notes", page)
        course_page = self.git(self.site, "show", f"{ref}:lessons/courses/mit-15-401-finance-theory/index.html")
        self.assertIn('href="/lessons/courses/mit-15-401-finance-theory/test-video/book.html"', course_page)
        self.assertIn('href="/lessons/courses/mit-15-401-finance-theory/test-video/book.md" download', course_page)
        self.assertIn('href="/lessons/courses/mit-15-401-finance-theory/test-video/transcript.corrected.txt"', course_page)
        self.assertEqual(self.git(self.site, "show", f"{ref}:lessons/older/book.html"), "Existing notes")

    def test_moving_a_note_removes_the_old_directory_and_empty_course(self):
        self.prepare("--course", "Original course")
        ref = "codex/publish-lessons"
        self.git(self.site, "merge", "--ff-only", ref)
        self.prepare("--course", "New course")
        files = self.git(self.site, "ls-tree", "-r", "--name-only", ref).splitlines()
        self.assertFalse(any(name.startswith("lessons/courses/original-course/") for name in files))
        self.assertIn("lessons/courses/new-course/index.html", files)
        self.assertIn("lessons/courses/new-course/test-video/book.html", files)
        note = "lessons/courses/new-course/test-video"
        self.assertEqual(self.git(self.site, "show", f"{ref}:{note}/transcript.corrected.txt"), "Reviewed transcript")
        self.assertEqual(self.git(self.site, "show", f"{ref}:{note}/images/frame.png"), "image fixture")
        self.git(self.site, "merge", "--ff-only", ref)
        self.write(self.video, "book.html", "<h1>Updated notes without the old illustration</h1>\n")
        self.prepare()
        files = self.git(self.site, "ls-tree", "-r", "--name-only", ref).splitlines()
        self.assertFalse(any(name.startswith("lessons/courses/original-course/") for name in files))
        self.assertNotIn("lessons/courses/new-course/test-video/images/frame.png", files)

    def test_course_pages_sort_sessions_numerically_and_escape_titles(self):
        course = "MIT 15.401 Finance Theory"
        manifest = {str(number): {
            "folder": f"Ses {number}", "title": f"Ses {number}: Notes & examples",
            "course": course, "corrected": True,
        } for number in (10, 2, 1)}
        page = build_course_pages(manifest)["mit-15-401-finance-theory"]
        self.assertLess(page.index("Ses 1:"), page.index("Ses 2:"))
        self.assertLess(page.index("Ses 2:"), page.index("Ses 10:"))
        self.assertIn("Notes &amp; examples", page)
        self.assertIn('href="/lessons/Ses%201/book.html"', page)
        self.assertIn("3 节课", build_index_html(manifest))

    def test_moving_one_note_preserves_the_other_notes_in_its_previous_course(self):
        self.prepare("--course", "Original course")
        ref = "codex/publish-lessons"
        self.git(self.site, "merge", "--ff-only", ref)
        manifest = json.loads((self.site / "lessons/manifest.json").read_text(encoding="utf-8"))
        manifest["other"] = {
            "folder": "courses/original-course/other", "title": "Other course notes",
            "course": "Original course", "course_slug": "original-course",
        }
        self.write(self.site, "lessons/manifest.json", json.dumps(manifest))
        self.write(self.site, "lessons/courses/original-course/other/book.html", "Other notes")
        self.commit(self.site)
        self.prepare("--course", "New course")
        original_course = self.git(self.site, "show", f"{ref}:lessons/courses/original-course/index.html")
        self.assertIn("Other course notes", original_course)
        self.assertNotIn("test-video/", original_course)
        self.assertEqual(self.git(self.site, "show", f"{ref}:lessons/courses/original-course/other/book.html"), "Other notes")

    def test_migration_rejects_a_destination_nested_inside_the_old_note(self):
        self.write(self.site, "lessons/manifest.json", json.dumps({
            "nested": {"folder": "courses/finance", "title": "Ses 1", "course": "Finance"},
        }))
        self.write(self.site, "lessons/courses/finance/book.html", "Published notes")
        self.commit(self.site)
        with self.assertRaises(ValueError):
            self.migrate()
        self.assertIsNone(publish.branch_tip("codex/publish-lessons", str(self.site)))
        self.assertEqual(self.git(self.site, "show", "HEAD:lessons/courses/finance/book.html"), "Published notes")

    def test_conflicting_course_paths_are_rejected(self):
        manifest = {
            "first": {"folder": "first", "course": "Course A"},
            "second": {"folder": "second", "course": "Course-A"},
        }
        with self.assertRaises(ValueError):
            build_course_pages(manifest)

    def test_publication_paths_stay_inside_content_root(self):
        with self.assertRaises(ValueError):
            publish.content_path(str(self.site), "../outside")
        with self.assertRaises(ValueError):
            publish.content_path(str(self.site), ".")

    def test_listing_escapes_titles_and_preserves_readable_links(self):
        page = build_index_html({"id": {
            "folder": "course #1", "title": '<script>alert("x")</script>',
        }})
        self.assertNotIn("<script>", page)
        self.assertIn('href="/lessons/course%20%231/book.html"', page)
        self.assertIn("&lt;script&gt;", page)

    def test_migration_reuses_published_content_cleans_unused_files_and_is_idempotent(self):
        manifest = json.loads((self.site / "lessons/manifest.json").read_text(encoding="utf-8"))
        for number in (1, 2):
            folder = f"Ses {number} Old title"
            manifest[f"legacy-{number}"] = {
                "folder": folder, "title": f"Ses {number}: Original title",
                "course": "MIT 15.401 Finance Theory", "updated": "2026-01-01", "corrected": True,
            }
            note = self.site / "lessons" / folder
            self.write(note, "book.html", '<html><head><title>Notes</title>\n</head>\n<body>\n'
                       '<h1>Published notes</h1><img src="images/keep.png">'
                       '<script src="assets/mermaid.min.js"></script></body></html>\n')
            self.write(note, "book.md", "# Published notes\n![Keep](images/keep.png)\n")
            self.write(note, "transcript.corrected.txt", "Published transcript")
            self.write(note, "images/keep.png", "published image")
            self.write(note, "images/unused.png", "obsolete image")
            self.write(note, "assets/mermaid.min.js", "/* same Mermaid library */")
            self.write(self.source / "output" / f"legacy-{number}", "book.html", "Unpublished changes")
        self.write(self.site, "lessons/manifest.json", json.dumps(manifest))
        self.commit(self.site)
        original = self.git(self.site, "rev-parse", "HEAD")
        self.migrate()
        ref = "codex/publish-lessons"
        self.assertEqual(self.git(self.site, "rev-parse", "HEAD"), original)
        self.assertEqual(self.git(self.site, "status", "--porcelain"), "")
        files = self.git(self.site, "ls-tree", "-r", "--name-only", ref).splitlines()
        shared_assets = [name for name in files if name.startswith("assets/vendor/mermaid-")]
        self.assertEqual(len(shared_assets), 1)
        self.assertFalse(any(name.endswith("unused.png") or name.endswith("assets/mermaid.min.js") for name in files))
        migrated = json.loads(self.git(self.site, "show", f"{ref}:lessons/manifest.json"))
        for number in (1, 2):
            meta = migrated[f"legacy-{number}"]
            self.assertEqual(meta["folder"], f"courses/mit-15-401-finance-theory/ses-{number:02d}")
            self.assertEqual(meta["course_slug"], "mit-15-401-finance-theory")
            self.assertEqual(meta["updated"], "2026-01-01")
            self.assertNotIn("aliases", meta)
            self.assertTrue(meta["markdown"])
            html = self.git(self.site, "show", f"{ref}:lessons/{meta['folder']}/book.html")
            self.assertIn("Published notes", html)
            self.assertNotIn("Unpublished changes", html)
            self.assertEqual(html.count('rel="canonical"'), 1)
            self.assertEqual(html.count('aria-label="课程导航"'), 1)
            self.assertIn(f'src="/{shared_assets[0]}"', html)
            self.assertFalse(any(name.startswith(f"lessons/Ses {number} Old title/") for name in files))
        self.git(self.site, "merge", "--ff-only", ref)
        first = self.git(self.site, "rev-parse", ref)
        self.migrate()
        self.assertEqual(self.git(self.site, "rev-parse", ref), first)

    def test_course_publication_preserves_paths_on_title_edits_and_shares_assets(self):
        self.git(self.site, "config", "core.autocrlf", "true")
        self.write(self.video, "transcript.json", json.dumps({"title": "Ses 1: Initial title"}))
        self.write(self.video, "book.html", '<html><head><title>Notes</title>\n</head><body>\n'
                   '<article class="book-content"><script src="assets/mermaid.min.js"></script>'
                   '<p>Notes</p></article></body></html>\n')
        self.write(self.video, "assets/mermaid.min.js", "/* Mermaid */")
        self.prepare("--course", "Finance")
        ref = "codex/publish-lessons"
        html = self.git(self.site, "show", f"{ref}:lessons/courses/finance/ses-01/book.html")
        self.assertLess(html.index('<article class="book-content">'), html.index('aria-label="课程导航"'))
        self.git(self.site, "merge", "--ff-only", ref)
        original = self.git(self.site, "rev-parse", ref)
        self.prepare()
        self.assertEqual(self.git(self.site, "rev-parse", ref), original)
        self.write(self.video, "transcript.json", json.dumps({"title": "Introduction, renamed"}))
        self.prepare()
        manifest = json.loads(self.git(self.site, "show", f"{ref}:lessons/manifest.json"))
        self.assertEqual(manifest["test-video"]["folder"], "courses/finance/ses-01")
        self.assertEqual(manifest["test-video"]["title"], "Introduction, renamed")
        manifest["second"] = {"folder": "courses/finance/ses-02", "title": "Ses 2: Valuation", "course": "Finance"}
        page = build_course_pages(manifest)["finance"]
        self.assertLess(page.index("Introduction, renamed"), page.index("Ses 2: Valuation"))

    def test_conflicting_or_nested_note_paths_abort_before_publication(self):
        self.write(self.site, "lessons/manifest.json", json.dumps({
            "older": {"folder": "older", "title": "Ses 1", "course": "Finance"},
            "other": {"folder": "other", "title": "Ses 1", "course": "Finance"},
        }))
        self.commit(self.site)
        with self.assertRaises(ValueError):
            self.migrate()
        self.assertIsNone(publish.branch_tip("codex/publish-lessons", str(self.site)))
        self.assertEqual(self.git(self.site, "show", "HEAD:lessons/older/book.html"), "Existing notes")
        for folder in ("/absolute", "../outside", "courses/../../outside", "C:/outside", "courses\\outside"):
            with self.subTest(folder=folder), self.assertRaises(ValueError):
                publish.content_path(self.site, folder)


if __name__ == "__main__":
    unittest.main()
