# Code signing policy

**Current status:** the Windows setup is not code-signed yet. Signing through the
[SignPath Foundation](https://signpath.org/) is prepared and will be requested again later.

Once signing is available, the Windows setup of TuxoTacho (`TuxoTacho-<version>-setup.exe`) and the
program starter `TuxoTacho.exe` inside it will be signed. They are built automatically from this repository's
source code (`packaging/build-windows.sh`, workflow `.github/workflows/windows.yml` on the
GitHub mirror). Every signing request is approved manually for each release.

## Team roles

- Committers and reviewers: [Christian Rumpf](https://github.com/holzdieb)
- Approvers: [Christian Rumpf](https://github.com/holzdieb)

## Privacy policy

This program will not transfer any information to other networked systems unless specifically
requested by the user or the person installing or operating it, with these exceptions:

- At start it asks github.com (api.github.com) whether a new version exists. This can be switched off in the
  settings ("Beim Start nach einer neuen Version suchen (GitHub)"). Only the usual data of a
  web request is sent.
- When the map tab is opened, map tiles for the displayed area are loaded from
  tile.openstreetmap.org.

Driver card and tachograph data stay on the computer.
