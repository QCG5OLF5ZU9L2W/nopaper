# Johm Kalender

[Deutsch](README.md) | **English**

This is a translation. The German `README.md` is the authoritative version.

Extension of the mail workstation `nopaper-mail` for medical practices: it recognises appointment
requests in incoming mail, proposes free slots from a Nextcloud calendar, holds them when the offer is
sent and books them after the patient confirms. Everything runs locally with a language model through
Ollama.

**Status:** being trialled at a reference installation. Almost everything is checked with offline
tests only. What John does in a practice, described for people: [`USE-CASES.en.md`](USE-CASES.en.md).
Decisions and open points are in [`AGENTS.md`](AGENTS.md), changes in [`CHANGELOG.md`](CHANGELOG.md)
(both in German).

**Not a medical device.** The medical assistant checks every draft and every offer before it goes out.

## Requirements

- The mail workstation `nopaper-mail` in the version whose checksums are listed in
  `quelle/original.sha256`. It is **not** part of this repository.
- A Nextcloud calendar with schedule entries whose title means "free" (e.g. `Termin:`), and a
  Nextcloud user with write access to it.
- Ollama with the model from the configuration.

## Install and update

Installation always comes from a git working copy of `main` (J40), never from a script passed around
and never from a branch. Changes only arrive through a merged pull request into `main`.

Everything runs as root because the clone lives under `/root/johm`. So start with `sudo -i`.

Once, on the server of the mail workstation:

```
sudo -i
git clone https://github.com/QCG5OLF5ZU9L2W/nopaper /root/johm
```

Every installation and update:

```
sudo -i
cd /root/johm && git switch main && git pull --ff-only
git log -1 --oneline                         # this is what gets installed
bash johm/werkzeuge/installer-bauen.sh
bash johm/johm-kalender-install.sh --check   # checks configuration and calendar, does not touch the service
bash johm/johm-kalender-install.sh           # installs and switches over
exit
```

Switch off (as root): `bash johm/johm-kalender-install.sh --rollback`. An older version: after
`git switch --detach <commit>` the same steps, then `git switch main`.

Nothing is changed in the clone on the server; otherwise `git pull --ff-only` stops. The generated
`johm-kalender-install.sh` is not versioned.

On the first run the script creates `/etc/nopaper-mail/kalender.json` from the example configuration.
It must be filled in before the second run.

## Settings in the browser

Under `/johm/admin`, everyone allowed to work on a mailbox with a calendar (and Open WebUI
administrators) can set calendars, schedule entries, appointment types, practitioners, deadlines, days
off and forwarding recipients. "Read calendars from Nextcloud" lists all calendars of the account with
the schedule entries found; "Check" tests against Nextcloud, "Save" checks and applies immediately.
Settings are stored in the state directory of the mail workstation as `johm-einstellungen.json`
(usually `/var/lib/nopaper-mail/`); these values take precedence over the file below. What exists
only in the file is shown under "Only on the server".

## Configuration

`/etc/nopaper-mail/kalender.json`, template: [`quelle/calendar.example.json`](quelle/calendar.example.json).
The keys and their meaning are listed in the German [`README.md`](README.md#konfiguration); the most
important ones:

| Key | Meaning |
|---|---|
| `mode` | `preview` shows proposals but holds and sends nothing with appointments. `live` holds slots when sending and evaluates answers. |
| `calendar_home`, `username`, `password_file`, `calendars` | Access to the Nextcloud calendars. |
| `free_titles`, `doctors`, `appointment_types` | Which schedule entries count as free, whose they are, and which appointment types exist. |
| `hold_hours` | How long a held slot waits for confirmation. |
| `default_days`, `max_days_mfa` | Search period and its upper limit. A requested period beyond the limit is not searched, and John says so (J61). |
| `late_color` | Optional: colour of an appointment for which a late arrival was reported by mail, until the next day (J63). Default `orange`, empty = none. |
| `pregnancy_from`, `pregnancy_to` | Optional: window for the first appointment in pregnancy, as weeks+days from the first day of the last period; default `6+1` and `8+0` (J69). Applies only if a type in `appointment_types` has `"pregnancy": true`; without one John proposes nothing by itself and searches only when staff ask, also never before the earliest week. |
| `medical_reply` | Optional: the sentence in the draft when the mail asks a medical question; John never answers it. Empty = a fixed sentence that the practice will discuss the questions in person (J69). |
| `pregnancy_info_url`, `pregnancy_info_text` | Optional: link for pregnant patients asking about behaviour, nutrition or sport, and the sentence for it with `{link}` (J70). Empty = no link; `medical_reply` applies. |
| `calendar_copy` | Calendar copy in memory (J78, J82): loaded at service start and nightly from 3 a.m., kept current in the background; `an` (default; search from the copy), `probe` (Nextcloud counts as well, differences logged; slow), `aus`. |
| `background_minutes` | Background check every n minutes, 1–15, default 2 (J78). |
| `rules_path` | Practice rule book (J89): folder of the Nextcloud collective in the account's files, default `.Kollektive/Praxis/Praxis-Regelwerk`, empty = off. |
| `day_blocks` | Block words for all-day entries (J94): an all-day entry blocks the slots of its calendar only if it contains one of them (word start, any case). Without words no all-day entry blocks. Suggestions: urlaub, geschlossen, praxis zu, betriebsferien, fortbildung, kongress, krank, abwesend, nichts eintragen, keine termine, keine sprechstunde, feiertag, brückentag. |
| `chat_thinking` | Thinking in the chat field (J98): `true` (default) or `false`. With thinking John understands vague instructions better but answers more slowly. Background work never thinks. |
| `double_extras` | Optional: words for extras that need a double appointment, e.g. `["Brustultraschall"]` (J64). Empty = John never proposes one by itself; staff can still choose it. |
| `privacy_url` | Optional: the practice's privacy notice (https), linked in every mail John writes itself (J56). |
| `fachgebiet` | Optional: the practice's speciality; helps the reading aid judge urgency (J42). |

The reading flags (pregnancy, urgency etc.) are in `/etc/nopaper-mail/lesehilfe.json` and can be
adapted by the practice. The flag `pregnancy` must remain.

## Tests

```
python3 johm/tests/test_johm.py
```

The tests run without network access and use invented data only. A page with 37 test mails for trials
on the real system is built by `python3 johm/werkzeuge/testmails-bauen.py`.

## Licence

GNU AGPL, version 3 or later, like the rest of the repository.
