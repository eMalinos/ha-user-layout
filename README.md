# User Layout

A Home Assistant integration that lets an admin set **another user's** default
dashboard and sidebar (item order and hidden items).

Home Assistant only lets each user change these for themselves, in their own
profile. User Layout writes the same per-user frontend data that the profile
page writes, so the frontend uses it natively: no frontend patches, and a change
shows up in the user's open browsers right away.

## Installation

1. HACS → ⋮ → **Custom repositories** → add `https://github.com/eMalinos/ha-user-layout`
   with the type **Integration**.
2. Install **User Layout** and restart Home Assistant.
3. **Settings → Devices & services → Add integration → User Layout.**

## Options dialog

**Settings → Devices & services → User Layout → Configure**: pick a user, then
set their default dashboard, hidden sidebar items and sidebar order. Nothing is
stored in the integration itself; the dialog reads and writes the user's data.

## Services

Both services are admin only. Find a user's ID under **Settings → People →
Users** (enable advanced mode in your profile to see it).

### `user_layout.set`

Fields that are left out stay unchanged; other data of the user is kept.

| Field | Description |
| --- | --- |
| `user_id` | Required. The user to change. |
| `default_panel` | URL path of the dashboard or panel to open by default, e.g. `dashboard-tablet`. Empty or `null` removes the choice and the system default applies. |
| `panel_order` | URL paths of sidebar items from the top. Items not listed follow. |
| `hidden_panels` | URL paths of sidebar items to hide. |

```yaml
action: user_layout.set
data:
  user_id: 9a1f0c2d4b8e4f6a8c3d2e1f0a9b8c7d
  default_panel: dashboard-tablet
  panel_order: [dashboard-tablet, energy]
  hidden_panels: [logbook, history, map]
```

### `user_layout.get`

Returns the user's layout. Missing values come back as `null` / `[]`.

```yaml
action: user_layout.get
data:
  user_id: 9a1f0c2d4b8e4f6a8c3d2e1f0a9b8c7d
response_variable: layout
```

```yaml
default_panel: dashboard-tablet
panel_order: [dashboard-tablet, energy]
hidden_panels: [logbook, history, map]
```

## Limitations

- This is a UI layout, not a permission. A hidden item is still reachable by
  its URL; use dashboard visibility and admin-only panels for access control.
- The frontend always shows the user's default dashboard in the sidebar, even
  when it is listed in `hidden_panels`. Panels that are hidden by default
  appear only when listed in `panel_order`.
- It uses Home Assistant's internal `frontend.storage` API. If a future Home
  Assistant release changes it, the services and the dialog fail with an error;
  they do not break anything else.

## Development

```sh
uv venv --python 3.14 .venv
uv pip install --python .venv/bin/python -r requirements_test.txt
.venv/bin/ruff check . && .venv/bin/pytest
```

## License

MIT
