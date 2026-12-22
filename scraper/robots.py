"""robots.txt rules with Google-style wildcards (stdlib robotparser ignores `*` and `$`)."""
import re


class RobotsRules:
    def __init__(self, rules: list[tuple[bool, str]]):
        self.rules = [(allow, pat, self._regex(pat)) for allow, pat in rules if pat]

    @staticmethod
    def _regex(pat: str) -> re.Pattern:
        anchored = pat.endswith("$")
        body = re.escape(pat[:-1] if anchored else pat).replace(r"\*", ".*")
        return re.compile(body + ("$" if anchored else ""))

    @classmethod
    def parse(cls, text: str, agent: str = "*") -> "RobotsRules":
        rules, agents, in_rules = [], set(), False
        for line in text.splitlines():
            line = line.split("#", 1)[0].strip()
            if ":" not in line:
                continue
            key, val = (x.strip() for x in line.split(":", 1))
            key = key.lower()
            if key == "user-agent":
                if in_rules:  # a new group starts
                    agents, in_rules = set(), False
                agents.add(val.lower())
            elif key in ("allow", "disallow"):
                in_rules = True
                if agent.lower() in agents:
                    rules.append((key == "allow", val))
        return cls(rules)

    def allowed(self, path_and_query: str) -> bool:
        best = None  # (length, allow)
        for allow, pat, rx in self.rules:
            if rx.match(path_and_query):
                cand = (len(pat), allow)
                if best is None or cand > best:  # longer wins; on a tie True (allow) > False
                    best = cand
        return True if best is None else best[1]
