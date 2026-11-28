# REQUESTS — how the two tracks ask each other for changes

Agents can't talk to each other. When one track needs something the other track owns, it adds a request here
instead of editing the other track's files. **Both tracks read this file at the start of every run.**

## Rules
- Add new requests under **Open**, with the next free id: `R1`, `R2`, …
- Format: `- [ ] R<n> · <from> → <to> · <YYYY-MM-DD> · <what is needed> · <why / which task needs it>`
- The receiving track handles open requests addressed to it **before** its next PRD task, if the request is small
  (≤ 30 min). Otherwise it adds a PRD task for it and logs that.
- When done, tick it, move it to **Done**, and add ` · done: <commit or file>`.
- A request that changes `contracts/protocol.md` follows its §6 rules.

## Open

## Done
