# Thank-you email copy (STE-2099)

**Status:** Approved by Mike on 2026-12-17. Option A with the added
"One of the Chocolate Fountain Heaven team will be in touch shortly." line.

When a visitor submits the home-page or contact-page form, the site endpoint
sends two separate messages:

1. **Inquiry notification** to `info@chocolatefountainheaven.com` and
   `gerragem@yahoo.com`. Reply-To is the visitor's email address.
2. **Thank-you email** to the visitor. It contains no name, date, phone, notes
   or other submitted text.

The sender is `info@chocolatefountainheaven.com` on the verified
`chocolatefountainheaven.com` domain, through the SMTP2GO API.

## Approved copy

**Subject:** Sweet news: your inquiry made it to our inbox!

**Body:**

```text
Hi there,

Thank you for reaching out to Chocolate Fountain Heaven! Your inquiry has melted its way into our inbox! One of the Chocolate Fountain Heaven team will be in touch shortly.

We are dipping into the details now and will get back to you soon, usually the same day.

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
