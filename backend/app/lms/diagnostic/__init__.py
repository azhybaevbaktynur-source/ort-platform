"""The diagnostic (docs/phases/DIAGNOSTIC_ONBOARDING_DESIGN.md; slice D2): the `kind: diagnostic` bundle import
(`importer`), the student's set of blocks (`service`: state, start = resume or next block, skip), the `diag_block`
log hook (`hooks`; the plan side of a finished block is D3's `ATTEMPT_FINAL_HOOKS`), the rollout flag (`flag`) and
the routes (`router`).

Importing the package registers the log hook (idempotent), as `app.lms.grading` does for the gradebook."""
from app.lms.diagnostic.hooks import register_hooks

register_hooks()
