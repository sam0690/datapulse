# ADR 0001: Frontend design deal

Status: accepted · 2026-12-22

Dealt with the `design-taste-frontend` skill for a software product (data pipeline monitoring):

- Palette `white-link-blue`: ground `#fff`, surface `#f4f4f4`, ink `#111`, one accent `#1a4be0` for primary button, links and focus.
- Type `instrument`: Instrument Sans + DM Mono (mono for keys, errors, logs). Headlines 500, tracking -3.6%. Replaced the first deal, `chivo`, at the owner's request.
- Radius `sharp` (4/6/8), chosen for developer and data tools.
- Light grade only for now. A dark grade is allowed for software; add it only if the team asks.
- Status colours (`--sev1..4`, `--ok`) show state only: severity, health. No other use of colour.

Deliberate deviations from the skill, because this is a dense internal app, not a marketing site:

- Tables and toolbars use 14px data text and 36px (`size="sm"`) controls on desktop. Running text stays 16px. Touch targets stay 44px.
- No hero, scenes, shader effects or photographs inside the app. The login page shows the real product (the Similar incidents panel) instead.
- The skill's page gate (`gate.mjs`) targets marketing pages and is not run against the app. Its tokens, nav rules, forms recipe and accessibility rules are followed.
- Header: fixed, opaque, 1px hairline, no blur or shadow; one list in `lib/nav.ts` drives header, mobile sheet and command palette.

## Amendment 2026-12-25: dashboard look

The dashboard alone uses a grey ground, white cards, 8/10/14 px radius, darker ink and a second chart colour (`--resolved`), at the owner's request. All of it is scoped to `.dash` in `globals.css`. Other pages keep the deal above.
