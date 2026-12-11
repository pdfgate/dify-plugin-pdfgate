# Privacy Policy

This document describes what the PDFGate plugin for Dify does with data. The plugin is published by PDFGate and connects a Dify workspace to the PDFGate API.

## What the plugin collects

The plugin itself collects nothing. It has no storage of its own, writes no logs with your content and sends no analytics or usage data to PDFGate or to anyone else.

## What the plugin sends to PDFGate

The plugin sends data only when one of its tools runs, and only to the PDFGate API at `api.pdfgate.com` (production keys) or `api-sandbox.pdfgate.com` (sandbox keys). Every request travels over HTTPS.

Depending on the tool, a request contains the following.

- **Your PDFGate API key**, in the request header. Dify stores the key encrypted with the plugin credentials. The plugin never writes it to an output or an error message.
- **Document content**. This is the HTML or the web page address you ask to convert, the PDF files and watermark images you pass to a tool, and the settings of the tool, such as a watermark text or the names of form fields.
- **Passwords for PDF protection**. The Protect PDF tool sends the passwords you choose so PDFGate can encrypt the file with them.
- **Personal data of signers**. The signature tools send the name and email address of each recipient, the name of the requester and, when you give one, the reason for voiding an envelope. The Create recipient tool sends a name and an email address.

Documents can contain personal data of any kind, because their content is yours. The plugin does not read or change that content. It passes it on to PDFGate as it is.

## What PDFGate does with it

PDFGate processes the data to carry out the request. It renders or changes the PDF and returns the result to Dify.

- **File storage**. Whether PDFGate keeps a generated or processed file, and for how long, depends on the file storage setting of your PDFGate account. With storage turned off, the file is returned and not kept.
- **Signatures**. For an envelope, PDFGate stores the document, the recipients and the progress of the signing. It sends emails to the recipients with their signing link. When a recipient signs, PDFGate records the signature, the time, and technical details of the signing session such as the IP address, in the audit log of the document.
- **Deletion**. You can delete documents, envelopes and recipients through the PDFGate API.

PDFGate handles all of this data under its own policies.

- [PDFGate Privacy Policy](https://pdfgate.com/privacy-policy)
- [PDFGate Data Processing Agreement](https://pdfgate.com/data-processing-agreement)

## Other third parties

The plugin contacts no service other than PDFGate. Files that a tool receives from a Dify workflow are read from your own Dify instance.

## Contact

Questions about this policy can be sent to support@pdfgate.com.
