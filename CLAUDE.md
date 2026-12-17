# Instructions for Claude in this repository

## Commits and attribution

- Never append `Co-Authored-By: Claude …` (or any other Claude or Anthropic co-author trailer) to a commit message.
- Never append `Claude-Session:` links or any other Claude session URL to commit messages or pull request text.
- Never add "Generated with Claude Code" or similar attribution to commits or pull requests.
- Every commit must use the identity configured for this repository
  (`Vijay Varma <106858027+VijayVarma1@users.noreply.github.com>`). Do not pass `--author`, `-c user.name`,
  `-c user.email` or `GIT_AUTHOR_*` / `GIT_COMMITTER_*` overrides.
- Do not change the global Git configuration (`git config --global …`); repository settings only.

`.claude/settings.json` turns off Claude Code's automatic commit, pull request and session-link attribution for this
repository (`attribution.commit = ""`, `attribution.pr = ""`, `attribution.sessionUrl = false`).
