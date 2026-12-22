# Regression guard for the upload validator: a skill whose description is over 1024 characters,
# or carries an XML-like tag (even a placeholder such as <name>), is refused when the .plugin is
# uploaded. 0.5.0 shipped three such descriptions; these tests keep the limits in the repository.
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILLS = ROOT / "skills"
MANIFEST = ROOT / ".claude-plugin" / "plugin.json"

NAME_MAX = 64
DESCRIPTION_MAX = 1024
MANIFEST_DESCRIPTION_MAX = 500
NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")


def frontmatter(path: Path) -> dict[str, str]:
    text = path.read_text(encoding="utf-8")
    match = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if match is None:
        return {}
    fields = {}
    for line in match.group(1).split("\n"):
        key, sep, value = line.partition(":")
        if sep and re.fullmatch(r"[A-Za-z_-]+", key):
            fields[key] = value.strip()
    return fields


class SkillFrontmatterTests(unittest.TestCase):
    def skills(self):
        found = sorted(SKILLS.glob("*/SKILL.md"))
        self.assertTrue(found, "no skills found")
        return found

    def test_every_skill_has_a_name_and_a_description(self):
        for skill in self.skills():
            fields = frontmatter(skill)
            with self.subTest(skill=skill.parent.name):
                self.assertIn("name", fields)
                self.assertTrue(fields.get("description"), "empty description")

    def test_names_are_plain_and_match_their_folder(self):
        for skill in self.skills():
            name = frontmatter(skill).get("name", "")
            with self.subTest(skill=skill.parent.name):
                self.assertEqual(name, skill.parent.name)
                self.assertLessEqual(len(name), NAME_MAX)
                self.assertRegex(name, NAME_RE)

    def test_descriptions_fit_the_upload_limit(self):
        too_long = {}
        for skill in self.skills():
            description = frontmatter(skill).get("description", "")
            if len(description) > DESCRIPTION_MAX:
                too_long[skill.parent.name] = len(description)
        self.assertEqual(too_long, {}, f"descriptions over {DESCRIPTION_MAX} characters")

    def test_descriptions_carry_no_angle_brackets(self):
        tagged = {}
        for skill in self.skills():
            description = frontmatter(skill).get("description", "")
            if "<" in description or ">" in description:
                tagged[skill.parent.name] = re.findall(r"<[^>]*>?", description)
        self.assertEqual(tagged, {}, "angle brackets read as XML tags by the upload validator")

    def test_the_manifest_description_fits_its_limit(self):
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        self.assertLessEqual(len(manifest["description"]), MANIFEST_DESCRIPTION_MAX)


if __name__ == "__main__":
    unittest.main()
