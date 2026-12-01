# Data protection notes

Doctors are people, so their data is personal data under the GDPR even in a professional context. This project is built the way a commercial analytics team should handle it:

- Pseudonymous IDs only. The HCP master has no names, addresses, phone numbers or emails; the ID mapping would live with the CRM owner, not in analytics.
- Prescription data is at brick level only, as German market data is supplied. No analysis tries to infer what an individual doctor prescribes.
- The adoption ladder is a rep assessment stored in the CRM. Doctors should be informed about this processing (Art. 13/14 GDPR) and it should be kept factual.
- LLM prompts accept an allow-list of pseudonymous fields (`commex.llm.ALLOWED_FIELDS`); anything else raises an error. The compliance check also flags names, phone numbers and emails in generated text.
- Call notes can mention adverse events. Any extraction tool must route them to drug safety, which is why the evaluation counts missed adverse events separately.
- Reports leave the dataset as territory aggregates.
