# Agentic data extraction: design

Part of the Onesi data blueprint. This is how a customer's own systems (SAP PM, Maximo and others, or CSV exports) are read and copied into the Onesi schema. The Onesi schema follows ISO 14224's structure but uses our own schema and wording. ISO 14224 is copyrighted, so we do not copy its tables or definitions; short codes stay equal to ISO's only so data that is already coded that way maps cleanly.

## Goal

For each new customer, an agent:
1. connects with read-only credentials to whatever the customer exposes;
2. finds the equipment hierarchy, failure catalogs, notification and work order history, BOMs and stock;
3. copies this into our schema, together with lineage for every record.

People only review what the agent is unsure about.

## Step 0: triage, for every source

Before anything else, each source (an API entity, a spreadsheet, a PDF) gets a cheap `Fingerprint`: its kind, columns, whether a mapping spec has already been approved for it, whether it is one of our own templates, page count, the share of pages with a real text layer, section titles, and free-text columns.

- **Rules first.** Our own import templates, and exports or API entities that match an approved mapping spec and have no free text, go straight to the deterministic path. No model is called.
- **Then the triage agent.** It reads only the fingerprint, never the whole source. It returns a path (deterministic or agentic) and the parts of the database the source feeds. A PDF is routed section by section, because one vendor data book can hold a datasheet (specs), a parts list (parts), troubleshooting tables (failure knowledge) and procedures (task templates).
- **Guard rules after the agent.** These hold whatever the agent says:
  - a mostly scanned PDF always goes to OCR and then the agent;
  - free-text columns always get free-text coding;
  - if any section needs the agent, the whole source takes the agentic path;
  - unknown destinations or paths are rejected.

Both paths end in the same place: uncertain and safety-related rows go to review, then everything is saved into that equipment's tree. Code: `backend/extraction/triage.py`.

## The extraction agent's loop (API and database sources)

```
connect -> discover -> profile -> propose mappings -> review -> run (deterministic) -> watch for drift
              ^                                                                            |
              +------------------------- new codes or fields found ------------------------+
```

1. **Connect.** A connection is created per customer and system. It holds the base URL, an allowlist of hosts, and read-only credentials kept in that customer's vault (a display-only SAP technical user, or a read-only Maximo API key or security group). The agent's HTTP goes through `ReadOnlyHttp`, which only sends GET or HEAD to the allowed hosts.
2. **Discover.** The agent lists what exists:
   - SAP OData `$metadata` (S/4HANA APIs such as maintenance notification, maintenance order, equipment and functional location);
   - for older SAP ECC: BAPI or RFC reads, or table exports (QMEL, QMFE, QMUR, QMMA, QPCD and QPCT, EQUI, IFLOT);
   - Maximo REST/OSLC object structures (assets, work orders, and the failure tables FAILURECODE, FAILURELIST, FAILUREREPORT);
   - or a folder of CSV files.

   It writes a **source map**: which entity holds which of our concepts. A person confirms the scope once.
3. **Profile.** The agent samples each entity, then runs `profile_codes` on every coded field. This shows code frequencies, the share of blank and catch-all codes ("other", "misc", "99", "ZZZ"), and how much free text there is. Fields that are mostly catch-all codes are marked as needing free-text coding.
4. **Propose mappings.**
   - **Field mappings:** their field to our field, written into a versioned mapping spec.
   - **Code mappings:** one `CodeMapProposal` per customer code. Each has a target field and code, a confidence, a rationale and example records. Default targets are in `catalogs.py`:

     | Source | Lands in |
     |---|---|
     | SAP object part (B) | maintainable item |
     | SAP damage (C) | observed failure or mechanism (SAP damage codes often mix the two) |
     | SAP cause (5) | cause |
     | SAP activity and task (A, 2) | maintenance activity |
     | Maximo failure class | equipment class |
     | Maximo problem | observed failure |
     | Maximo cause | mechanism or cause |
     | Maximo remedy | maintenance activity |
5. **Review.** `route()` decides what needs a person:

   | Proposal | Result |
   |---|---|
   | Confidence 0.90 or more | Accepted, with a sample audited later |
   | Confidence 0.40 to 0.90 | Sent to a person |
   | Anything safety-related, whatever its confidence | Sent to a person |
   | Catch-all source code, no target code, or confidence under 0.40 | Rejected. Those records go to free-text coding instead |
6. **Run.** The approved `MappingSpec` is applied by plain code to the full history, which can be millions of records: cheap, repeatable, and re-runnable when a mapping is corrected. Records with blank or catch-all codes get free-text coding: one bounded LLM call per record, with a fixed output schema and a confidence. Low-confidence results go to the same review queue.
7. **Watch for drift.** Scheduled delta syncs use change timestamps. When new codes, fields or entities appear, the agent profiles them again and proposes mappings.

## Why the agent proposes mappings instead of coding every record itself

Volume and trust. A customer can have hundreds of thousands of notifications. An agent studying samples and writing a mapping spec costs a fixed amount per customer, gives the same answer every run, is auditable line by line, and can be corrected once and re-applied. The pipeline is still agentic end to end: the agent decides what to read, how to map it, and what to ask a person. It just hands bulk copying to code it has configured.

## Lineage, privacy and isolation

- Every record carries a `Lineage`:
  - tenant;
  - source system;
  - entity;
  - source key (notification or work order number);
  - extraction time;
  - run id;
  - mapping spec version.

  Every coded field carries a `FieldCoding`: value, method (rule, llm, human or none), confidence, and which mapping entry, model and prompt version, or reviewer produced it.
- Raw extracts are kept in the customer's encrypted staging bucket, so any run can be replayed or re-mapped.
- One worker per customer per run. Credentials come only from that customer's vault. The agent never carries context or memory between customers, and mappings from one customer are never used as examples for another.
- LLM calls use a zero-retention, no-training provider setting.
- The agent's tools are read-only by construction. It has no write tool against the customer's system. Write-back (closing work orders) is a separate, later feature with its own credentials and an explicit customer opt-in.

## Effect on offline small models

None at run time. Coding, mapping and free-text interpretation all happen here, in the cloud, with a capable model. Devices only receive the reviewed, coded result in our schema.

## Code in this repo

- `backend/extraction/readonly.py`: GET- and HEAD-only HTTP wrapper with a host allowlist.
- `backend/extraction/connectors.py`: the connector protocol (these become the agent's tools) and the CSV fallback connector.
- `backend/extraction/profile.py`: code usage profiling and catch-all detection.
- `backend/extraction/catalogs.py`: default landing fields for SAP catalogs and the Maximo failure hierarchy.
- `backend/extraction/mapping.py`: proposals, routing thresholds, and a mapping spec applied with lineage.
- `backend/extraction/lineage.py`: lineage records.
- `backend/extraction/triage.py`: fingerprint, rule decisions, the triage agent interface, and the guard rules.

## Next

- The agent loop itself: tool-use orchestration over these tools, with prompts for discovery and mapping.
- An SAP OData connector and a Maximo REST connector, built on `ReadOnlyHttp`.
- The free-text coder.
- The review screen.
- Persisting proposals and specs in the knowledge schema.
