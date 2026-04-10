from __future__ import annotations

import unittest

from site_health.robots import RobotsRegistry, RobotsRules


ROBOTS_TXT = """
User-Agent: *
Disallow: /private/
Disallow: *.php*
Allow: /forum/*.php*
Disallow: /*?page=
"""


class RobotsTests(unittest.TestCase):
    def test_robots_parser_respects_allow_over_disallow(self) -> None:
        rules = RobotsRules.parse(ROBOTS_TXT)

        self.assertFalse(rules.can_fetch("SiteHealthBot/1.0", "https://rusavto.moisait.net/private/data/"))
        self.assertFalse(rules.can_fetch("SiteHealthBot/1.0", "https://rusavto.moisait.net/index.php"))
        self.assertTrue(rules.can_fetch("SiteHealthBot/1.0", "https://rusavto.moisait.net/forum/viewtopic.php"))
        self.assertFalse(rules.can_fetch("SiteHealthBot/1.0", "https://rusavto.moisait.net/catalog/?page=2"))

    def test_registry_selects_rules_by_matching_host(self) -> None:
        registry = RobotsRegistry.from_texts(
            {
                "www.rusavtomatika.com": "User-Agent: *\nDisallow: /private/",
                "www.rusavto.moisait.net": "User-Agent: *\nDisallow: /beta/",
            }
        )

        self.assertFalse(
            registry.can_fetch("SiteHealthBot/1.0", "https://www.rusavtomatika.com/private/data/")
        )
        self.assertFalse(
            registry.can_fetch("SiteHealthBot/1.0", "https://www.rusavto.moisait.net/beta/page/")
        )
        self.assertTrue(
            registry.can_fetch("SiteHealthBot/1.0", "https://rusavtomatika.com/open/page/")
        )


if __name__ == "__main__":
    unittest.main()
