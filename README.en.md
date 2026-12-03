# nopaper

[Deutsch](README.md) | **English**

Pre-processing for scanned documents in front of an **existing [paperless-ngx](https://github.com/paperless-ngx/paperless-ngx)** instance. Runs entirely locally on a machine with Debian or Ubuntu, with no cloud service; no GPU is needed.

- **Invoices and receipts** are recognised and read. The unmodified original goes to paperless with fixed tags, a descriptive title, a cleaned-up full text and the invoice data in custom fields. A sidecar file (CII XML) with the paperless ID and SHA-256 is written as well.
- **Other scans** go to paperless and get a cleaned-up full text.
- **Existing documents** in paperless can be read as invoices after the fact, or have only their full text renewed, by setting a tag.
- **Several tenants** can run separately on the same machine, each with its own paperless.

The language models run locally through [Ollama](https://ollama.com). Whatever a model reads is checked against the recognised text: a value that does not appear literally on the document is discarded or flagged for review.

nopaper is built for German documents. Prompts, validation rules (German VAT rates, tax numbers, small-amount invoices), log messages, configuration keys and the remaining documentation are in German.

## Status and limits

- For the version see `lib/nopaper/__init__.py`, for changes [`CHANGELOG.md`](CHANGELOG.md) (German).
- Tried out on **one** installation with paperless-ngx 3.x, German documents and CPU-only operation (about three minutes per document). The task format of paperless-ngx 2.x is supported but only covered by the offline tests.
- nopaper does not replace a check by a human. If the vision model and the text recognition both misread a value in the same way, no rule will notice.
- The sidecar is a bookkeeping aid in Factur-X/ZUGFeRD BASIC WL format and **not an e-invoice** in the sense of § 14 UStG (German VAT Act). It has not been validated against the official schema.
- nopaper reads header data only, no line items.
- No tax or legal advice.

Decisions and rules are recorded in [`AGENTS.md`](AGENTS.md) (German). They are binding for further development.

## Requirements

- Debian 12 or 13, or Ubuntu 24.04 LTS or 26.04 LTS (amd64), 8 vCPUs, 16–24 GB RAM, 60 GB disk (encryption recommended)
- a running paperless-ngx, reachable over HTTPS
- internet access only during installation (packages, Ollama, models)

There are no dependencies apart from distribution packages (`ocrmypdf`, `tesseract-ocr-deu`, `poppler-utils`, `zbar-tools`; on Ubuntu from the `universe` component) and Ollama. The code uses only the Python standard library.

## Installation step by step

The whole way from a freshly installed server to the first document. The commands can be copied as they stand. Only in step 4 do you put in your own values.

You need: a server with Debian 12/13 or Ubuntu 24.04/26.04 (see Requirements), internet access for the installation, the address of your paperless-ngx and an administrator account there.

### 1. Log in as root

All following commands run as root. On Ubuntu, and on Debian with `sudo`:

```bash
sudo -i
```

On Debian without `sudo`:

```bash
su -
```

### 2. Update the system and install git

```bash
apt-get update
apt-get -y upgrade
apt-get -y install git ca-certificates
```

### 3. Download nopaper

```bash
cd /root
if [ -d nopaper/.git ]; then git -C nopaper pull --ff-only; else git clone https://github.com/QCG5OLF5ZU9L2W/nopaper.git; fi
cd /root/nopaper
```

The folder `/root/nopaper` then holds the sources. The program itself goes to `/opt/nopaper` in the next step. If the folder already exists, the command only fetches the new state; steps 3 and 4 can therefore be repeated at any time.

### 4. Install

Replace the address with that of your paperless and the name with the invoice recipient printed on your documents:

```bash
cd /root/nopaper
PAPERLESS_URL=https://paperless.example.org EMPFAENGER="Example Ltd" bash install.sh
```

The script installs the packages, Ollama with the language models (several GB, which takes a while depending on the connection) and nopaper as a systemd service. The service is not started yet. After the models have been pulled, Ollama is restricted to localhost. The two values apply to the default instance; further tenants are created later (see [Tenants](#tenants)).

On an existing installation the same call updates the program: configuration, token and documents are kept, the two values are no longer needed, and the services that were already running are restarted.

At the end it prints `nopaper ist installiert.` Check that the models are there:

```bash
ollama list
```

### 5. Trial run without paperless (optional)

Only with sample documents, never with real ones. Put one or more PDFs into a folder, for example `/root/muster`, and run:

```bash
nopaper test /root/muster/
ls /srv/nopaper/test/ergebnis/
nopaper test --aufraeumen
```

### 6. Prepare paperless

This is done in the web interface of paperless, not on the server. nopaper creates nothing there.

1. Create a **user** `nopaper` without admin rights. Permissions: view, add and change documents; view tags, custom fields and tasks. No delete permission.
2. Create the **tags**, each with matching "None": `Rechnung`, `Eingangsrechnung`, `Scan`, `nopaper prüfen`, `nopaper Rechnung`, `totext`, `Bewirtung`, `Kassenbon`, `Versicherung`, `Behörde`.
3. Create the **custom fields**:

| Field name | Data type |
|---|---|
| `Erkannt: Belegart`, `Erkannt: Rechnungsnummer`, `Erkannt: Rechnungssteller`, `Erkannt: Skonto`, `Erkannt: Verwendungszweck`, `IBAN` | Text |
| `Erkannt: Rechnungsdatum`, `Zahlungsziel` | Date |
| `Erkannt: Betrag brutto`, `Erkannt: Betrag netto`, `Erkannt: Steuer_High`, `Erkannt: Steuer_Low`, `Erkannt: Zahlbetrag` | Monetary |

4. Create an **API token** for the user `nopaper` (in the admin interface of paperless under "Tokens") and copy it.

These are the names from the configuration that ships with nopaper. If you want other names or fewer fields, change them in step 7. Details are under [Setting up paperless](#setting-up-paperless).

### 7. Enter the token and the configuration

Store the token. The command asks for the token; nothing is shown when you paste it, and the token does not end up in the command history:

```bash
read -rsp "Token: " T && printf '%s\n' "$T" > /etc/nopaper/paperless.token; unset T; echo
```

You only need to open the configuration if your tags or fields have other names than in step 6, or if you did not give the address and recipient in step 4:

```bash
nano /etc/nopaper/config.json
```

Save with `Ctrl+O`, `Enter`, quit with `Ctrl+X`.

### 8. Check and start

```bash
nopaper check
```

`nopaper check` names missing tags, fields and models. Only when nothing is missing any more:

```bash
nopaper-aktivieren
```

The command allows only the paperless host in the service, checks once more and starts the service.

### 9. The first document

Follow the log in a second window:

```bash
journalctl -u nopaper -f
```

Put an invoice as a PDF into the incoming folder (adjust the path):

```bash
cp /root/muster/rechnung.pdf /srv/nopaper/eingang/rechnungen/
```

After a few minutes the document appears in paperless with tags, title and fields. Other scans belong in `/srv/nopaper/eingang/dokumente/`. If another user of the server is to drop scans, add them to the group:

```bash
usermod -aG nopaper-eingang USERNAME
```

### 10. Updating later

The server briefly needs internet access again for this. Configuration, token, documents and models are kept.

```bash
nopaper-aktualisieren
```

The command fetches the new state into the directory nopaper was installed from (`/root/nopaper`) and runs `install.sh` there. That recognises the existing installation and restarts all services that were already running, including those of the tenants. `nopaper-aktualisieren --pruefen` only shows whether there is something new.

Repeating steps 3 and 4 does the same. If the command does not exist yet (installed before version 1.5.3), once like this:

```bash
cd /root/nopaper && git pull --ff-only && bash install.sh
```

A self-extracting installer for servers without git can be built with `werkzeuge/installer-bauen.sh`.

## Setting up paperless

nopaper creates nothing in paperless. Tags, fields and the API user must already exist.

1. Create an **API user** without admin rights. Required permissions: view, add and change documents; view tags, custom fields and tasks. No delete permission.
2. Create the **tags**, each with matching set to “None”, so that paperless does not assign them on its own.
3. Create the **custom fields**. Keys and data types:

| Key in `felder` | Data type | Content |
|---|---|---|
| `belegart` | Text | document kind: rechnung, kassenbon, bewirtung, versicherung, behoerde, gutschrift |
| `rechnungsnummer` | Text | invoice or receipt number |
| `rechnungsdatum`, `leistungsdatum`, `faelligkeit` | Date | invoice date, delivery date, due date |
| `rechnungssteller` | Text | name of the seller |
| `brutto`, `netto`, `steuer`, `zahlbetrag` | Monetary | gross, net, tax; `zahlbetrag` = amount still due |
| `steuer_hoch`, `steuer_niedrig` | Monetary | tax amount at rates of 10 % and above, and below 10 % |
| `skonto` | Text | cash discount as `rate:deadline:amount`, tiers separated by `;` |
| `iban`, `verwendungszweck` | Text | bank account and payment reference for the transfer |
| `pruefstatus` | Text | check status: ok / prüfen |

   Every key is optional. A field without a value stays empty.
4. Edit `/etc/nopaper/config.json` (address, recipient, tags, field names, document permissions) and put the token into `/etc/nopaper/paperless.token`.
5. Check and start:

```bash
nopaper check              # lists missing tags, fields and models
nopaper-aktivieren         # opens the network to the paperless host only, then starts the service
```

As an alternative, `nopaper paperless-skript` prints a script for the Django shell of paperless that creates the user, tags and fields. It is not required.

## Operating mode "paperless first"

Since version 1.6.0 nopaper can work behind paperless instead of in front of it (decision E61 in `AGENTS.md`). This is the target architecture; scanner mode with incoming folders remains the default for now.

| | Scanner mode (default) | paperless first |
|---|---|---|
| The scanner delivers to | nopaper's incoming folders | paperless (consume folder) |
| nopaper is triggered by | a new file in the incoming folder | a trigger tag on the document |
| Sidecar | file in the output folder | field on the document in paperless |
| Data on the nopaper machine | database, incoming, output, error folder | none |
| If nopaper fails | scans stay in the incoming folder | documents are in paperless anyway |

Setup:

1. Create a custom field for the sidecar in paperless, for example `Erkannt: Sidecar`, with a data type for long text. An ordinary text field is too short; `nopaper check` reports this.
2. Create a workflow in paperless that gives new documents the trigger tag: `nopaper Rechnung` for invoices, `totext` for everything else. The easiest way is two scan profiles that paperless can tell apart.
3. Point the scanner at the consume folder of paperless.
4. Add two entries to `/etc/nopaper/config.json` and remove the `kumero` section if present:

```bash
python3 -I - <<'PY'
import json
p = "/etc/nopaper/config.json"
d = json.load(open(p, encoding="utf-8"))
d["betriebsart"] = "paperless"
d["felder"]["sidecar"] = "Erkannt: Sidecar"
d.pop("kumero", None)
open(p, "w", encoding="utf-8").write(json.dumps(d, ensure_ascii=False, indent=2) + "\n")
PY
nopaper check && nopaper-aktivieren
```

Afterwards `nopaper status` shows how many documents in paperless still carry a trigger tag. Accounting fetches the sidecar from the field; in this mode nopaper does not deliver to kumero itself.

Limits: so far this mode has only run in the offline tests. The cross-check between scan folder and AI is dropped, because the tag counts as the decision. Anyone who may edit the document in paperless can also change the sidecar field.

## The three paths

| Path | Trigger | What nopaper does |
|---|---|---|
| Scanner | PDF in `eingang/rechnungen` or `eingang/dokumente` | classify, read, hand over to paperless, fields, title, sidecar |
| Post-processing | tag from `tags.ausloeser_nachbearbeitung` on the document | read as invoice, fields, title, tags, sidecar; remove the tag. If it is not an invoice: like the full-text path, including appointment and codes |
| Full text | tag from `tags.ausloeser_text` on the document | recognise and clean up the text again, replace the full text only; remove the tag |

The full text is replaced only if the new text is not worse than the existing one.

## Barcodes and QR codes

nopaper reads the barcodes and QR codes on the first three pages of a document. Create the fields in paperless and enter them under `felder`; both are optional:

| Key in `felder` | Data type | Content |
|---|---|---|
| `barcode` | Text | all barcodes, separated by " \| " |
| `qrcode` | Long text | all QR codes |

If an invoice carries a payment QR code, nopaper takes IBAN and payment reference from it, even without these two fields. If the amount in the code does not match the amount read, the document gets the review tag.

Reading is done with `zbarimg` from the package `zbar-tools`, which `install.sh` installs. `nopaper check` shows whether it is present.

## Appointment from a court summons

If a document carries the tag from `tags.ausloeser_text` and is a court summons, nopaper writes the hearing date into custom fields. Create the fields in paperless and enter them under `felder` in the configuration; each is optional:

| Key in `felder` | Data type | Content |
|---|---|---|
| `termin` | Date | day of the hearing |
| `terminzeit` | Text | time and room, e.g. "11:00 Uhr, Sitzungssaal V" |
| `aktenzeichen` | Text | the court's file number (not needed if file numbers are tags, see below) |

Detection uses fixed rules, no language model: only a date that stands next to "Termin", "Verhandlung", "geladen" or "anberaumt" and is followed by a time of day counts. If the date cannot be read reliably or several are in the text (for example a rescheduling notice), the fields stay empty and the document gets the review tag. If a hearing was rescheduled, the new date goes into the field when the letter marks it as such ("verlegt auf", "neuer Termin", "nunmehr auf").

The field is a working aid and does not replace deadline control: if text recognition misreads a digit, the wrong day ends up in the field. The summons itself is authoritative.

## GPU: keep models loaded

`install.sh` configures Ollama to keep only one model loaded. That is right for machines without a GPU. On a GPU with enough memory it costs time, because Ollama reloads on every switch between extraction and smoothing. The remedy is a separate file that `install.sh` and updates do not touch:

```bash
cat > /etc/systemd/system/ollama.service.d/30-gpu.conf <<'EOF'
[Service]
Environment="OLLAMA_MAX_LOADED_MODELS=3"
Environment="OLLAMA_KEEP_ALIVE=30m"
EOF
systemctl daemon-reload && systemctl restart ollama
```

If the models do not fit into memory together, Ollama unloads the least recently used one by itself. `ollama ps` shows what is loaded. To undo: delete the file and run the same two commands.


On John's machine, where Open WebUI and johm use the same Ollama, the file looks like this (E83): one context size for all calls so Ollama does not reload, the model loaded all day, and a smaller context cache so it fits one card more easily.

```bash
cat > /etc/systemd/system/ollama.service.d/30-gpu.conf <<'EOF'
[Service]
Environment="OLLAMA_MAX_LOADED_MODELS=1"
Environment="OLLAMA_KEEP_ALIVE=24h"
Environment="OLLAMA_CONTEXT_LENGTH=32768"
Environment="OLLAMA_FLASH_ATTENTION=1"
Environment="OLLAMA_KV_CACHE_TYPE=q8_0"
EOF
systemctl daemon-reload && systemctl restart ollama
```

The PROCESSOR column of `ollama ps` should then show "100% GPU"; `nvidia-smi` shows whether one or two cards are used.

## Invoice line items for an inventory system

By default nopaper reads only the header data of an invoice. With

```json
"positionen": true
```

at the top level of the configuration it also reads the line items of invoices, credit notes and till receipts and writes them into the sidecar on the document.

| Data | In the sidecar (per `IncludedSupplyChainTradeLineItem`) |
|---|---|
| Supplier's article number | `SpecifiedTradeProduct/SellerAssignedID` |
| Description | `SpecifiedTradeProduct/Name` |
| Quantity | `BilledQuantity` (`unitCode` is the unit as a code of the standard) |
| Unit price | `NetPriceProductTradePrice/ChargeAmount`, for gross prices `GrossPriceProductTradePrice` |
| Line amount | `SpecifiedTradeSettlementLineMonetarySummation/LineTotalAmount` |
| Tax rate | `ApplicableTradeTax/RateApplicablePercent` |
| Line number, unit and content of the unit as printed | line note: `pos=…`, `einheit=Packung`, `inhalt=100 Stück` |

Whether the line items are correct is stated in the provenance note of the sidecar:

- `positionen-status=belegt`: every line amount is in the text, every line adds up, and the sum matches the net (`positionen-preise=netto`) or gross (`brutto`) total of the invoice.
- `positionen-status=abweichend`: the line items are in the sidecar anyway but are not confirmed. The reason is in `pruefhinweise`.

Line items change neither the header data nor the review status of the document. nopaper converts no units and maps no articles; that is the inventory system's job.

**Data protection:** line items can contain data about persons, e.g. laboratory services. The feature is therefore off until it is switched on deliberately.

## Reminders and payment reports

Neither is an invoice: they get no invoice tags and no sidecar, but the data needed to work with them.

| Kind | Fields | Title |
|---|---|---|
| `mahnung` (reminder) | sender, date, amount due, IBAN, payment reference | `date sender Mahnung amount` |
| `zahlungsbericht` (payment provider, card terminal) | sender, date, processed payments in `brutto`, fees in `gebuehren`, paid-out amount in `zahlbetrag` | `date sender Zahlungsbericht amount` |

The fee field is optional: create a monetary field in paperless (e.g. "Erkannt: Gebühren") and enter it under `felder` as `gebuehren`. Tags of their own come from `kategorie_tags`, e.g. `"mahnung": ["Mahnung"], "zahlungsbericht": ["Zahlungsbericht"]`.

## File numbers as tags

If file numbers exist in paperless as tags, nopaper assigns them. Add this under `tags` in the configuration:

```json
"aktenzeichen": true
```

In every document it processes, nopaper then searches for the names of existing tags that are file numbers and adds the matching one. A tag counts as a file number if its name contains "number/year", e.g. `7 A 1234/26`.

- Spaces, dots and line breaks may differ between text and tag; digits and letters may not.
- nopaper creates no tag. For a new case the tag must exist in paperless before the document is processed.
- If several file numbers with their own tag appear in the text, e.g. that of the lower court and that of the appeal, nopaper assigns all of them.

`nopaper check` shows how many file-number tags it finds in paperless.

## Directories

| Path | Purpose |
|---|---|
| `/srv/nopaper/eingang/rechnungen`, `…/dokumente` | drop folders for scans (group `nopaper-eingang`) |
| `/srv/nopaper/ausgang/rechnungsdaten` | sidecars for pickup (group `nopaper-abholung`); ignore files starting with `.tmp-` |
| `/srv/nopaper/fehler` | scans that could not be processed, with `*.fehler.json` (codes only) |
| `/srv/nopaper/arbeit` | scans in progress, deleted after the upload has been confirmed |
| `/srv/nopaper/zustand` | SQLite, containing only IDs, checksums and status |

An incoming file is deleted only after paperless has reported the document ID and the checksum of the original matches.

## Tenants

Each tenant has its own service, its own system user, its own folders, its own configuration and its own paperless. Only the program and the language models are shared.

```bash
nopaper-mandant anlegen kanzlei
# enter configuration and token under /etc/nopaper-mandanten/kanzlei/
nopaper --mandant kanzlei check
nopaper-aktivieren kanzlei
journalctl -u nopaper@kanzlei -f
nopaper-mandant liste
```

Limits: the tenants share the computing time, and the administrator of the machine can see all tenants.

## Delivery to the accounting software kumero

Optional. If the configuration contains a section `kumero`, nopaper sends every sidecar to kumero itself. The output folder then is the queue: a file stays there until kumero has accepted it. Nothing may be picked up or deleted there by hand any more.

```json
"kumero": {
  "url": "https://kumero.example.org",
  "mandant": "praxis",
  "token_datei": "/etc/nopaper/kumero.token"
}
```

- If kumero uses a self-signed certificate or an internal CA, additionally enter `"ca_datei": "/etc/nopaper/kumero-ca.pem"` and store the certificate there. For paperless the same exists as `paperless.ca_datei`. Certificate validation cannot be switched off.
- The token is kept only in the token file (root:nopaper, 0640). Afterwards run `nopaper-aktivieren` so that the service may reach the kumero host.
- `nopaper check` shows whether kumero is ready. `nopaper status` shows how many sidecars are waiting and how many were rejected.
- If kumero cannot be reached, document processing continues and the sidecars are sent later (after 1, 5, 15 minutes, then hourly).
- Rejected sidecars are stored under `ausgang/rechnungsdaten/abgelehnt/` with a companion file that names only the code.
- With `tags.zu_buchen` nopaper additionally sets a tag meaning "still to be booked" on every receipt.

## Long invoices

With the defaults the model gets up to 12,000 characters of text (about four to six pages) or three page images. If a document is longer, it reads the start and the end. To have an invoice of ten or more pages read completely, raise two values under `modelle` in the configuration:

| Key | Default | Effect |
|---|---|---|
| `kontext` | 8192 | Text budget: 12,000 characters per 8,192 tokens. With 65536 that is 96,000 characters. |
| `kontext_fest` | `{}` | Models that always get the same context, e.g. `{"qwen3.8:27b": 32768}`. For a model nopaper shares with other services: Ollama reloads a model when the context size changes. Not smaller than `kontext`. |
| `nuextract_seiten` | 3 | Page images for NuExtract in image mode. Never more are used than fit into the context (about 3,500 tokens per page; with 65536 up to 18 pages). |

More context needs more memory and computing time; on a machine without a graphics card this is of limited use. `ollama ps` shows whether the model still fits completely into graphics memory (`100% GPU`).

## Operation

```bash
journalctl -u nopaper -f          # log: IDs, status and codes only
nopaper status                    # queue
nopaper once                      # one pass by hand
nopaper nachbearbeiten 1234       # process an existing document as an invoice right away
nopaper-modell-laden <model>      # pull another model; the network lock is restored afterwards
```

If the IP address of the paperless host changes, run `nopaper-aktivieren` again.

## Testing without paperless

```bash
nopaper test /path/to/sample-documents/       # folder or individual PDFs
nopaper test --als rechnung receipt.pdf
nopaper test --extraktor nuextract3 --nuextract-eingabe bild --modell-glaettung aus
nopaper test --aufraeumen                     # delete the test data
```

If a file `<name>.soll.json` with the expected values lies next to a PDF, the test run prints a hit rate per field. The results are stored under `/srv/nopaper/test/ergebnis/<model>/` and contain the document data in plain text. Test with sample documents only and clean up afterwards. Always take expected values from the paper, never from the recognised text.

Offline tests of the code, without network, paperless or Ollama:

```bash
python3 -I tests/test_nopaper.py
```

## Data protection

- Processing is strictly local. The service may reach only localhost and the paperless host (systemd `IPAddressDeny`), not even a DNS server.
- Logs contain metadata only, never text, names or amounts.
- No permanent copies of documents on the nopaper VM.
- The API user in paperless has neither admin nor delete permissions.
- Tests, examples and bug reports must not contain real documents.

## Mail desk and calendar

The directory [`johm/`](johm/README.md) holds the calendar extension of the mail desk: it recognises appointment requests in incoming mail, proposes free slots from a Nextcloud calendar, holds and books them. Being trialled; the base of the mail desk is not part of this repository yet. Its decision log is in German; what John does in a practice is described in English in [`johm/USE-CASES.en.md`](johm/USE-CASES.en.md), with an English [README](johm/README.en.md).

## Licence

GNU Affero General Public License, version 3 or later (`AGPL-3.0-or-later`). See `LICENSE`.
