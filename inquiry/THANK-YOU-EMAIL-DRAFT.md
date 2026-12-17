# Thank-you email draft (STE-2099)

**Status:** DRAFT — not final. Mike must approve the wording before the
production form sends real email.

When a visitor submits the home-page or contact-page form, the site endpoint
will send two separate messages:

1. **Inquiry notification** to `info@chocolatefountainheaven.com` and
   `gerragem@yahoo.com`. Reply-To is the visitor's email address.
2. **Thank-you email** to the visitor. It contains no name, date, phone, notes
   or other submitted text.

The sender is `info@chocolatefountainheaven.com` on the verified
`chocolatefountainheaven.com` domain, through the SMTP2GO API.

## Recommended: Option A (currently in `server.py` as a draft)

**Subject:** Sweet news: your inquiry made it to our inbox!

**Body:**

```text
Hi there,

Thank you for reaching out to Chocolate Fountain Heaven! Your inquiry has melted its way into our inbox.

We are dipping into the details now and will get back to you soon, usually the same day.

This is an automatic thank-you note, not a booking confirmation. A date is reserved only after a signed contract and deposit.

Warmly,
The Chocolate Fountain Heaven team
724-339-9658
info@chocolatefountainheaven.com
117 Middleground Pl, Cranberry Twp, PA 16066
```

## Option B

**Subject:** Thanks a drizzle — we got your inquiry!

**Body:**

```text
Hi there,

Thank you for contacting Chocolate Fountain Heaven! Your inquiry has just landed in our inbox, and we are fountaining with excitement to get you a quote.

We are dipping into the details now and will get back to you soon, usually the same day.

This is an automatic thank-you note, not a booking confirmation. A date is reserved only after a signed contract and deposit.

Warmly,
The Chocolate Fountain Heaven team
724-339-9658
info@chocolatefountainheaven.com
117 Middleground Pl, Cranberry Twp, PA 16066
```

## Option C

**Subject:** You're the sweetest — thank you for your inquiry!

**Body:**

```text
Hi there,

Thank you for reaching out to Chocolate Fountain Heaven! Your message has melted its way to us, and we are bubbling over with excitement to help with your celebration.

We are reviewing the details now and will reply soon, usually the same day.

This is an automatic thank-you note, not a booking confirmation. A date is reserved only after a signed contract and deposit.

Warmly,
The Chocolate Fountain Heaven team
724-339-9658
info@chocolatefountainheaven.com
117 Middleground Pl, Cranberry Twp, PA 16066
```

## Implementation status

- `CFH_TRANSPORT=smtp2go` calls the SMTP2GO v3 API with the API key in the
  `X-Smtp2go-Api-Key` header.
- Inquiry recipients: `info@chocolatefountainheaven.com` and
  `gerragem@yahoo.com`.
- Thank-you recipient: the visitor's form email address, with Reply-To set to
  `info@chocolatefountainheaven.com`.
- API key is read from a root-only systemd credential on the VPS, never from
  source or logs.
- Tests use a fake SMTP2GO endpoint. No real email was sent.
- Preview still uses `CFH_TRANSPORT=mock`; production is unchanged.

## What is needed before finalizing

1. Choose Option A, B, C, or send edits to the wording.
2. Provide the SMTP2GO API key through a secure path (not a task comment).
3. Approve production publication and the live form test.
