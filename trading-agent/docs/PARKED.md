# Parked: where we left off (2026-12-21)

**Status:** paused by the operator so we could start a new project. Nothing is running. The agent is paper-only.

## Done
- XAUUSD paper-trading agent: state engine, Jev client, policy, hard risk layer, paper broker, journal, replay, nightly review and promotion. All 39 tests pass.
- Draft PR #1 on `claude/determined-euler-hvh99i`.
- Research doc and build plan, with gates G1–G6. All gates are NOT APPROVED.

## Open items when we resume
1. **G2: check the Jev API format** against the real TypeSafe key. The key isn't in the cloud env. Share it through `request_credential`, or run this on the local machine through Remote Control.
2. **Hook Jev up to the options lab** for an A/B performance test. The lab lives on the operator's computer, so share the folder through Remote Control or push it to GitHub.
3. **Vercel check fails on `main`,** not because of this PR: `app/clients/page.tsx` reads `session.user.id`. Fix it with a `types/next-auth.d.ts` augmentation, and optionally add a `.vercelignore` for `trading-agent/`.
4. **Get XAUUSD tick CSVs** for the replay and shadow runs.

## Environment notes
- Default env allowed hosts: `dev.meta.ai`, `api.meta.ai` (`reachagents.com` was removed).
- Skipped: ReachAgents (ad network for agents). Muse (Meta) is limited to Meta employees.
