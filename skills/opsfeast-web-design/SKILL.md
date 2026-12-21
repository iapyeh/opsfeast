---
name: opsfeast-web-design
description: Design, implement or review OpsFeast Web pages using GOV.UK information hierarchy and W2UI 2.0 for interactive data. Use for navigation, settings, operational forms, data grids and responsive layout. Excludes host operations and general website branding.
metadata:
  version: "0.1.3"
---

# OpsFeast Web design

Start with the [product identity](../../docs/vision.md#make-the-users-workspace-the-protagonist)
and the relevant feature contract. Preserve the owner's identity, locale,
navigation and installation theme. Adapt the reading principles of GOV.UK
without copying its branding, typeface, header or government-specific wording.
Keep existing OpsFeast semantics and authorization boundaries.

## Decide the reading order

- Write the operator's question, the facts needed for the decision and the
  available action. Group by task and scope. Order the groups as a single
  vertical sequence in both the DOM and the visual layout.
- Use one clear h1 and descriptive h2 sections. Put the explanation next to
  its subject. Use more space between groups than between a label and its
  value. Prefer rules and alignment to nested cards, decorative labels or
  repeated banners. Reserve colour for a meaningful distinction and provide
  text for status.
- Place parallel values in columns only when comparing the same attributes.
  For settings, use a list of destinations with a short scope or effect and
  a clear action per row. Keep planned, guidance-only and read-only states
  explicit. Keep errors next to the failed action.
- Preserve one persistent default Profile indicator in the sidebar or compact
  header. Identify different owners, historical scope, execution reviews and
  destructive confirmations explicitly. Never select an implicit alternate
  Profile when the default is absent.
- Keep operational effects explicit. Opening a page must not start host work,
  contact an update source or grant access. Keep secrets out of logs, previews
  and screenshots. Maintain escaping for all dynamic text, URLs and attributes.

## Keep links relevant to the task

- Before adding a link, identify the next step it enables in the current
  state. Omit unrelated shortcuts already available through the sidebar or
  Settings. Keep breadcrumbs, return paths and dedicated destination lists
  such as the workspace overview and Settings home.
- Show setup or recovery links beside the condition that requires them.
  For example, offer **Manage Profiles** beside a missing Profile warning
  in the host picker. Remove the link and its wrapper once a Profile is
  available. Keep the management entry in Settings.
- Keep guidance needed to complete the task, such as the parameter guide
  for a Recipe, sign-in after an authorization error or a link to inspect
  a failed result. Preserve the relevant Profile, record and return path.
- Give each destination one link per row or card. When the title and an
  explicit action open the same record, keep the action and render the title
  as text. Include the record name in the accessible label of repeated
  actions such as **View details** and **View history**.
- Review the rendered links and keyboard order in normal, empty and error
  states, including narrow screens and collapsed navigation. Check that
  users can still reach the next step. For conditional links, test both
  their absence during normal use and their presence when needed.

## Choose a presentation

Use [GOV.UK layout](https://design-system.service.gov.uk/styles/layout/),
[summary lists](https://design-system.service.gov.uk/components/summary-list/)
and [tables](https://design-system.service.gov.uk/components/table/) as references.
Prefer semantic HTML for navigation, short lists, normal forms and small
comparisons. Label fields visibly and associate hints and errors with inputs.

Use the bundled W2UI 2.0 Grid when repeated records need sorting, filtering,
selection or expandable children. Inspect [the grid loader](../../web/assets/profiling.mjs)
and [activity results](../../web/assets/workspace.mjs) first. Reuse loadWidgets
and createActivityResultsGrid where applicable. Check route-specific CSP in
[the Web app](../../opsfeast/web/app.py). Keep styles scoped, IDs stable and
unique, and destroy replaced widgets. Turn off unused chrome. Preserve sorting,
filter scope, selection and explicit confirmation boundaries. Provide usable
empty, loading, error and keyboard states. Verify the actual widget and any
fallback. Never add a grid merely for visual consistency.

## Required form layout

Use the [host editor](../../web/assets/host-manager.mjs) as the reference.
Follow the GOV.UK [text input](https://design-system.service.gov.uk/components/text-input/)
and [fieldset](https://design-system.service.gov.uk/components/fieldset/) guidance.

- Put visible labels above text, number, file, select and multiline controls.
  Use an explicit block or grid layout so available space cannot move labels
  beside their controls. Keep checkboxes and radio buttons beside their text.
- Align controls to a common left edge within each group. Set width by expected
  content. Use short fields for ports and counts, medium fields for usernames
  and longer fields for paths and descriptions. Cap widths at the available
  space. Let independent filters share a row only with aligned labels and a
  narrow-screen stacking rule.
- Group related inputs with fieldset and legend. Keep hints and validation
  beside their field and connect them with aria-describedby where applicable.
  Use readable text for fixed values such as an existing Host ID. Retain a
  read-only control when users need to copy or select the entire value.
  Keep immutable identity in the loaded record. Avoid field names that mask
  native form properties such as id or submit.
- Place Save and Cancel together at the end of the edit task. Keep deletion
  separate with its own scope and confirmation. Keep local actions such as
  adding a group beside the relevant field.
- Group mutually exclusive choices in one radio group. Show only the selected
  option's controls and guidance. Keep independent actions outside that group.
- In an existing-record editor, compare the draft with the saved values.
  Show Close alone when unchanged, including after reverting edits. Offer
  Save changes and Cancel only for pending changes. Guard implicit submission
  too. Report independent writes beside their controls and preserve any
  unrelated draft. Test both states as in the
  [host account editor](../../docs/web-hosts.md#account-declarations-030).
- Keep comparable records in tables and preserve W2UI behavior. Never use
  a table to position form controls.
- Verify create and edit states at desktop and narrow widths. Measure the
  controls' left edges, confirm each label stays above its field and check
  wrapping, long values, validation, keyboard order and submitted scope.
  Check callers of shared styles, including notes, uploads and dialogs.

## Worked example and checks

[Settings home](../../docs/web-settings.md) groups installation destinations,
Profile-owned destinations and version comparison in that order. Read
[settings-hub.mjs](../../web/assets/settings-hub.mjs) for catalog routing and
[updates.mjs](../../web/assets/updates.mjs) for the two-product table.
The version check is user initiated. Keep its result next to its product.
Use the shared theme variables in [workbench.css](../../web/assets/workbench.css)
and scope page-specific changes to the page being reviewed.

Test the common path and missing data, stale scope, long values and blocked
actions. Run the relevant Node tests under tests/ and check the actual page
at desktop and narrow widths, with collapsed navigation and keyboard focus.
Ensure each action remains attached to its subject when wrapped. Use synthetic
fixtures for screenshots. For Chrome automation keep HOME unchanged and use
an isolated browser profile. Explain what was verified and what remains untested.

*Last modified: 2026-12-21 15:48:59*
