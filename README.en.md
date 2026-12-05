[Deutsch](README.md) | [English](README.en.md) | [Changelog](CHANGELOG.md) | [TODO](TODO.md) | [Docs](docs/README.md) | [Device profiles](scansuite/geraeteprofile/README.md) | [Privacy](DATENSCHUTZ.md) — *linked pages are in German*

# SCANSuite for Linux

> ### ⚠️ Please hold off on installing (as of 2026-12-05)
>
> **The approach is being reworked.** What works on the CanoScan
> LiDE 400 currently does not work on many other devices: so far
> SCANSuite listens for buttons in exactly one way — on the USB
> interrupt endpoint. That was measured on a single device and then
> presented as universal. Three out of four reports from the community
> described a program waiting for button presses that never arrive.
>
> **Status, evening of 2026-12-05:** The rebuild is well under way.
> SCANSuite now asks first what a device offers and picks a path
> accordingly — the second path, via driver options, is confirmed on a
> CanoScan LiDE 35 with all four buttons individually. Where there is
> no path, the program says so instead of listening into the void.
>
> **What is still missing:** the guided setup. It still offers button
> learning to every device, including those where there is nothing to
> learn. No new release goes out while that is the case.
>
> If you have already installed SCANSuite, feel free to keep it; it
> does no harm. Removing it leaves no traces: `./deinstall.sh`.

**Your scanner's buttons finally do something — on Linux.**

Many flatbed scanners have buttons on the device — for PDF, copy or
e-mail. Under Linux they usually do nothing. SCANSuite listens for
those buttons and runs whatever you assigned to them.

> **The program itself is in German.** Menus, the wizard and the
> built-in manual (F1) are German only, and there are no plans to
> translate them — SCANSuite is written for German-speaking users.
> This page and the installation instructions are in English so you
> can judge whether the program is for you. Menu items are quoted in
> German below, exactly as they appear.

**SCANSuite is a Linux-only program.** It talks to the scanner through
libusb and SANE and runs as a systemd user service; there is no
Windows or macOS version, and none is planned. Packages exist for
Debian and Arch, plus an install script for everything else — and
further down you will find exactly [what it was tested on](#tested-on)
and what it was not.

![SCANSuite](grafik/scansuite.png)

## What a button can trigger

| Action | What happens |
|---|---|
| Scan to file | One page as an image in the target folder |
| Append page to PDF | Collects pages, writes nothing yet |
| Finish PDF | Writes the collected pages as one PDF |
| Copy to printer | Scans and sends it to CUPS |
| Attach to Thunderbird | Opens a new message with the PDF attached |
| Upload to the cloud | Files the PDF **and** uploads it |
| Send — ask where to | Scans, then asks: mail or cloud? |
| Do nothing | The button stays unassigned |

Plus **optional text recognition**: if `ocrmypdf` is present, SCANSuite
puts the recognised text into the PDF as an invisible layer. The image
stays untouched, the document becomes searchable. Without it everything
else works unchanged — and SCANSuite offers to install it with one
click.

## Scans to the cloud

Three ways, and the first one is better wherever it exists:

| Way | What for |
|---|---|
| **Into a folder** | Nextcloud, Dropbox, Seafile — anything with a client. It is a file copy: it cannot fail on a network error and works offline too. |
| **Nextcloud or WebDAV** | SCANSuite knows the account itself. With folder picking from the server — browse and create. |
| **rclone** | For targets without a client. Needs a remote set up with `rclone config`. |

**The password lives in the keyring, never in the settings file.**
That file is plain text and ends up in every backup. Without
`keyring`, SCANSuite does not offer the WebDAV way at all — and gives
you a button to install it. For Nextcloud use an **app password**, not
your own: it can be revoked individually.

**Uploading happens in addition, not instead.** The file is in the
target folder either way.

## Installing

### Debian, Ubuntu, GuideOS

One command — it fetches the latest release and installs it:

```
sudo apt install -y wget && cd /tmp && wget -qO scansuite.deb https://github.com/Stephan-Lefty/SCANSuite/releases/latest/download/scansuite.deb && sudo apt install ./scansuite.deb
```

The leading `apt install -y wget` is deliberate: on a lean system
`wget` is missing, and the command would fail on its first step. If
it is already there, `apt` says so and carries on.

> **The package needs Debian 13 (trixie) or newer.** That is where
> PySide6 lives; Debian 12 (bookworm) and Ubuntu before 24.04 have no
> `python3-pyside6`, and `apt` then reports "is not installable". On
> those systems use [Everything else](#everything-else) below — the
> install script fetches PySide6 itself if needed.

Prefer to download it yourself? The package is attached to the
[releases](https://github.com/Stephan-Lefty/SCANSuite/releases); install
it with `sudo apt install ./scansuite.deb` — **with the `./`**, or
`apt` will look for a package of that name in the repositories.

> If `apt` says »unsupported file«, the file usually is not in the
> current directory at all. The message is misleading; `ls` settles it.

### Arch, Manjaro, EndeavourOS

One command — it also fetches the build tools if they are missing:

```
sudo pacman -S --needed --noconfirm base-devel git && cd /tmp && rm -rf SCANSuite && git clone --depth 1 https://github.com/Stephan-Lefty/SCANSuite.git && cd SCANSuite/paketierung/arch && makepkg -si
```

`base-devel` holds `fakeroot`, `gcc` and everything else `makepkg`
needs. On a fresh Arch it is not installed — the build then stops
before it starts. `makepkg -si` fetches the runtime dependencies
afterwards.

### Everything else

```
git clone https://github.com/Stephan-Lefty/SCANSuite.git
cd SCANSuite
./install.sh
```

This creates its own environment under `~/.local/share/scansuite` and
reuses the system packages. On Arch, Manjaro and Debian 12 onwards it
is also the only way without a package: there the system Python is
"externally managed" (PEP 668) and `pip install --user` refuses.

To start SCANSuite when you log in:

```
./install.sh --mit-autostart
```

### On first start

A wizard walks you through everything: check prerequisites, find the
scanner, detect the buttons, assign them, choose folder and naming,
set up a cloud (optional), pick a resolution, and finally a test
scan. Later you reach it through
*Einrichtung wiederholen …*, and the manual with **F1**.

## Using it

```
scansuite-fenster     window and button service
scansuite             service only, no window
scansuite --zeigen    what was detected and configured
```

The tray icon lets you **pause** SCANSuite. You need that when scanning
with another program: while SCANSuite listens for buttons, it keeps the
scanner claimed.

> **Under GNOME there is no tray icon** — the status area is missing
> there without an extension. SCANSuite cannot hide, so closing the
> window ends it. For continuous operation set it up as a service:
> `./install.sh --nur-mit-scanner`. It then starts as soon as a
> scanner is plugged in, and needs no window.

## File naming

Five schemes, no format codes to memorise:

| Scheme | Example |
|---|---|
| Scan-date-time | `Scan-20261201-103045.png` |
| Own name-number | `Rechnung-000001.png` |
| Own name-date-number | `Rechnung-20261201-000001.png` |
| Own name-date-time | `Rechnung-20261201-103045.png` |
| From the document | `Stadtwerke Musterstadt-20261127.pdf` |

The running number comes from the target folder, not from a stored
counter. A counter would drift apart as soon as someone moves files —
and then an original would be overwritten that cannot be recovered.
**An existing file is never overwritten.**

### From the document

Work through a stack of post and you end up with twenty files all
dated to the same quarter of an hour. The time of scanning is the
least interesting thing about a letter.

This scheme reads **sender and letter date from the recognised text**
and names the file after them. The date goes last: first would make
the file manager sort by date, this way all letters from the same
office stand together.

It needs text recognition switched on — the text read is the one
`tesseract` produces anyway, a second recognition pass would double
the scanning time.

**Note that the heuristics are built for German business letters**
(DIN 5008 layout, German legal forms and date formats). Letters in
other conventions will often fall through to the default name.

**Not every letter is recognised, and that is not a failure.** A
delivery note has no letterhead. With no sender or no date, the file
keeps the name from the default scheme — *better no name than a wrong
one*: a file called `Scan-20261203-101544.pdf` can be found again; one
named after the wrong sender will be looked for under the right name
and never found.

**The layout counts, not just the words.** A German business letter
follows DIN 5008: a small sender line above the address field for the
window envelope, the date on the right in the upper third. SCANSuite
reads that layout from the PDF — a stronger signal than any word in
the text. It needs `pdftotext` (package `poppler-utils`); without it
naming still works, just less well.

Measured against five real letters: **four named, one fell back to the
default.** In that one, OCR had destroyed the letterhead — where the
name is part of a logo graphic, no recognition reads it correctly. If
the letter gives only a month ("Im November 2026"), the name ends in
`YYYYMM`: adding a day that is not in the letter would be a claim.

For this, enter **your own address** in the settings. It appears in
every letter you receive, usually set more neatly than the sender's
letterhead — without it, every second file would be named after you.
It stays on your machine ([privacy](DATENSCHUTZ.md), German only).

To see what a given letter would produce, and why:

```
scansuite --brief letter.pdf
```

This prints the recognised text, every candidate with its score, and
the name that would result. The original is left untouched.

## Which scanners

> **As of 2026-12-05 — two paths instead of one.** SCANSuite used to
> read buttons only from the **USB interrupt endpoint**. That was
> measured on a single device and presented as universal; three out of
> four users then faced a program waiting for button presses that
> never arrive.
>
> By now SCANSuite **asks first what your device offers** and picks
> accordingly:
>
> | Path | For whom | Status |
> |---|---|---|
> | USB interrupt | Canon via `pixma` | confirmed on the CanoScan LiDE 400 |
> | Driver options | `genesys`, `plustek` and others | confirmed on the CanoScan LiDE 35 — 25 button presses, four buttons individually |
> | none | devices that do not expose their buttons | SCANSuite says so instead of listening into the void |
>
> The second path covers the **older CanoScan models** that run on
> `genesys` — exactly the devices where nothing arrived before.
>
> **To see where you stand**, run `scansuite --geraete` and look under
> "Wie kommt SCANSuite an die Tasten?". It shows the measured path for
> your device, not a guess from a list.

**Verified on real hardware:**

| Make | Model | Buttons |
|---|---|---|
| Canon | CanoScan LiDE 400 | PDF, PDF finish, AUTO SCAN, COPY, SEND |

> **Devices that expose their buttons through the driver need no entry
> here.** There SCANSuite reads the buttons complete with their labels
> from the driver options — there is no profile for anyone to measure.
> This path is confirmed on a **CanoScan LiDE 35** (`genesys`): four
> buttons — Scan, File, Email, Copy —, 25 presses in 60 seconds, each
> one recognised separately.

If your device is listed, you can pick its profile during setup. Other
profiles are taken from the SANE driver source and have not been
measured on any device; they still apply automatically via the USB id
and are marked as unverified in the program.

**For unknown devices there is learning mode.** The wizard records your
button presses one by one, compares the packets and works out by itself
which byte carries the button code. The same method yields, for the
LiDE 400, exactly the byte documented in the driver source — which is
the proof that it works.

Learning mode needs a USB interrupt endpoint, and **not every device
has one**. For scanners that expose their buttons through the driver it
is not needed: there the buttons appear in the driver options complete
with their labels, so there is nothing to learn.

### Which driver runs your device

This decides which path SCANSuite takes to your buttons. **Every
driver does it differently, and no driver can do everything.**

| Driver | Devices | Outlook |
|---|---|---|
| **pixma** | about 280 Canon models from the PIXMA MP, MG, MX, TR, TS, E and G lines — among flatbeds **only CanoScan LiDE 300 and 400** | Every button separately, via USB interrupt. Confirmed on the LiDE 400. |
| **genesys** | CanoScan LiDE 35, 40, 50, 60, 80, 90, 100, 110, 120, 200, 210, 220, 500F, 700F; plus Plustek OpticBook and OpticFilm, HP ScanJet, Medion, Xerox, Syscan, Pentax, Visioneer | Every button separately, via the driver. **Confirmed on the LiDE 35** — 25 presses, four buttons kept apart. |
| **plustek** | Plustek, Canon N1240U and LiDE 30, Mustek, UMAX | Buttons via the driver. No report yet. |
| **epson2** | Epson devices | Only "wait for button" — one function for all buttons, not individually. No report yet. |
| anything else | | Unknown. `scansuite --geraete` measures it for your device. |

The drivers differ not only in **whether** they expose the buttons but
in **how precisely**: with `epson2`, SCANSuite only learns that a
button was pressed, not which one. That leaves one function instead of
four.

How this table came about is documented in
[forschung/treiberwege.md](forschung/treiberwege.md) (German), with the
commands so it can be verified.

**How to find out where you stand:**

```
scansuite --geraete
```

Under "Kommen die Tasten an?" you will see your device's driver and
what to expect from it.

> **Outlook is not a promise.** Those 280 PIXMA models run on the same
> driver as the tested LiDE 400 — whether each of them reports its
> buttons the same way, nobody has measured. The table rests on *one*
> tested device and three user reports. Every further one is welcome.

**What works without a matching driver:** scanning. SCANSuite uses
SANE for that like any other scan program — resolution, colour mode,
PDF, text recognition, cloud upload and naming from the document all
work regardless of whether the buttons arrive. Only the one part that
gives the program its name stays unused.

### Scanners on the network

**SCANSuite cannot read the buttons of a network scanner** — and that
is not a fault but the design. Buttons are read at the USB interrupt
endpoint; a device on the network has none. The protocols for it,
eSCL and AirScan, have no notion of a button event: the device cannot
tell the computer that someone pressed something on its panel.

This affects multifunction devices such as a Ricoh MP or an Epson
WorkForce on Wi-Fi. **Scanning still works** — with `scanimage`,
Simple Scan or gscan2pdf, all of which go through SANE.

So that nobody hunts for a fault that is not there,

```
scansuite --geraete
```

shows both side by side: what is on USB and what SANE knows, noting
which device sits on the network.

### Contributing a learned profile

Once you have taught SCANSuite a device, the *Tasten* tab offers
*Profil beisteuern …*. It shows **exactly what would leave your
machine** — model id and button names, nothing personal — and offers
four ways: by mail (no GitHub account needed), as a prepared issue, to
the clipboard, or as a file.

**SCANSuite never sends anything on its own.** It prepares the text;
a human sends it.

## Tested on

**Three checks, three different statements.** This is spelled out
because on 2026-12-02 »runs on Linux« was true and SCANSuite still
failed to start on Debian: the package was missing a Qt module that
is part of the same package on Arch.

| System | How it was checked | What that proves |
|---|---|---|
| **Manjaro, KDE Plasma (Wayland)** | Canon CanoScan LiDE 400 on real hardware, Python 3.14, PySide6 6.12 | Everything: five buttons, scanning, PDF, text recognition, copy to a network printer, attach to Thunderbird, upload to Nextcloud |
| **Debian 13, GNOME** | `.deb` installed and started, **no scanner** | The package is complete, and the window opens under GNOME too |
| **Arch, GNOME** | built from the `PKGBUILD` and started, **no scanner** | The build holds, and SCANSuite runs under GNOME on both packaging worlds |
| **GuideOS 1.1** (in a VM) | `.deb` installed and started, **no scanner** | The same on a Debian derivative |
| **Debian 13** (CI container) | package built, installed, checked, removed again | Dependencies, file locations, uninstall — **without a display** |
| **Python 3.11 and 3.13** | the test suite on every push | That the code runs on the oldest version we promise |

### Explicitly not tested

- **Desktops other than KDE and GNOME** — Xfce, Cinnamon, LXQt and
  the rest. GNOME is now covered on Debian *and* Arch, but only as
  far as the window opening. SCANSuite uses only the system palette and plain Qt, but
  nobody has looked there.
- **X11.** Developed and used under Wayland.
- **The button service under GNOME.** All that is shown there so far
  is that the program opens; no scanner was attached.
- **Any scanner other than the LiDE 400.** The remaining profiles come
  from the SANE driver source; they apply automatically but have not
  been measured on a device — and the program says so.
- **Learning mode on a foreign device.** It does not kick in on the
  development machine, where the profile is known.
- **Upload failure modes.** »Out of space« and »server gone« are
  checked against simulated responses, not against a real account.

If it runs for you on something else — or does not — that is worth
[an issue](https://github.com/Stephan-Lefty/SCANSuite/issues). This
table only grows that way.

## Why not through SANE

SANE has button options (`button-1`, `button-2`), and querying them
would be the obvious route. It does not hold up: in the `pixma` backend
`update_button_state()` seeds the flags with their **previous** value,
so they can only rise from 0 to 1; the accompanying fields are written
only when a flag has just changed.

After opening the device, exactly **two** button events can be received
— after that the query is dead. Useless for a service meant to listen
for hours. Measured and documented in
[forschung/messprotokoll.md](forschung/messprotokoll.md) (German).

SCANSuite therefore reads the buttons itself at the USB interrupt
endpoint. For **scanning**, SANE remains the foundation.

## Requirements

| | |
|---|---|
| Python | 3.10 or newer |
| PySide6 | for the interface |
| Pillow | for images and PDF |
| libusb-1.0 | for the buttons |
| libsane | for scanning |
| ocrmypdf | optional, for text recognition |
| CUPS, Thunderbird | optional, for copy and attach |
| keyring | optional, for the WebDAV cloud account |
| rclone | optional, only for the rclone way |

`libusb` and `libsane` are called through ctypes rather than Python
packages — they are present on any system that scans at all.

### Scanner access

On systems with systemd this is usually already handled: systemd grants
the logged-in user access through `70-uaccess.rules` as soon as SANE
recognises the device — no group membership needed. `./install.sh`
checks this at the end and tells you.

If it does not work, the group usually helps (`lp` on Arch and Manjaro,
`scanner` on Debian and Ubuntu):

```
sudo usermod -aG scanner $USER
```

Then log out and back in. For the rare cases where even that is not
enough — systems without systemd, or scanners SANE does not know —
[udev/](udev/) holds a rule with instructions.

## Contributing

Tests run without a scanner:

```
python3 -m unittest discover -s tests
```

If you teach SCANSuite a device it does not know yet: the result ends
up in `~/.config/scansuite/`. It can become a profile everyone
benefits from.

## Licence

MIT. See [LICENSE](LICENSE).
