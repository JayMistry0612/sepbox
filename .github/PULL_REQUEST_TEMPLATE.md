## Summary

<!-- Briefly describe what this PR changes and why. -->

Closes #

## Affected Components

- [ ] `engine/` (Python / FastAPI / Alembic)
- [ ] `contracts/` (Rust / Soroban)
- [ ] `inspector/` (Next.js / TypeScript)
- [ ] `scripts/` or `docs/`

## Checklist

- [ ] **Linked issue:** Referenced the target issue (`Closes #<number>`)
- [ ] **Tests passed:**
  - `docker compose exec engine pytest -v` (if `engine/` or `scripts/` modified)
  - `cargo test --verbose` and `stellar contract build` (if `contracts/` modified)
  - `npm run typecheck && npm run build` (if `inspector/` modified)
- [ ] **Scope respected:** Changes are focused, minimal, and follow [`inspector/DESIGN.md`](inspector/DESIGN.md) for any UI updates
- [ ] **No secrets committed:** Verified no `.env` files, private seeds (`S...`), JWT secrets, or webhook tokens are included

## Screenshots (UI Changes Only)

<!-- Attach before/after screenshots of http://localhost:3000 if applicable. -->
