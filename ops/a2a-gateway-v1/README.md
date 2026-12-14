# A2A Gateway release procedure

The candidate source is pinned to 4a6eb52b113bc7054564ab4d194b80f0c2a62019, with SHA-256 for all six staged files. The production preimage is restricted to the verified installed A2A discovery adapter and card. The installer will not overwrite a changed service. Staged tests run as the existing non-root A2A user and read the actual public page index under that identity. By default the installer only preflights. Explicit `--apply` backs up the old files, installs four files atomically, restarts only the existing A2A service, checks old and new HTTP contracts, and rolls back if acceptance fails. No new service, page index change, beacon change, MCP change, account or guest operation. The pending capability directory update is independent and is not included here.

The candidate is not live until an actual production receipt and public HTTPS checks confirm it.
