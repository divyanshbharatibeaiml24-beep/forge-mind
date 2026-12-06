# Security Policy

## Secrets

- `.env` holds real credentials and is gitignored. **Never commit it.**
- Commit only `.env.example`, which contains placeholders.
- The NVIDIA API key is used server-side only. The UI receives a masked value and a configured flag, never the key itself.
- Generated task packages, logs, and Dockerfiles must not embed API keys.
- Before pushing, verify your staged changes:
  ```bash
  git diff --cached | grep -iE "nvapi-|api[_-]?key" || echo "no keys staged"
  ```

## If a Key Is Exposed

1. Revoke/rotate it immediately in the NVIDIA console.
2. Remove it from the working tree and from git history (e.g. `git filter-repo` or BFG).
3. Audit generated artifacts and logs for the old value.

## Deployment

The backend binds to `127.0.0.1` by default and has no authentication layer. Do not expose it to the public internet without adding authentication, TLS, and network restrictions.

## Reporting a Vulnerability

Open a private security advisory on the repository (or contact the maintainers directly). Please do not file public issues for undisclosed vulnerabilities.
