# What John does in a medical practice – use cases

[Deutsch](ANWENDUNGSFAELLE.md) | **English**

This is a translation. The German file `ANWENDUNGSFAELLE.md` is the authoritative version; if the two
differ, the German text applies.

This page describes, for people rather than programmers, what the assistant "John" takes over in a
medical practice, what it never does, and where a human always decides. The detailed rules are kept
as numbered decisions (J1, J2, …) in [`AGENTS.md`](AGENTS.md) (in German); each use case refers to
them.

All examples are invented. They contain no data of real people, practices or emails.

**Status:** 1 December 2026, version 0.10.37. Built within a few days at a reference installation in a
medical practice. Only what is marked below has been confirmed on the real system; everything else has
been checked with offline tests and simulated data.

---

## What this is about

In many practices, appointment requests, cancellations and questions arrive by email, often in
several languages, often when nobody is at the phone. A medical assistant reads every mail, searches
the calendar, writes back and enters the appointment. John takes over the searching, the preparation
and the clear-cut routine cases – and leaves everything that needs a decision to her.

John is an extension of a mail workstation. It uses the practice's calendar (Nextcloud, optionally in
the format of the practice software VisitPlan) and a language model that runs on a computer inside
the practice.

## Principles

These principles apply to every use case. They may be the most useful part of this project for
others.

1. **Everything stays in the practice.** Mail server, calendar and language model run on the
   practice's own machines. No cloud service, nothing passed on. This is health data (Art. 9 GDPR).
2. **The medical assistant decides and sends.** No appointment offer goes out without her click (J1).
   John acts on its own only in narrowly defined, unambiguous cases, each listed below.
3. **The model reads, the code checks.** What the language model reads from a mail only counts with a
   **literal quote** from the person's own text, not from the quoted thread (J36, J58). Dates, times,
   names and numbers are checked by fixed code. An instruction to the model is not a safeguard.
4. **The calendar is the truth.** John only writes to an entry that is unchanged since it was read
   (J21). If someone changed it in the meantime, John leaves it and tells the medical assistant.
5. **When in doubt, a human decides.** A wrong booking is worse than a question to staff.
6. **The patient always knows which appointment applies now** (J53). Where needed, every mail from
   John ends with "Your appointment is now: …".
7. **Open about AI.** Every mail John writes itself says that it comes from the AI assistant, that
   data is processed only locally, names the legal basis and links the practice's privacy notice
   (J43, J56).
8. **Not a medical device.** Flags such as "urgent" or "pregnant" are reading aids for staff, not a
   medical assessment (section 2 of `AGENTS.md`).
9. **Sparing with data.** Logs contain only codes and results, never mail text, names or
   appointments. The journal keeps only what the next step needs and deletes it afterwards.

## What John never does

- no medical information, no findings, no assessment of symptoms;
- with a pregnancy, no proposals outside the slot type the practice has set aside for it and never before the earliest week; without such a type John proposes nothing by itself and searches only when staff ask (J4, J69);
- no booking over an occupied slot and no overbooking; acute slots stay reserved for acute cases (J53);
- no disclosure of other people's appointments;
- no decision that a human has to take – for example, whether someone may come later.

---

## The use cases

Legend: **built** – in the code and tested; **confirmed** – also seen on the real system;
**decided** – agreed, not built yet; **designed** – draft only.

### 1. A patient asks for an appointment – built, partly confirmed

*Example:* "I need a check-up appointment in January, preferably Tuesday afternoons, but not on the 12th."

- John recognises the request in any language, even without the word "appointment" (J3) – **confirmed**.
- It reads period, weekdays, times and excluded days as fields; weeks and dates are computed by code,
  not by the model (J5, J36). Whatever cannot be mapped unambiguously stays with staff.
- It searches for free slots: first exactly as requested, then the closest alternatives (J6). Whose
  slot it is follows from the calendar's schedule (J7); public holidays are excluded (J18).
- If the requested period lies beyond the limit up to which John searches, it says "not searched"
  instead of "nothing free" (J61).
- The medical assistant clicks slots and sends. Only when she sends are they visibly held in the
  calendar ("RESERVED for … until …", J11) – **confirmed**.
- If the patient asks for something extra ("including an ultrasound"), it is noted in the appointment,
  and the offer tells her that her request has been noted (J36).
- If the extra needs more time, John offers a **double appointment**: two slots directly after each
  other with the same practitioner, shown to the patient as one appointment with start and end. The
  practice decides which extras trigger this; staff can also switch it on or off themselves (J64).

### 2. The patient confirms – built, link confirmed

- **By click:** Every offer has one link per appointment that opens a prepared mail. John evaluates it
  without a language model: code in the subject, only from the address the offer was sent to (J12) –
  **confirmed**.
- **In her own words** ("Tuesday works"): the model assigns it, the code accepts only appointments of
  this offer; anything unclear goes to staff immediately (J12).
- If the name is missing, John books anyway, under the name of the reservation, and asks for the name
  (J62).
- John books, sends a confirmation with links to cancel or move (J54) and files the completed mail
  under "Done" itself when nothing else is in it (J39).
- Above each answer, staff see one line saying what John did (J60).

### 3. None of the offered times suit the patient – built, confirmed

Through the link "None of these suit me", John releases the reservations; the slots are not offered
to the same person again (J12, J22) – **confirmed**. A new request in the mail stays with staff.

### 4. The patient cancels an appointment – built

- **By link** in the confirmation or **as a reply** to it: the slot is freed at once, also at night and
  on weekends, and the patient gets a short confirmation (J31, J54).
- **In a new mail** ("I have to cancel my appointment on the 15th"): John looks for the appointment. It
  frees it on its own only if exactly one entry matches first and last name – already when the mail
  arrives, not only when someone opens it (J41, J55). Otherwise it shows staff the matches with a button.
- The freed slot stays visibly marked in the calendar until it is taken again (J45).
- *The practice's trade-off:* the sender address does not prove who is writing. A wrong release means,
  at worst, that someone turns up at the practice; a cancelled slot, on the other hand, must be
  available for others immediately (J41).

### 5. The patient wants to reschedule – built, partly confirmed

- If she wants to keep her appointment until a new one is fixed, it stays; John prepares everything
  for staff (J9, J54) – reading the request and the existing appointment is **confirmed**.
- If she cannot come at all ("something came up"), that is a cancellation plus a new request (J37,
  J59): the slot is freed, and the new appointment is a separate matter.

### 6. Waiting list: "earlier, if something becomes free" – built

- With one click, the medical assistant puts a person on the waiting list of the practice software
  (J48). Whether free slots may be offered by mail or text message is decided by the person herself
  through a link (consent).
- When confirming, both can be done with one click: "Confirm this appointment – and earlier if
  possible" (J51).
- When a slot becomes free and the practice holds it for her, John sends the offer: "Would you like to
  come earlier? … If you do nothing, you keep your current appointment." If she accepts, John books
  the earlier one and releases the later one (J53).
- Every mail about the list has a one-click way off it (J57).

### 7. Answers in her own words instead of a link – built

"I'll gladly take the earlier one", "please take me off the list", "you may offer me appointments by
mail": the model names exactly one action and must quote it literally. Then the same happens as with
the link. Without a quote, with hesitation or with several requests, John does nothing and tells
staff. Consent needs its own words – a "yes, gladly" to something else does not count (J58).

### 8. Phone number sent later – built

If the patient replies to the confirmation with just her mobile number, John enters it and notes the
text-message reminder. A German landline number gets no text message, because it would be read out
aloud (J38). If the practice already has her number from an earlier appointment, John does not ask again but
takes it over into the new appointment – the text reminder only if she agreed to it before (J66). Text
messages are not sent yet.

### 9. The patient will be late – built

*Example:* "My appointment is this morning, but my train is delayed. I'll be about twenty minutes
late – is that still all right?"

John finds the appointment as soon as the mail arrives, marks it with a line and a colour and notifies
staff prominently – but **never** treats it as a cancellation or frees anything. If the appointment
cannot be found for sure, staff mark it with one click. Whether the person may come later is up to the
practice; John does not reply itself (J63).

### 10. The patient asks when her appointment is – built

*Example:* "When is my next check-up? Was it the 10th or the 17th?"

John does not look for free slots but for the booked appointments of this person on the days she
names (otherwise by her name) and shows them to staff to choose from. If the appointment is clear, the
answer is already prepared in the reply field; it names only that one appointment, never anyone else's.
Staff check and send (J65).

### 11. Staff ask John in the chat – built, partly confirmed

"Find appointments with Dr. … next week in the mornings": the medical assistant's instructions replace
everything John read from the mail (J16, J46) – **confirmed**. From the chat she can also enter and
remove appointments, each only after a confirmation dialogue (J33, J34).

### 12. A positive pregnancy test – built

*Example:* "I had my first positive test today, my last period began on 2 November. When can I come, and
should I be careful with sport? Feel free to call me back."

Staff see, without doing the sums: week 4+1 today, the estimated due date, the earliest appointment at 6+1
and the window for the first examination, each with the passage from the mail. John proposes only slots
of the type the practice has set aside for pregnant patients, never before the earliest week, and
preselects a double appointment. The call-back request is shown at the top with the phone number. John
does not answer the question about sport; the draft only says that the practice will discuss the
questions in person and, if the practice has set one, gives a link to general information (J70). Week and due date never appear in a mail to the patient (J69).

### 13. John on the phone – designed, nothing built

The counterpart for calls: answer, write down the request, offer and hold slots; booked only after
confirmation; forwarded to staff whenever John gets stuck. If John fails, the phone rings as before.
Draft and open questions (in German): [`../johv/AGENTS.md`](../johv/AGENTS.md).

---

## What is still missing

- The mail workstation John builds on is not yet in this repository (section 7 of `AGENTS.md`). On
  its own, this extension does not run.
- Almost everything is checked offline only. Whether the language model in use reads real mails as
  expected has not been measured.
- Sending text messages, appointment requests in attachments and faxes, the phone: not built.
- Further ideas for a local language model in a practice: [`../VORHABEN.md`](../VORHABEN.md) (in
  German; none of it decided).

## Contributing and reuse

The code is licensed under the GNU AGPL, version 3 or later. Anyone using it in another practice is
responsible for data protection, information duties and the AI notice; this document is not legal
advice. Feedback and improvements are welcome – please only with invented examples, never with real
mails, names or screenshots from operation.
