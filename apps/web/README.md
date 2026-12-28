# DataPulse web

Next.js (App Router), React Query and a typed API client. Run it with `make dev-up` from the repository root.

## Where things go

```
app/                      routes: page state and layout, using feature hooks
features/<area>/
  service.ts              one function per endpoint; the only place that calls the API
  hooks.ts                React Query: reading, caching, refreshing after a change
  components/             components of that area
components/ui, shell      shared UI and the app frame
lib/api/paths.ts          apiPaths: every API path
lib/api/query-keys.ts     queryKeys: every React Query key
lib/api/schema.d.ts       generated from the API by `pnpm gen:api`; do not edit
lib/                      helpers without data access (formatting, roles, realtime socket)
```

A request flows one way: component, hook, service, API. A component may call a service directly when nothing needs caching or refreshing.

## Adding an endpoint

1. Run `pnpm gen:api`, then add the path to `apiPaths`. A path the API does not have fails `pnpm typecheck`.
2. Add a function to the area's `service.ts`. It returns the raw `{ data, error, response }`.
3. Add a hook with a key from `queryKeys`. After a change, the hook refreshes what it affects.
4. Use the hook in the component. Messages, confirm dialogs and navigation stay there.

`pnpm lint` rejects API calls outside services and API paths outside `lib/api`.

Requests do not throw on HTTP errors. Use `unwrap` when the screen should show an error state, and `problemDetail` for the API's own message.

## Checks

`pnpm typecheck`, `pnpm lint`, `pnpm test`, `pnpm e2e`. `make ci` runs everything.
