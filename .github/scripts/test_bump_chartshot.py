#!/usr/bin/env python3
"""Tests for bump-chartshot.py, and mostly for the refusals.

The happy path is checked every release by the workflow that runs the script:
Scoop installs the manifest it wrote, on Windows, and runs the binary. What that
run cannot show is a refusal, because a healthy release does not produce one.
These do.

Every file is served different bytes, so every digest differs. That is what
lets a test see a digest land beside the wrong URL: with one body for both zips,
a rewrite that gave 64bit the arm64 digest would pass.

This is test_bump_jr.py for chartshot's names, with test_bump_zigvet.py's tests
of the refusal to move back.
"""

from __future__ import annotations

import contextlib
import copy
import hashlib
import importlib.util
import io
import json
import os
import tempfile
import unittest
import unittest.mock
import urllib.error
from pathlib import Path

HERE = Path(__file__).parent
SPEC = importlib.util.spec_from_file_location("bump_chartshot", HERE / "bump-chartshot.py")
bump = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(bump)

OLD = "https://github.com/kmoneil/chartshot-cli/releases/download/v1.0.0"
BASE = "https://github.com/kmoneil/chartshot-cli/releases/download/v2.0.0"
ZERO = "0" * 64

MANIFEST = {
    "version": "1.0.0",
    "description": "Charts from JSON as PNG, SVG or a link, drawn by charts.littleguy.dev",
    "homepage": "https://github.com/kmoneil/chartshot-cli",
    "license": "Apache-2.0",
    "architecture": {
        "64bit": {
            "url": f"{OLD}/chartshot_1.0.0_windows_amd64.zip",
            "hash": ZERO,
            "extract_dir": "chartshot_1.0.0_windows_amd64",
        },
        "arm64": {
            "url": f"{OLD}/chartshot_1.0.0_windows_arm64.zip",
            "hash": ZERO,
            "extract_dir": "chartshot_1.0.0_windows_arm64",
        },
    },
    "bin": "chartshot.exe",
    "post_install": ["$skill = Join-Path $env:USERPROFILE '.claude\\skills'"],
    "notes": ["chartshot's agent skill is in ~\\.claude\\skills\\chartshot"],
}
TEXT = json.dumps(MANIFEST, indent=4) + "\n"

ZIPS = ["chartshot_2.0.0_windows_amd64.zip", "chartshot_2.0.0_windows_arm64.zip"]
# What a release publishes, the files no manifest here names included.
PUBLISHED = ZIPS + [
    f"chartshot_2.0.0_{platform}.tar.gz"
    for platform in ("linux_amd64", "linux_arm64", "darwin_amd64", "darwin_arm64")
]


def body(name: str) -> bytes:
    return f"the bytes of {name}".encode()


def digest(name: str) -> str:
    return hashlib.sha256(body(name)).hexdigest()


def honest() -> dict[str, str]:
    return {n: digest(n) for n in PUBLISHED}


def edited(change) -> str:
    """The manifest with one thing changed, as text."""
    manifest = copy.deepcopy(MANIFEST)
    change(manifest)
    return json.dumps(manifest, indent=4) + "\n"


class Stub:
    """Stands in for the network: a manifest, and different bytes per file."""

    def __init__(self, sums: dict[str, str], bodies: dict[str, bytes] | None = None):
        self.sums, self.bodies = sums, bodies or {}
        self.urls: list[str] = []

    def __call__(self, url: str, dest: Path | None = None) -> bytes:
        self.urls.append(url)
        name = url.rsplit("/", 1)[1]
        if name == "checksums.txt":
            return "".join(f"{d}  {n}\n" for n, d in self.sums.items()).encode()
        data = self.bodies.get(name, body(name))
        if dest is not None:
            dest.write_bytes(data)
        return data


class PlanTest(unittest.TestCase):
    def setUp(self):
        scratch = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = scratch / "chartshot.json"
        self.path.write_text(TEXT)
        self.downloads = scratch / "dist"
        self.enterContext(unittest.mock.patch.dict(os.environ, {"CHARTSHOT_DOWNLOAD_DIR": str(self.downloads)}))
        self.addCleanup(setattr, bump, "fetch", bump.fetch)

    def use(self, sums, bodies=None):
        bump.fetch = Stub(sums, bodies)
        return bump.fetch

    def refusal(self, text=None):
        if text is not None:
            self.assertNotEqual(text, TEXT, "the test's own edit did not happen")
            self.path.write_text(text)
        with self.assertRaises(bump.Refused) as caught:
            bump.plan(self.path, "v2.0.0", "kmoneil/chartshot-cli")
        return str(caught.exception)

    def test_a_manifest_the_file_contradicts_is_refused(self):
        """The one that matters: checksums.txt says one thing, the bytes another."""
        self.use(honest(), {"chartshot_2.0.0_windows_arm64.zip": b"not what the manifest hashed"})
        self.assertIn("chartshot_2.0.0_windows_arm64.zip hashes to", self.refusal())
        self.assertEqual(self.path.read_text(), TEXT, "the manifest was written anyway")

    def test_a_release_without_windows_zips_is_refused(self):
        """Every release before Windows shipped: the tarballs are there and no zip is."""
        sums = {n: d for n, d in honest().items() if not n.endswith(".zip")}
        self.use(sums)
        self.assertIn("v2.0.0 publishes no chartshot_2.0.0_windows_amd64.zip", self.refusal())

    def test_an_empty_manifest_is_refused(self):
        self.use({})
        self.assertIn("checksums.txt held no digests", self.refusal())

    def test_a_missing_architecture_is_refused(self):
        self.use(honest())
        text = edited(lambda m: m["architecture"].pop("arm64"))
        self.assertIn("architectures are ['64bit'], and this script knows ['64bit', 'arm64']", self.refusal(text))

    def test_a_url_in_another_repository_is_refused(self):
        self.use(honest())

        def move(m):
            m["architecture"]["arm64"]["url"] = m["architecture"]["arm64"]["url"].replace("kmoneil/chartshot-cli", "someone/chartshot-cli")

        self.assertIn("arm64's url points at someone/chartshot-cli, not kmoneil/chartshot-cli", self.refusal(edited(move)))

    def test_the_zips_cannot_be_crossed(self):
        self.use(honest())

        def cross(m):
            m["architecture"]["64bit"]["url"] = f"{OLD}/chartshot_1.0.0_windows_arm64.zip"
            m["architecture"]["64bit"]["extract_dir"] = "chartshot_1.0.0_windows_arm64"

        self.assertIn(
            "64bit's url fetches the windows_arm64 zip, and this script expects windows_amd64",
            self.refusal(edited(cross)),
        )

    def test_a_tarball_is_refused(self):
        """The tarballs are Homebrew's; Scoop extracts the zip without 7-Zip."""
        self.use(honest())

        def tarball(m):
            m["architecture"]["64bit"]["url"] = f"{OLD}/chartshot_1.0.0_windows_amd64.tar.gz"

        self.assertIn("64bit's url is not a release download this script can read", self.refusal(edited(tarball)))

    def test_an_extract_dir_that_is_not_the_zips_is_refused(self):
        """Scoop would extract a directory the zip does not hold, and install nothing."""
        self.use(honest())

        def elsewhere(m):
            m["architecture"]["arm64"]["extract_dir"] = "chartshot"

        self.assertIn(
            "arm64 extracts chartshot from chartshot_1.0.0_windows_arm64.zip, which holds chartshot_1.0.0_windows_arm64",
            self.refusal(edited(elsewhere)),
        )

    def test_a_url_whose_name_disagrees_with_its_tag_is_refused(self):
        self.use(honest())

        def mixed(m):
            m["architecture"]["64bit"]["url"] = f"{OLD}/chartshot_0.9.0_windows_amd64.zip"
            m["architecture"]["64bit"]["extract_dir"] = "chartshot_0.9.0_windows_amd64"

        self.assertIn("64bit's url names 0.9.0 under the tag v1.0.0", self.refusal(edited(mixed)))

    def test_a_list_where_a_string_belongs_is_refused(self):
        """hunk's manifest carries lists; a chartshot entry is one file and one hash."""
        self.use(honest())

        def listed(m):
            m["architecture"]["64bit"]["url"] = [m["architecture"]["64bit"]["url"]]

        self.assertIn("64bit needs a url, a hash and an extract_dir, each a single string", self.refusal(edited(listed)))

    def test_a_manifest_without_a_version_is_refused(self):
        self.use(honest())
        self.assertIn("the manifest has no version", self.refusal(edited(lambda m: m.pop("version"))))

    def test_an_older_release_is_refused_before_anything_is_fetched(self):
        """A release workflow run again on an old tag asks for exactly this."""
        stub = self.use(honest())
        with self.assertRaises(bump.Refused) as caught:
            bump.plan(self.path, "v0.9.9", "kmoneil/chartshot-cli")
        self.assertIn("chartshot.json points at v1.0.0, which is newer than v0.9.9", str(caught.exception))
        self.assertIn("A bump never moves a manifest back", str(caught.exception))
        self.assertEqual(stub.urls, [], "a downgrade fetched before it was refused")
        self.assertEqual(self.path.read_text(), TEXT)

    def test_versions_compare_as_numbers_in_every_component(self):
        """v0.2.10 after v0.2.9 is the row a string comparison gets backwards."""
        rows = [
            # (the manifest's release, the tag asked for, refused)
            ("1.0.0", "v0.9.9", True),
            ("1.2.0", "v1.1.9", True),
            ("1.1.2", "v1.1.1", True),
            ("0.2.10", "v0.2.9", True),
            ("0.2.9", "v0.2.10", False),
            ("0.10.0", "v0.9.0", True),
            ("0.9.0", "v0.10.0", False),
            ("9.0.0", "v10.0.0", False),
            ("1.0.0", "v1.0.0", False),
        ]
        for have, want, refused in rows:
            with self.subTest(have=have, want=want):
                self.path.write_text(TEXT.replace("1.0.0", have))
                v = want.removeprefix("v")
                self.use({n: digest(n) for n in (f"chartshot_{v}_windows_amd64.zip", f"chartshot_{v}_windows_arm64.zip")})
                if refused:
                    with self.assertRaises(bump.Refused) as caught:
                        bump.plan(self.path, want, "kmoneil/chartshot-cli")
                    self.assertIn(f"points at v{have}, which is newer than {want}", str(caught.exception))
                else:
                    text, _ = bump.plan(self.path, want, "kmoneil/chartshot-cli")
                    self.assertEqual(json.loads(text)["version"], v)

    def test_the_version_alone_is_enough_to_refuse(self):
        """scoop update compares the version, so a newer one there counts though every URL is older."""
        self.use(honest())
        text = edited(lambda m: m.update({"version": "3.0.0"}))
        self.assertIn("chartshot.json points at v3.0.0, which is newer than v2.0.0", self.refusal(text))

    def test_one_url_already_newer_is_enough_to_refuse(self):
        self.use(honest())

        def ahead(m):
            m["architecture"]["arm64"]["url"] = m["architecture"]["arm64"]["url"].replace("1.0.0", "3.0.0")
            m["architecture"]["arm64"]["extract_dir"] = "chartshot_3.0.0_windows_arm64"

        self.assertIn("chartshot.json points at v3.0.0, which is newer than v2.0.0", self.refusal(edited(ahead)))

    def test_a_version_that_is_not_a_release_is_refused(self):
        self.use(honest())
        text = edited(lambda m: m.update({"version": "1.0.0-rc.1"}))
        self.assertIn(
            "the manifest's version is v1.0.0-rc.1, which is not a release tag, so which is newer cannot be told",
            self.refusal(text),
        )

    def test_it_rewrites_the_version_urls_hashes_and_directories_and_nothing_else(self):
        self.use(honest())
        text, _ = bump.plan(self.path, "v2.0.0", "kmoneil/chartshot-cli")
        after = json.loads(text)
        self.assertEqual(after["version"], "2.0.0")
        self.assertNotIn("1.0.0", text)
        self.assertNotIn(ZERO, text)
        for key in ("64bit", "arm64"):
            after["architecture"][key] = MANIFEST["architecture"][key]
        after["version"] = MANIFEST["version"]
        self.assertEqual(after, MANIFEST, "something other than the version, urls, hashes and directories changed")

    def test_every_url_keeps_its_own_digest(self):
        """A 64bit zip with the arm64 digest would fail every install."""
        self.use(honest())
        after = json.loads(bump.plan(self.path, "v2.0.0", "kmoneil/chartshot-cli")[0])
        for key, platform in bump.FILES.items():
            entry = after["architecture"][key]
            name = f"chartshot_2.0.0_{platform}"
            self.assertEqual(entry["url"], f"{BASE}/{name}.zip")
            self.assertEqual(entry["hash"], digest(f"{name}.zip"))
            self.assertEqual(entry["extract_dir"], name)

    def test_the_downloads_are_kept_for_provenance(self):
        """verify-provenance.py asks about the bytes this hashed, so they have to be there."""
        self.use(honest())
        bump.plan(self.path, "v2.0.0", "kmoneil/chartshot-cli")
        for name in ZIPS:
            self.assertEqual((self.downloads / name).read_bytes(), body(name))

    def test_the_manifest_is_read_first_and_each_zip_once(self):
        stub = self.use(honest())
        bump.plan(self.path, "v2.0.0", "kmoneil/chartshot-cli")
        self.assertEqual(stub.urls[0], f"{BASE}/checksums.txt", "the manifest was not read first")
        self.assertEqual(sorted(stub.urls[1:]), sorted(f"{BASE}/{z}" for z in ZIPS))

    def test_the_manifest_keeps_its_layout(self):
        """Four-space indent, keys in their order, and a final newline, as Scoop's own are."""
        self.use(honest())
        text, _ = bump.plan(self.path, "v2.0.0", "kmoneil/chartshot-cli")
        self.assertTrue(text.endswith("}\n"))
        self.assertTrue(text.startswith('{\n    "version": "2.0.0",\n    "description"'))
        self.assertEqual(list(json.loads(text)), list(MANIFEST))


class MainTest(unittest.TestCase):
    """The command line: what it refuses, what it writes, and what a re-run does."""

    def setUp(self):
        scratch = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = scratch / "chartshot.json"
        self.path.write_text(TEXT)
        self.outputs = scratch / "outputs"
        self.addCleanup(setattr, bump, "fetch", bump.fetch)
        bump.fetch = Stub(honest())
        self.enterContext(unittest.mock.patch.dict(os.environ, {
            "GITHUB_OUTPUT": str(self.outputs),
            "CHARTSHOT_DOWNLOAD_DIR": str(scratch / "dist"),
        }))

    def run_main(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = bump.main(["--manifest", str(self.path), *args])
        return code, out.getvalue(), err.getvalue()

    def emitted(self):
        return dict(line.split("=", 1) for line in self.outputs.read_text().splitlines())

    def test_a_prerelease_is_refused(self):
        code, _, err = self.run_main("--tag", "v2.0.0-rc.1")
        self.assertEqual(code, 2)
        self.assertIn("v2.0.0-rc.1 is not a release tag", err)
        self.assertEqual(self.path.read_text(), TEXT)

    def test_a_refusal_exits_1_and_writes_nothing(self):
        bump.fetch = Stub({})
        code, _, err = self.run_main("--tag", "v2.0.0")
        self.assertEqual(code, 1)
        self.assertIn("refused: checksums.txt held no digests", err)
        self.assertEqual(self.path.read_text(), TEXT)

    def test_it_writes_the_manifest_and_says_so(self):
        code, out, _ = self.run_main("--tag", "v2.0.0")
        self.assertEqual(code, 0)
        self.assertIn("chartshot.json now points at 2.0.0", out)
        self.assertIn(f"{BASE}/chartshot_2.0.0_windows_arm64.zip", self.path.read_text())
        self.assertEqual(self.emitted(), {"version": "2.0.0", "changed": "true"})

    def test_check_says_and_writes_nothing(self):
        code, out, _ = self.run_main("--tag", "v2.0.0", "--check")
        self.assertEqual(code, 0)
        self.assertIn("--check: the manifest is unchanged on disk", out)
        self.assertEqual(self.path.read_text(), TEXT)
        self.assertEqual(self.emitted()["changed"], "true")

    def test_a_second_run_has_nothing_to_do(self):
        self.run_main("--tag", "v2.0.0")
        written = self.path.read_text()
        self.outputs.unlink()
        code, out, _ = self.run_main("--tag", "v2.0.0")
        self.assertEqual(code, 0)
        self.assertIn("chartshot.json already points at 2.0.0; nothing to do", out)
        self.assertEqual(self.path.read_text(), written)
        self.assertEqual(self.emitted(), {"version": "2.0.0", "changed": "false"})

    def test_an_older_tag_after_a_newer_one_exits_1_and_writes_nothing(self):
        """v2.0.0 is out and the manifest has it; then v1.0.0 is announced again."""
        self.run_main("--tag", "v2.0.0")
        written = self.path.read_text()
        self.outputs.unlink()
        code, out, err = self.run_main("--tag", "v1.0.0")
        self.assertEqual(code, 1)
        self.assertIn("refused: chartshot.json points at v2.0.0, which is newer than v1.0.0", err)
        self.assertEqual(out, "")
        self.assertEqual(self.path.read_text(), written)
        self.assertFalse(self.outputs.exists(), "a refused bump reported outputs to the workflow")


class FetchTest(unittest.TestCase):
    """A network failure is a refusal that names the URL, not a traceback."""

    def refusal(self, error):
        with unittest.mock.patch.object(bump.urllib.request, "urlopen", side_effect=error):
            with self.assertRaises(bump.Refused) as caught:
                bump.fetch(f"{BASE}/checksums.txt")
        return str(caught.exception)

    def test_a_missing_file_is_refused(self):
        error = urllib.error.HTTPError(f"{BASE}/checksums.txt", 404, "Not Found", None, None)
        self.assertIn("checksums.txt answered 404 Not Found", self.refusal(error))

    def test_an_unreachable_host_is_refused(self):
        self.assertIn("could not be reached: no route", self.refusal(urllib.error.URLError("no route")))


if __name__ == "__main__":
    unittest.main()
