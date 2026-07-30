# Ledger Flow Backend

## Commands

- **Dev**: `pnpm dev`
- **Build**: `pnpm build`
- **Typecheck**: `pnpm typecheck`
- **Lint/Format**: `pnpm check` (fix: `pnpm check:fix`)
- **Test (all)**: `pnpm test`
- **Test (unit)**: `pnpm test:unit`
- **Test (integration)**: `pnpm test:integration`
- **Start**: `pnpm start`
- **DB Generate**: `pnpm db:generate`
- **DB Migrate**: `pnpm db:migrate`
- **DB Push**: `pnpm db:push`
- **DB Studio**: `pnpm db:studio`
- **DB Seed**: `pnpm db:seed`
- **DB Setup**: `pnpm db:setup`
- **DB Backup**: `pnpm db:backup`
- **OpenAPI Generate**: `pnpm openapi:generate`
- **OpenAPI Lint**: `pnpm openapi:lint`

## Conventions

- TypeScript strict mode, ESM only (`type: "module"`)
- Node.js built-in modules preferred over third-party when possible
- Biome for linting and formatting
- Vitest for testing
- Structured JSON logging (Pino) — never use `console.log`
- `.js` extensions in all relative imports
- Prisma 7 with `prisma-client` generator, `@prisma/adapter-pg` driver adapter
- Prisma schema in `prisma/schema.prisma`, generated client in `src/generated/prisma/`
- Prisma client singleton in `src/common/lib/prisma.ts`
- **Agent Restriction**: Never drop, reset, or delete the database (e.g., `db:drop`, `db:reset`).
- `src/generated/` is gitignored and excluded from Biome and tsc
- Pre-commit hook (Husky) runs: Biome check → typecheck → unit tests
- **Respect `.gitignore`**: Never `git add -f` or force-add any file matching a `.gitignore` pattern. If a file is gitignored, it stays untracked. The `.gitignore` exists for a reason — do not override it.

### Testing — Strict Test-Driven Development (Agent Must Follow)

Every code change must be accompanied by tests. There is no exception for "simple"
or "trivial" changes — those are exactly the ones that cause regressions.

- **TDD workflow**: Write the test first, see it fail, then implement the change,
  verify it passes. Never write implementation before the test.

- **Unit tests** (`pnpm test:unit`): Fast, mock repository layer, no database.
  Test business logic, validation, permissions, error handling, and edge cases
  in isolation. Every new service method needs at least one unit test.

- **Integration tests** (`pnpm test:integration`): Real database via Testcontainers.
  Test the full request → response lifecycle, database constraints, auth flows,
  and cross-module interactions.

- **Test structure for every feature or fix**:
  - At least one **success case** — verifies the happy path works end to end
  - At least one **error case** per possible failure mode — invalid input,
    unauthorized access, missing resources, conflicts, edge values
  - Descriptive test names that explain the scenario and expected outcome

- **Before committing**: Run `pnpm test` (unit + integration). All tests must pass.
  The pre-commit hook enforces unit tests; integration tests are the agent's
  responsibility to run manually before finalizing a change.

- **Never skip or disable a failing test** to make the suite pass. If a test fails
  unexpectedly, investigate and fix the root cause — do not comment it out, do not
  `.skip()` it, do not relax assertions to make it pass.

- **When fixing a bug**: Always write a test that reproduces the bug first.
  The fix is not complete until that test passes alongside all existing tests.

- **Never use `--no-verify`**, `--no-gpg-sign`, or any flag that bypasses pre-commit hooks.
  The pre-commit hook runs formatting, linting, typechecking, and unit tests for a reason.
  If the hook fails, fix the issues — do not skip it. Skipping hooks hides real problems
  that will surface in CI or production.

- **Never force-push (`--force` / `-f`)** to `main` or any shared branch. If a push is
  rejected, fetch and rebase — do not overwrite remote history.

- **Never run `git add .` or `git add -A` blindly.** Stage only intended files. Review
  `git status` and `git diff --staged` before committing.

- **Never amend a pushed commit** on a shared branch. Only amend local, unpublished commits.

- **Never run destructive git commands** like `git reset --hard`, `git clean -fd`, or
  `git checkout -- .` without explicit user confirmation. These irreversibly discard work.

### Commit Messages — Strict Conventional Commits

Every commit message must follow the [Conventional Commits](https://www.conventionalcommits.org/)
specification, with emojis. A commit message has this structure:

```
<type>(<scope>): <emoji> <short summary>

<body paragraph(s) — optional but required for non-trivial changes>

<footer(s) — optional>
```

**Types** (choose one):

| Type | Emoji | When to use |
|------|-------|-------------|
| `feat` | ✨ | New user-facing feature |
| `fix` | 🐛 | Bug fix |
| `refactor` | ♻️ | Code change that neither fixes a bug nor adds a feature |
| `perf` | ⚡ | Performance improvement |
| `chore` | 🔧 | Maintenance, tooling, config, dependencies |
| `docs` | 📝 | Documentation only |
| `test` | ✅ | Adding or updating tests |
| `style` | 🎨 | Formatting, whitespace, semicolons (no logic change) |
| `ci` | 👷 | CI/CD pipeline changes |
| `build` | 📦 | Build system or external dependencies |

**Scope** (optional but recommended): A lowercase noun identifying the affected module,
file, or area. Examples: `auth`, `tasks`, `dashboard`, `migrations`, `middleware`, `config`.

**Short summary** rules:
- Maximum **72 characters**
- Start with a **lowercase** present-tense verb
- No period at the end
- Must describe **what** the change does, not why

**Body** rules:
- Required for any non-trivial change (multi-file, new behavior, migration)
- Wrap at **72 characters**
- Explain **why** the change was made, not how
- Use bullet points (`-`) for lists

**Footers** (optional):
- `BREAKING CHANGE:` at the start, followed by description
- `Closed #123` / `Refs #123` for issue tracking

**Examples:**

```
chore(middleware): 🔧 add request ID to all logs

Each request now gets a unique request-id assigned at the first
middleware. This makes it possible to trace a request through the
entire log stream, including downstream ERPNext API calls.
```

```
feat(tasks): ✨ add date range filtering to task list

Users can now filter tasks by `created_from` and `created_to`
query parameters. Both dates are inclusive.

- New `parseDateRange` helper in src/common/utils/date.ts
- Repository `findTasks` accepts optional `dateRange` filter
- Invalid date formats return 400 with a clear error message
```

```
fix(dashboard): 🐛 prevent division by zero when no tasks exist

When a client has zero tasks, the completion rate query returned
NaN because the denominator was zero. Now returns 0 instead.
```

**Strict rules agents must follow:**
- Never skip this format. Every commit must have a type, emoji, and a meaningful summary.
- Never use generic messages like "fix", "update", "wip", or "changes".
- Never add emojis in code or comments — emojis are **only** in commit messages.
- Reference the format above; do not invent new types or emojis.

### Database Migrations — CRITICAL (Agent Must Follow Strictly)

Migrations are the single most dangerous thing an agent can touch. A bad migration
corrupts the remote database and is hard to undo. Follow these rules without exception:

- **NEVER manually create a migration directory or `.sql` file.** All migrations MUST be
  generated by `prisma migrate dev` (via `pnpm db:migrate`). This is the ONLY allowed
  way to create a migration. No exceptions.

- **`prisma migrate dev` is interactive.** It may prompt for a migration name. If the
  terminal is non-interactive and the command hangs or errors, do NOT work around it
  by writing SQL files by hand. Tell the user to run `pnpm db:migrate` themselves.

- **Existing migration files are immutable.** Never edit a committed migration's SQL.
  Never delete a migration directory. Migrations are append-only history.

- **Never manipulate the `_prisma_migrations` table directly.** Do not insert, update,
  or delete rows in this table. It is managed exclusively by Prisma.

- **If `migrate dev` detects drift or fails**, do not attempt to fix it by hand.
  Report the issue to the user. Drift indicates `db push` was used or a migration was
  manually altered — both need human judgment to resolve.

- **Do not use `prisma db push` as a substitute for migrations.** `db push` skips
  migration history and will cause drift on every other environment.

- **Schema changes must go through a proper migration.** Edit `prisma/schema.prisma`,
  then run `pnpm db:migrate` to generate the migration. Then verify:
  ```
  pnpm prisma migrate diff --from-migrations prisma/migrations --to-schema prisma/schema.prisma --script
  ```
  must output `-- This is an empty migration.`

### Production Database — Agent Must Assume It Exists

A live production database is running and applying migrations to it can cause
outages or data loss. Every migration must be treated as a production change.

- **Production uses `migrate deploy`, not `migrate dev`.** `migrate deploy` applies
  pending migrations non-interactively. `migrate dev` is for local development only.

- **Verify production schema before proposing a migration.** If a migration does an
  `ALTER`, `RENAME`, or `DROP`, confirm the current state of the target column, type,
  or constraint in production first. Never assume production matches local.

- **Migrations must be safe against the production state.** If a migration could fail
  because production was modified outside migrations (e.g., `db push`), it must be
  made idempotent — succeed whether the change already exists or not.

- **Never suggest `migrate resolve` as a first response to a failed `migrate deploy`.**
  `migrate resolve --applied` marks a migration done without running its SQL. Always
  first investigate *why* it failed, fix the root cause, and re-run `migrate deploy`.
  Only use `migrate resolve` when the SQL was already manually applied and verified.

- **Never suggest dropping, resetting, or destroying the production database** under any
  circumstance. This applies to tables, columns, data, and the database itself.

- **Database object ownership matters in production.** Enums, tables, and indexes may
  be owned by different users. A migration that worked locally can fail in production
  with `must be owner of` errors. Check ownership before suggesting manual SQL.

- **After `migrate deploy` succeeds**, always verify with `migrate status` that the
  database is "up to date." If a migration was manually applied or resolved, verify
  the actual schema state with SQL queries — do not trust the tracking table alone.

## Architecture

### Directory Layout

```
src/
├── app.ts              # Express app factory (middleware, CORS, CSRF, routing, error handlers)
├── server.ts           # HTTP server bootstrap (startup, graceful shutdown, crash handlers)
├── routes.ts           # Central route aggregator — mounts all module routers
├── config/             # Environment validation (Zod), database init, constants, security/CSP
├── common/             # Cross-cutting concerns (see below)
├── modules/            # Domain feature modules (see below)
└── generated/          # Auto-generated Prisma client (gitignored)
```

### Common Layer (`src/common/`)

| Directory | Purpose |
|-----------|---------|
| `erpnext/` | ERPNext HTTP client, Redis-backed session manager, session service |
| `lib/` | Prisma singleton, Redis singleton, Pino logger, event bus, audit listener, OpenAPI registry, readiness flag, `registerOpenApi.ts` |
| `middleware/` | Auth (JWT verify), role authorization, company context, Zod validation, error handler/classifier/formatter pipeline, metrics, not-found |
| `openapi/` | Shared OpenAPI error response schema docs |
| `storage/` | Storage interface → local filesystem + S3 implementations, factory |
| `types/` | Express augmentation (`req.user`), Audit types, validated request types |
| `utils/` | `AppError` class hierarchy, JWT/password/encryption crypto, date helpers, error codes, Prisma error mapping |

### Modules (`src/modules/`)

Seven domain modules, each following the **Controller → Service → Repository → Prisma** pattern:

| Module | Purpose |
|--------|---------|
| `accounts/` | Ledger/accounting CRUD |
| `admin/` | Admin panel — user management, client management, user-client-company mappings |
| `auth/` | Login, register, refresh tokens, password reset, ERP session connect/disconnect |
| `dashboard/` | Dashboard analytics and summaries |
| `notifications/` | Push notifications via Firebase Cloud Messaging + in-app notification CRUD |
| `system/` | Health checks, readiness probes, Prometheus metrics, OpenAPI docs + Scalar UI |
| `tasks/` | Task CRUD, comments, file uploads, ERPNext webhook sync |

### Module File Pattern

Each module typically contains:

| File | Role |
|------|------|
| `[domain].controller.ts` | HTTP request handlers |
| `[domain].service.ts` | Business logic (no Prisma imports) |
| `[domain].repository.ts` | Data access layer (encapsulates all Prisma queries) |
| `[domain].schemas.ts` | Zod validation/request schemas |
| `[domain].routes.ts` | Express router |
| `[domain].openapi.ts` | OpenAPI route documentation |

Some modules include additional files for event-driven patterns:

| File | Role |
|------|------|
| `[domain].events.ts` | Domain event type definitions |
| `[domain].listener.ts` | Event listener (reacts to domain events) |
| `[domain].webhooks.ts` | Inbound webhook handler |
| `[domain].sync.ts` | External system synchronization |

### Event-Driven Architecture

- **Event Bus** (`src/common/lib/event-bus.ts`): In-memory pub/sub for domain events.
- **Domain Events**: Emitted by services after state changes (e.g., `auth.events.ts`, `task.events.ts`).
- **Listeners**: React to events across module boundaries (e.g., `notification.listener.ts` sends push
  notifications on task events; `audit.listener.ts` writes audit logs on auth/task events).
- **Register on startup**: Listeners are imported in `src/app.ts` to wire event handlers.

### Error Pipeline

Three-layer error handling in `src/common/middleware/`:

1. **Classifier** (`error-handler.ts`): Normalizes all thrown values into `AppError` instances
2. **Formatter** (`error-formatter.ts`): Serializes into unified `{ status, code, message, errors? }` envelope
3. **AppError hierarchy** (`src/common/utils/app-error.ts`): ValidationError, UnauthorizedError,
   NotFoundError, ConflictError, ForbiddenError, TooManyRequestsError, etc.

Controllers use `asyncHandler` wrapper from `validation.ts` to pipe async errors into this pipeline.

### Route Wiring (`src/routes.ts`)

Three tiers, registered in `src/app.ts`:

**Public** (no auth): `/`, auth endpoints, `/health`, `/ready`, `/metrics`, `/reference/*` (OpenAPI docs), `/webhooks/erpnext/tasks`

**Authenticated** (`requireAuth` middleware): Auth profile, accounts, dashboard, tasks, notifications

**Admin-only** (`requireAuth` + `requireAdmin`): Admin panel (users, clients, mappings)

### OpenAPI/API Docs

- Each module exports an OpenAPI route definition via `[domain].openapi.ts`
- Registry: `src/common/lib/openApi.ts` (singleton collecting all route docs)
- Registration: `src/common/lib/registerOpenApi.ts` (side-effect import that registers all modules)
- Generation: `pnpm openapi:generate` writes `openapi.json`
- UI: Scalar API Reference served at `GET /reference/*` in development
- Linting: Redocly via `pnpm openapi:lint`
- `openapi.json` is auto-generated and excluded from Biome (`biome.json`)

### Mobile (Flutter) Auth Flow

The frontend is a Flutter mobile client. The API is a **body-only** auth API:
refresh tokens are read **exclusively** from the JSON request body, never from
cookies or custom headers.

- `POST /auth/login` returns both `access_token` and `refresh_token` in the
  JSON body. The Flutter client must store `refresh_token` in
  `flutter_secure_storage` (iOS Keychain / Android Keystore-backed).
- `POST /auth/refresh` requires `refresh_token` in the JSON request body
  (`{"refresh_token": "..."}`). Returns a new `access_token` and a rotated
  `refresh_token` in the JSON body. Missing body → 400 validation error.
- `POST /auth/logout` reads `refresh_token` from the JSON request body
  (optional). Idempotent — always returns success even with an empty body.
- The previous HttpOnly cookie + `cookie-parser` middleware was removed in a
  refactor; do not reintroduce cookies, custom headers, or other transport
  channels for refresh tokens without a security review.

## Prisma Schema (10 models, 3 enums)

**Models**: User, Team, Client, Company, UserClientAccess, Task, TaskComment, AuditLog, RefreshToken, DeviceToken

**Enums**: `UserRole` (6 values), `TaskStatus` (5 values), `TaskCategory` (`general`, `private`)

Key relationships:
- User ↔ Client (many-to-many via UserClientAccess, scoped to Company)
- Task → Client, Task → Creator (User), Task → Assignee (User)
- TaskComment → Task, TaskComment → Sender (User), TaskComment → TaggedUser (User), TaskComment → Client
- User → RefreshToken, User → DeviceToken
- Client → Company (one-to-many)

All PKs are UUID with `@db.Uuid`.

## Testing

```
tests/
├── setup.ts          # Global per-file setup (Testcontainers, migrations for integration)
├── test-utils.ts     # TestContext (server lifecycle), token generation, DB/Redis cleanup
├── unit/             # Unit tests — mock repositories, no database
│   ├── common/       # Tests for middleware, utils, erpnext, event bus
│   └── modules/      # Per-module service/controller tests
└── integration/      # Integration tests — real PostgreSQL + Redis via Testcontainers
    └── modules/      # Per-module integration tests
```

- **Unit tests** (`pnpm test:unit`): Fast, parallel, no containers
- **Integration tests** (`pnpm test:integration`): Real DB, sequential, Testcontainers
- **Test utilities**: `tests/test-utils.ts` provides `TestContext`, `generateTestToken()`, `cleanTestState()`

## Infrastructure (Docker)

- **docker-compose.yml**: PostgreSQL 17 (`ledger_flow_db`) + Redis 7 (`ledger_flow_redis`)
- PostgreSQL: port 5432, user `postgres`, password `postgres`, DB `ledger_flow_dev`
- Redis: port 6379, append-only persistence
- Test DB: `ledger_flow_test` (created by init script `scripts/init-test-db.sql`)
