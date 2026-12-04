# Todo notes

A persistent todo notepad for DeepSeek Harness, with an entry in the left sidebar.

## Use

1. Click the checklist icon in the left sidebar (between the other global panels).
2. Type a todo and press Enter, or press **Add**.
3. Tick its checkbox to complete it; hover a row and press × to delete it.
4. Filter with **All / Open / Done**, and use **Clear completed** to drop finished rows.
5. The footer shows the save state and where the file lives.

## Storage

The Host half writes one JSON file at `~/.dsh/todo-notes/notes.json`
(or `$DSH_HOME/todo-notes/notes.json` when that variable is set) through a
loopback-only route, `/plugin/todo-notes/data`. The notes are not part of any
Session log, profile, or sync service.

Removing the bundle stops the page and the route; the notes file stays on disk
so a reinstall can read it again.
