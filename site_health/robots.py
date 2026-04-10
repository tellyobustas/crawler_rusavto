from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from urllib.parse import urlsplit

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class RobotsRule:
    pattern: str
    allow: bool
    regex: re.Pattern[str]
    specificity: int


@dataclass(slots=True)
class RobotsGroup:
    user_agents: list[str] = field(default_factory=list)
    rules: list[RobotsRule] = field(default_factory=list)


def _strip_comment(line: str) -> str:
    return line.split("#", 1)[0].strip()


def _pattern_to_regex(pattern: str) -> re.Pattern[str]:
    escaped = re.escape(pattern)
    escaped = escaped.replace(r"\*", ".*")
    if escaped.endswith(r"\$"):
        escaped = escaped[:-2] + "$"
    return re.compile("^" + escaped)


class RobotsRules:
    def __init__(self, groups: list[RobotsGroup] | None = None) -> None:
        self.groups = groups or []

    @classmethod
    def parse(cls, text: str) -> "RobotsRules":
        groups: list[RobotsGroup] = []
        current_group: RobotsGroup | None = None

        for raw_line in text.splitlines():
            line = _strip_comment(raw_line)
            if not line or ":" not in line:
                continue

            field_name, value = [part.strip() for part in line.split(":", 1)]
            field_name_lower = field_name.lower()
            value_lower = value.lower()

            if field_name_lower == "user-agent":
                if current_group is None or current_group.rules:
                    current_group = RobotsGroup()
                    groups.append(current_group)
                current_group.user_agents.append(value_lower)
                continue

            if current_group is None:
                continue

            if field_name_lower in {"allow", "disallow"}:
                if value == "":
                    continue
                current_group.rules.append(
                    RobotsRule(
                        pattern=value,
                        allow=field_name_lower == "allow",
                        regex=_pattern_to_regex(value),
                        specificity=len(value),
                    )
                )

        return cls(groups)

    def can_fetch(self, user_agent: str, url: str) -> bool:
        if not self.groups:
            return True

        candidate_rules = self._rules_for_user_agent(user_agent)
        if not candidate_rules:
            return True

        parsed = urlsplit(url)
        target = parsed.path or "/"
        if parsed.query:
            target = f"{target}?{parsed.query}"

        matched: list[RobotsRule] = [rule for rule in candidate_rules if rule.regex.search(target)]
        if not matched:
            return True

        matched.sort(key=lambda item: (item.specificity, item.allow), reverse=True)
        return matched[0].allow

    def _rules_for_user_agent(self, user_agent: str) -> list[RobotsRule]:
        ua = user_agent.lower()
        specific: list[RobotsRule] = []
        wildcard: list[RobotsRule] = []
        for group in self.groups:
            if any(agent != "*" and ua.startswith(agent) for agent in group.user_agents):
                specific.extend(group.rules)
            elif "*" in group.user_agents:
                wildcard.extend(group.rules)
        return specific or wildcard


class RobotsRegistry:
    def __init__(self, rules_by_host: dict[str, RobotsRules] | None = None) -> None:
        self.rules_by_host = rules_by_host or {}

    @classmethod
    def from_texts(cls, texts_by_host: dict[str, str]) -> "RobotsRegistry":
        return cls({host.lower(): RobotsRules.parse(text) for host, text in texts_by_host.items()})

    def can_fetch(self, user_agent: str, url: str) -> bool:
        host = (urlsplit(url).hostname or "").lower()
        if not host:
            return True

        rules = self._select_rules_for_host(host)
        if rules is None:
            return True
        return rules.can_fetch(user_agent, url)

    def _select_rules_for_host(self, host: str) -> RobotsRules | None:
        if host in self.rules_by_host:
            return self.rules_by_host[host]

        matches: list[tuple[int, RobotsRules]] = []
        for source_host, rules in self.rules_by_host.items():
            if host.endswith(f".{source_host}") or source_host.endswith(f".{host}"):
                matches.append((len(source_host), rules))

        if not matches:
            return None

        matches.sort(key=lambda item: item[0], reverse=True)
        return matches[0][1]


async def load_robots(fetch_text, robots_url: str) -> RobotsRules:
    try:
        text = await fetch_text(robots_url)
    except Exception as exc:  # pragma: no cover - depends on network/runtime environment
        logger.warning("Failed to load robots.txt from %s: %s", robots_url, exc)
        return RobotsRules()
    return RobotsRules.parse(text)
