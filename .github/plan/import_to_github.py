#!/usr/bin/env python3
"""Import the scikit-risk roadmap (labels, milestones and issues) into GitHub.

The plan lives next to this script in ``plan.json`` with issue bodies in
``issues/*.md``. The script is idempotent:

* labels and milestones are created only if missing (descriptions updated);
* issues are matched by a hidden ``<!-- skrisk-plan-id: ... -->`` marker, or
  by the ``existing_issue`` number for issues that were triaged in place;
* matching issues are updated (title, body, labels, milestone), otherwise
  they are created.

It uses the GitHub CLI (``gh``) for authentication and API calls, so no token
or extra Python dependency is required.

Usage:
    python .github/plan/import_to_github.py            # dry run (no API calls)
    python .github/plan/import_to_github.py --apply    # create/update on GitHub
    python .github/plan/import_to_github.py --apply --repo owner/repo
    python .github/plan/import_to_github.py --apply --skip-existing-issues
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any
from urllib.parse import quote

PLAN_DIR = Path(__file__).resolve().parent
DEFAULT_PLAN_FILE = PLAN_DIR / "plan.json"
MARKER_RE = re.compile(r"<!--\s*skrisk-plan-id:\s*([A-Za-z0-9_-]+)\s*-->")


class PlanError(RuntimeError):
    pass


def load_plan(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as fh:
        plan = json.load(fh)
    for key in ("labels", "milestones", "issues"):
        if key not in plan:
            raise PlanError(f"plan file {path} is missing top-level key {key!r}")
    return plan


def validate_plan(plan: dict[str, Any], base_dir: Path) -> None:
    label_names = {label["name"] for label in plan["labels"]}
    milestone_titles = {milestone["title"] for milestone in plan["milestones"]}
    seen_ids: set[str] = set()
    seen_existing: set[int] = set()
    for issue in plan["issues"]:
        iid = issue["id"]
        if iid in seen_ids:
            raise PlanError(f"duplicate plan id: {iid}")
        seen_ids.add(iid)
        if issue["milestone"] not in milestone_titles:
            raise PlanError(f"{iid}: unknown milestone {issue['milestone']!r}")
        unknown_labels = sorted(set(issue["labels"]) - label_names)
        if unknown_labels:
            raise PlanError(f"{iid}: unknown labels {unknown_labels}")
        body_file = base_dir / issue["body_file"]
        if not body_file.is_file():
            raise PlanError(f"{iid}: missing body file {body_file}")
        if "existing_issue" in issue:
            number = issue["existing_issue"]
            if number in seen_existing:
                raise PlanError(f"existing issue #{number} mapped more than once")
            seen_existing.add(number)


def compose_body(issue: dict[str, Any], base_dir: Path) -> str:
    body = (base_dir / issue["body_file"]).read_text(encoding="utf-8").strip()
    depends = issue.get("depends_on") or []
    footer = ["", "---", ""]
    if depends:
        footer.append(
            "**Plan ID:** `%s` · **Depends on:** %s"
            % (
                issue["id"],
                ", ".join(f"`{dep}`" for dep in depends),
            )
        )
    else:
        footer.append("**Plan ID:** `%s`" % issue["id"])
    if "existing_issue" in issue:
        footer.append("")
        footer.append("_Triaged from existing issue #%s._" % issue["existing_issue"])
    footer.extend(["", f"<!-- skrisk-plan-id: {issue['id']} -->"])
    return body + "\n" + "\n".join(footer) + "\n"


def run_gh(args: list[str], input_data: str | None = None) -> str:
    proc = subprocess.run(
        ["gh", *args],
        input=input_data,
        text=True,
        capture_output=True,
    )
    if proc.returncode != 0:
        raise PlanError(
            f"`gh {' '.join(args)}` failed (exit {proc.returncode}):\n{proc.stderr.strip()}"
        )
    return proc.stdout


def gh_api(method: str, path: str, payload: Any | None = None) -> Any:
    args = ["api", "--method", method, path]
    input_data = None
    if payload is not None:
        args.extend(["--input", "-"])
        input_data = json.dumps(payload)
    output = run_gh(args, input_data=input_data)
    return json.loads(output) if output.strip() else None


def gh_get_all(path: str) -> list[dict[str, Any]]:
    output = run_gh(["api", "--paginate", "--slurp", path])
    pages = json.loads(output)
    items: list[dict[str, Any]] = []
    for page in pages:
        if isinstance(page, list):
            items.extend(page)
        else:
            items.append(page)
    return items


def detect_repo() -> str | None:
    try:
        url = subprocess.check_output(
            ["git", "remote", "get-url", "origin"],
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
    except Exception:
        return None
    patterns = [
        r"^git@github\.com:(?P<repo>[^/]+/[^/]+?)(?:\.git)?$",
        r"^ssh://git@github\.com/(?P<repo>[^/]+/[^/]+?)(?:\.git)?$",
        r"^https?://github\.com/(?P<repo>[^/]+/[^/]+?)(?:\.git)?/?$",
    ]
    for pattern in patterns:
        match = re.match(pattern, url)
        if match:
            return match.group("repo")
    return None


def describe_issue_action(issue: dict[str, Any]) -> str:
    if "existing_issue" in issue:
        return f"UPDATE #{issue['existing_issue']} -> {issue['id']} | {issue['title']}"
    return f"CREATE {issue['id']} | {issue['title']}"


def print_dry_run(plan: dict[str, Any]) -> None:
    print(f"DRY RUN — {plan.get('name', 'GitHub plan')}")
    print(f"Labels to ensure:     {len(plan['labels'])}")
    print(f"Milestones to ensure: {len(plan['milestones'])}")
    n_update = sum(1 for i in plan["issues"] if "existing_issue" in i)
    n_create = len(plan["issues"]) - n_update
    print(
        f"Issues planned:       {len(plan['issues'])} ({n_create} create, {n_update} update existing)"
    )
    print()
    print("Milestones:")
    for milestone in plan["milestones"]:
        count = sum(1 for i in plan["issues"] if i["milestone"] == milestone["title"])
        print(f"  - {milestone['title']} ({count} issues)")
    print()
    print("Existing issues to update in place:")
    for issue in plan["issues"]:
        if "existing_issue" in issue:
            print(f"  #{issue['existing_issue']} -> {issue['id']}: {issue['title']}")
    print()
    print("Use --apply to create/update labels, milestones and issues on GitHub.")
    print(
        "Tip: run the triage commands in existing-issues.md afterwards to close the legacy milestone."
    )


def ensure_labels(repo: str, labels: list[dict[str, Any]]) -> None:
    existing = {
        item["name"]: item for item in gh_get_all(f"repos/{repo}/labels?per_page=100")
    }
    for label in labels:
        name = label["name"]
        payload = {
            "new_name": name,
            "color": label["color"].lstrip("#"),
            "description": label.get("description", ""),
        }
        current = existing.get(name)
        if current is None:
            created = gh_api(
                "POST",
                f"repos/{repo}/labels",
                {
                    "name": name,
                    "color": payload["color"],
                    "description": payload["description"],
                },
            )
            print(f"  + label {created['name']}")
        else:
            if (
                current.get("color", "").lower() != payload["color"].lower()
                or (current.get("description") or "") != payload["description"]
            ):
                gh_api(
                    "PATCH",
                    f"repos/{repo}/labels/{quote(name, safe='')}",
                    {
                        "color": payload["color"],
                        "description": payload["description"],
                    },
                )
                print(f"  ~ label {name}")
    print(f"Labels ready ({len(labels)}).")


def ensure_milestones(repo: str, milestones: list[dict[str, Any]]) -> dict[str, int]:
    existing_items = gh_get_all(f"repos/{repo}/milestones?state=all&per_page=100")
    existing = {item["title"]: item for item in existing_items}
    numbers: dict[str, int] = {}
    for milestone in milestones:
        title = milestone["title"]
        description = milestone.get("description", "")
        current = existing.get(title)
        if current is None:
            payload: dict[str, Any] = {"title": title, "description": description}
            if milestone.get("due_on"):
                payload["due_on"] = milestone["due_on"]
            created = gh_api("POST", f"repos/{repo}/milestones", payload)
            numbers[title] = created["number"]
            print(f"  + milestone {title} (#{created['number']})")
        else:
            if (current.get("description") or "") != description:
                gh_api(
                    "PATCH",
                    f"repos/{repo}/milestones/{current['number']}",
                    {
                        "description": description,
                    },
                )
                print(f"  ~ milestone {title} (#{current['number']})")
            numbers[title] = current["number"]
    print(f"Milestones ready ({len(milestones)}).")
    return numbers


def fetch_issues(
    repo: str,
) -> tuple[dict[str, dict[str, Any]], dict[int, dict[str, Any]]]:
    items = gh_get_all(f"repos/{repo}/issues?state=all&per_page=100")
    by_marker: dict[str, dict[str, Any]] = {}
    by_number: dict[int, dict[str, Any]] = {}
    for item in items:
        if "pull_request" in item:
            continue
        by_number[item["number"]] = item
        marker = MARKER_RE.search(item.get("body") or "")
        if marker:
            by_marker[marker.group(1)] = item
    return by_marker, by_number


def apply_plan(
    repo: str,
    plan: dict[str, Any],
    base_dir: Path,
    *,
    skip_existing_issues: bool,
) -> None:
    auth = subprocess.run(["gh", "auth", "status"], text=True, capture_output=True)
    if auth.returncode != 0:
        raise PlanError(
            "GitHub CLI is not authenticated. Run `gh auth login` first.\n"
            + auth.stderr.strip()
        )

    print(f"Applying plan to {repo} ...")
    ensure_labels(repo, plan["labels"])
    milestone_numbers = ensure_milestones(repo, plan["milestones"])
    by_marker, by_number = fetch_issues(repo)

    created = updated = skipped = 0
    for issue in plan["issues"]:
        iid = issue["id"]
        target = by_marker.get(iid)
        if target is None and "existing_issue" in issue:
            candidate = by_number.get(issue["existing_issue"])
            if candidate is not None:
                candidate_marker = MARKER_RE.search(candidate.get("body") or "")
                if candidate_marker and candidate_marker.group(1) != iid:
                    print(
                        f"  ! skipping {iid}: existing issue #{candidate['number']} "
                        f"is already mapped to {candidate_marker.group(1)}"
                    )
                    skipped += 1
                    continue
                if skip_existing_issues:
                    print(
                        f"  - skip {iid}: --skip-existing-issues leaves "
                        f"#{candidate['number']} untouched"
                    )
                    skipped += 1
                    continue
                target = candidate

        payload = {
            "title": issue["title"],
            "body": compose_body(issue, base_dir),
            "labels": issue["labels"],
            "milestone": milestone_numbers[issue["milestone"]],
        }

        if target is not None:
            number = target["number"]
            result = gh_api("PATCH", f"repos/{repo}/issues/{number}", payload)
            by_marker[iid] = result
            by_number[number] = result
            updated += 1
            print(f"  ~ #{number} {iid}: {issue['title']}")
        else:
            result = gh_api("POST", f"repos/{repo}/issues", payload)
            by_marker[iid] = result
            by_number[result["number"]] = result
            created += 1
            print(f"  + #{result['number']} {iid}: {issue['title']}")

    print()
    print(f"Done: {created} created, {updated} updated, {skipped} skipped.")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Create/update scikit-risk labels, milestones and issues on GitHub.",
    )
    parser.add_argument(
        "--repo",
        help="GitHub repository as OWNER/REPO (default: detected from git origin).",
    )
    parser.add_argument(
        "--plan-file",
        type=Path,
        default=DEFAULT_PLAN_FILE,
        help=f"Path to plan.json (default: {DEFAULT_PLAN_FILE}).",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Actually call GitHub. Without this flag the script only prints a preview.",
    )
    parser.add_argument(
        "--skip-existing-issues",
        action="store_true",
        help=(
            "Do not update existing issues mapped in plan.json (skip those plan entries "
            "unless they already carry their plan marker)."
        ),
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    plan = load_plan(args.plan_file)
    base_dir = args.plan_file.resolve().parent
    validate_plan(plan, base_dir)

    if not args.apply:
        print_dry_run(plan)
        return 0

    repo = args.repo or detect_repo()
    if not repo:
        print(
            "Error: could not detect GitHub repository from git origin; pass --repo OWNER/REPO.",
            file=sys.stderr,
        )
        return 2
    if not re.match(r"^[^/\s]+/[^/\s]+$", repo):
        print(
            f"Error: invalid --repo value {repo!r}; expected OWNER/REPO.",
            file=sys.stderr,
        )
        return 2

    try:
        apply_plan(
            repo,
            plan,
            base_dir,
            skip_existing_issues=args.skip_existing_issues,
        )
    except PlanError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
