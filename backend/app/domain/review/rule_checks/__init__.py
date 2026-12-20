"""Rule checks: deterministic checks that find doubtful places in a score.

They cost nothing and give the same answer every time, so they run before any AI review layer.
Each check is one pure function `check_<name>(context) -> tuple[ReviewIssue, ...]`;
`RuleCheckLayer` builds the shared `CheckContext` once and runs every check.
"""
