"""Pin every ghcr.io/dead-stock-doctor image in docker-compose.yml to the commit its clone is on (`make pin`).

Each repo's CI pushes ghcr.io/dead-stock-doctor/<repo>:<full git sha> from main, so a pin is a commit that is on
that repo's main and has passed its CI. Run it after `make clone-all`, check the diff, and commit it.
"""
import re
import subprocess
import sys

from siblings import ROOT

IMAGE = re.compile(r"(ghcr\.io/dead-stock-doctor/(dsd-[a-z0-9-]+)):(\S+)")


def main() -> int:
    compose = ROOT / "docker-compose.yml"
    text = compose.read_text(encoding="utf-8")
    shas: dict[str, str] = {}
    for repo in sorted({m.group(2) for m in IMAGE.finditer(text)}):
        clone = ROOT.parent / repo
        if not (clone / ".git").exists():
            print(f"{repo}: no clone at {clone}; run `make clone-all`", file=sys.stderr)
            return 1
        shas[repo] = subprocess.run(["git", "-C", str(clone), "rev-parse", "HEAD"], check=True, capture_output=True,
                                    text=True).stdout.strip()
    new = IMAGE.sub(lambda m: f"{m.group(1)}:{shas[m.group(2)]}", text)
    compose.write_text(new, encoding="utf-8", newline="\n")
    for repo, sha in shas.items():
        print(f"{repo:20} {sha[:12]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
