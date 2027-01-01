#!/usr/bin/env bash
set -euo pipefail

expected=https://github.com/mohabdelkarim/ai-paper-scout
test "$(gh api user --jq .login)" = mohabdelkarim
remote=$(git remote get-url --push origin)
test "${remote%.git}" = "$expected"
test "$GITHUB_REF" = refs/heads/main
email=$(gh api user/emails --jq '.[] | select(.primary and .verified) | .email')
test -n "$email"
git config user.name MOHAbdelkarim
git config user.email "$email"
for role in AUTHOR COMMITTER; do
  ident=$(git var "GIT_${role}_IDENT")
  [[ "$ident" == "MOHAbdelkarim <$email> "* ]]
done

if [[ "${1:-}" == --check ]]; then
  exit 0
fi

git add -- README.md "reports/$EDITION.md" "reports/health/$EDITION.json"
git commit -m "Add the report for $EDITION"
git -c credential.helper= -c 'credential.https://github.com.helper=!gh auth git-credential' push origin HEAD:main
