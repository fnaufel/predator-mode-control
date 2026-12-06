# Issue tracker: GitHub

Issues and specs for this repo live as GitHub issues. Use the `gh` CLI from this clone; infer the repository from its remote.

## Issue operations

- Create: `gh issue create --title "..." --body-file <file>`.
- Read: `gh issue view <number> --json number,title,body,labels,comments`.
- List: `gh issue list --state open --json number,title,body,labels,comments`, adding `--label` or another `--state` as needed.
- Comment: `gh issue comment <number> --body-file <file>`.
- Label: `gh issue edit <number> --add-label "..."` or `--remove-label "..."`.
- Close: `gh issue close <number> --comment "..."`.
- Link a child: `gh issue create --parent <parent> ...`, or `gh issue edit <parent> --add-sub-issue <child>`. If sub-issues are unavailable, put `Part of #<parent>` in the child body.

## Pull requests as a triage surface

**PRs as a request surface: no.** Set this to `yes` if external PRs should enter the triage queue.

## Skill conventions

When a skill says "publish to the issue tracker," create a GitHub issue. When it says "fetch the relevant ticket," read that issue.

## Wayfinding operations

A wayfinding map is one issue labeled `wayfinder:map`; its child issues are tickets labeled `wayfinder:research`, `wayfinder:prototype`, `wayfinder:grilling`, or `wayfinder:task`. Link children as sub-issues where available. Represent blocking with GitHub issue dependencies; where unavailable, use `Blocked by: #<number>` in the child body. The frontier is the first open, unassigned child in map order whose blockers are closed. Claim it with `gh issue edit <number> --add-assignee @me`. Resolve it by commenting with the answer, closing it, and adding a context pointer to the map's decisions.
