# apps/integrations_stub

## What this module does

Shows two disabled, clearly-labeled "به‌زودی" (Coming Soon) integration
cards — NexaCall and RayanaCRM — in the panel, each with a short Persian
explanation of what activating it would do.

## Why it exists

This is an explicit product-direction decision, not a missing feature: the
demo should show the platform's extensibility story (recommended actions
could flow into a customer's existing sales tools) without reading as
"pitching our other products" or pretending an integration exists that
doesn't. A visible-but-honest placeholder does both.

## How it works technically

A static list (`apps/integrations_stub/views.py:INTEGRATIONS`) served over
one read-only endpoint. Deliberately no database model — there is no
per-organization state to persist because there is no real integration
behind it yet; adding one later means adding fields to represent
enable/disable/credentials state, not migrating away from a stub model.

## Why this choice and not alternatives

A tempting alternative would be a `IntegrationConfig` model with an
`enabled` boolean, so the UI "looks more real." That was deliberately
avoided: it would imply a toggle does something, and demoing a toggle that
silently does nothing is worse for trust than an honestly disabled button.

## Known limitations and v2

Building either real integration (NexaCall / RayanaCRM APIs, credential
storage, the actual "push recommended action as a task" flow) is out of
scope for this build by explicit product direction, not a technical gap.
