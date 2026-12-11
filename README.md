# PDFGate for Dify

Create PDFs and collect electronic signatures from your Dify workflows, chatflows and agents. The plugin connects Dify to the PDFGate [PDF API](https://pdfgate.com/api), which converts HTML and web pages to PDF and compresses, watermarks, protects and reads existing PDFs, and to the PDFGate [digital signature API](https://pdfgate.com/api/digital-signature), which sends a document to the people who need to sign it and tracks their progress.

A typical workflow lets a model write a contract as HTML, turns it into a PDF with a signature field, emails it to the customer for signing and downloads the signed copy when the envelope is complete.

## Tools

| Tool | What it does |
| --- | --- |
| **Generate PDF** | Converts HTML or a public web page to a PDF |
| **Compress PDF** | Reduces the file size of a PDF |
| **Watermark PDF** | Stamps a text or an image on every page |
| **Protect PDF** | Adds a password and blocks printing, copying or editing |
| **Flatten PDF form** | Turns fillable form fields into fixed page content |
| **Extract PDF form data** | Returns the values of a PDF form as JSON |
| **Add PDF form fields** | Adds fillable fields and signature fields to an existing PDF |
| **Get document** | Returns a PDF stored in PDFGate with its details and a download link |
| **Create envelope** | Sends a stored PDF to one or more people for signature |
| **Send envelope** | Sends an envelope that was created without sending |
| **Get envelope** | Returns the status of an envelope and of each recipient |
| **Void envelope** | Cancels an envelope so it can no longer be signed |
| **Download signed documents** | Returns the signed PDFs of an envelope as files |
| **Create recipient** | Stores a person so they can be reused across envelopes |

## Setup

1. Install **PDFGate** from the Dify Marketplace.
2. Create an API key in the [PDFGate dashboard](https://dashboard.pdfgate.com).
3. In Dify, open the plugin, choose **Authorize** and paste the key.

A key that starts with `test_` uses the PDFGate sandbox. Sandbox documents carry a watermark and do not count against a plan, so it is a good place to build a workflow. A key that starts with `live_` uses production. In production the signature tools need a plan that includes digital signatures. In the sandbox they work on every plan.

The plugin makes outgoing HTTPS requests to `api.pdfgate.com` and `api-sandbox.pdfgate.com`. It needs no other connection and works on Dify Cloud and on a self-hosted Dify.

## Generate a PDF

**Generate PDF** takes either HTML or the address of a public web page. The HTML is rendered in a Chrome browser, so CSS, web fonts and images look the way they do on screen.

| Parameter | Description |
| --- | --- |
| HTML or URL | The content to convert. Give one of the two |
| Page size | A4 by default. Letter, Legal, Tabloid, Ledger and A0 to A6 are available |
| Orientation | Portrait or landscape |
| Margin | One to four sizes such as `20mm` or `20mm 15mm`, in CSS order |
| Header, Footer | HTML repeated at the top or bottom of each page |
| Enable form fields | Turns HTML inputs and signature fields into fillable PDF fields |
| Print background | Includes background colors and images. On by default |
| Wait for all images to load | Scrolls the page and waits for lazy loaded images |
| File name | Name of the returned file |

## Work with an existing PDF

The compress, watermark, protect, flatten, extract and add fields tools accept a PDF in two ways. You can pass a **file**, for example a file variable of your workflow or the file output of another tool. You can also pass a **document ID** of a PDF that is stored in PDFGate.

Each tool that returns a PDF has an **Output** setting.

| Output | Result |
| --- | --- |
| PDF file | The PDF as a Dify file, ready for the next node. This is the default |
| Stored document | The PDF stays in PDFGate. The tool returns its document ID and a download link that is valid for one hour |

Choose **Stored document** when another PDFGate tool or an envelope will use the result. Document IDs need file storage, which you turn on in the PDFGate dashboard under Settings > Storage.

### Outputs for the next node

Every PDFGate node has the standard Dify outputs `text`, `files` and `json`. It also has named outputs, so the next node in a workflow can use an ID without a Code node.

| Tools | Named outputs |
| --- | --- |
| Generate PDF, Compress PDF, Watermark PDF, Protect PDF, Flatten PDF form, Add PDF form fields, Get document | `document_id`, `document_status`, `file_url` |
| Create envelope, Send envelope, Get envelope, Void envelope, Download signed documents | `envelope_id`, `envelope_status` |
| Create recipient | `recipient_id` |
| Extract PDF form data | `form_data` |

The three document outputs are filled when **Output** is set to **Stored document**. They are empty when the result is a PDF file.

## Send a document for signature

A document needs at least one signature field before it can be signed. There are two ways to add one.

When you generate the PDF from HTML, write the field in the HTML and turn on **Enable form fields**.

```html
<p>Signed by the client</p>
<pdfgate-signature-field name="client_signature" pdfgate-role="client"
  style="width: 220px; height: 70px"></pdfgate-signature-field>
```

When you start from an existing PDF, use **Add PDF form fields**. It turns placeholder tags in the text of the PDF, such as `{signature;r:client}`, into fields. It can also place a field at an exact position on a page.

In both cases set **Output** to **Stored document** and pass the `document_id` output of that node to **Create envelope**. Then the steps are the same.

1. **Create envelope** emails each recipient a secure signing link. For one signer, fill in the signer's email and name. The recipient opens the link, confirms their email address with a one-time code and signs in the browser.
2. **Get envelope** returns the status of the envelope and of each recipient. The envelope is `completed` when everyone has signed.
3. **Download signed documents** returns the signed PDF as a file. It can also return the audit log, a PDF that lists who signed and when.

For several signers, give a **Recipients** list instead of the single signer. Each recipient has a `role` that matches the `pdfgate-role` of their fields. Add `signingOrder` when they have to sign one after another.

```json
[
  { "email": "ana@example.com", "name": "Ana Ruiz", "role": "client", "signingOrder": 1 },
  { "email": "sam@example.com", "name": "Sam Lee", "role": "manager", "signingOrder": 2 }
]
```

Create envelope sends real emails, also in the sandbox. A sandbox envelope always expires after five days and its signing links work for one day. Turn off **Send now** to create the envelope first and send it later with **Send envelope**. **Void envelope** cancels an envelope that is not complete yet and tells the recipients who have not signed.

## Limits and errors

When PDFGate answers that too many requests arrived, the plugin waits and sends the request again, up to two times. Any other error from the API is shown in Dify with its status code and message, for example when a document ID does not exist or a document has no fields to sign.

A render can take a while for a large page. The plugin waits up to nine minutes for Generate PDF and up to three minutes for the other tools.

## Privacy

The plugin sends the content you give it to PDFGate and stores nothing itself. See [PRIVACY.md](https://github.com/pdfgate/dify-plugin-pdfgate/blob/main/PRIVACY.md) for the details.

## Source and support

The source code is at [github.com/pdfgate/dify-plugin-pdfgate](https://github.com/pdfgate/dify-plugin-pdfgate) under the MIT license. For questions or problems, open an issue there or write to support@pdfgate.com.

## Need more?

Embedded signing inside your own application, stored signatures for automatic signing and webhooks are part of the PDFGate API but not of this plugin yet. Tell us which one you need and we will add it.
