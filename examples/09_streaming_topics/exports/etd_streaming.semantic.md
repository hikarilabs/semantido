# Semantic Layer

Machine-readable database schema for natural language queries

## Database Entities (4 tables)

### emir.trade-reports
- **Full Name**: emir.trade-reports
- **Primary Key**: report_key
- **Description**: EMIR Refit dual-sided trade reports. Both counterparties report the same UTI; one record per reporting side. EVENT stream.
- **Synonyms**: trade reports, EMIR reports
- **Application Context**: Dual-sided: each contract appears twice (once per reporting side), so COUNT(*) double-counts contracts — use COUNT(DISTINCT uti). 'Counterparty' here is the EMIR-reporting legal entity, identified by LEI — a different concept from the clearing member on etd.clearing-events.
- **Time Dimension**: report_time — primary time axis; use for any per-day/month/quarter aggregation
- **Realizes concepts**: `uti`, `counterparty_emir`, `lei`

#### Columns
- **report_key** (VARCHAR)
  - Composite identity uti|reporting_counterparty_lei.
- **uti** (VARCHAR)
  - Unique Trade Identifier (ISO 23897), shared bilaterally.
  - *Concept*: `uti`
- **reporting_counterparty_lei** (VARCHAR)
  - LEI of the EMIR-reporting counterparty (Refit Table 1 Field 4). The legal party to the contract — not the clearing member.
  - *Concept*: `counterparty_emir`
  - *Synonyms*: counterparty, reporting counterparty, LEI
- **other_counterparty_lei** (VARCHAR)
  - LEI of the other counterparty. Null when not an LEI-identified entity.
  - *Concept*: `lei`
- **action_type** (VARCHAR)
  - EMIR action type: NEWT, MODI, EROR or TERM.
  - *Examples*: NEWT, MODI, EROR, TERM
- **notional** (DECIMAL)
  - Contract notional. Always positive; direction is not on this topic.
  - *Synonyms*: notional, trade size
- **notional_currency** (VARCHAR)
  - ISO 4217 currency of the notional.
- **symbol** (VARCHAR)
  - Exchange product symbol of the underlying.
- **report_time** (TIMESTAMP)
  - Business clock: epoch millis the report was generated.
  - *Secondary time dimension*

---

### etd.clearing-events
- **Full Name**: etd.clearing-events
- **Primary Key**: event_id
- **Description**: C7-style clearing lifecycle events. EVENT stream: aggregate freely.
- **Synonyms**: clearing events, lifecycle events
- **Application Context**: Event stream. The 'counterparty' on this topic is the CLEARING MEMBER, not the EMIR-reporting counterparty. Do not join member codes here to LEIs on emir.trade-reports — they identify different things at different grains.
- **Time Dimension**: event_time — primary time axis; use for any per-day/month/quarter aggregation
- **Realizes concepts**: `uti`, `clearing_member`

#### Columns
- **event_id** (VARCHAR)
  - Clearing-system event identifier.
- **uti** (VARCHAR)
  - Unique Trade Identifier of the affected contract.
  - *Concept*: `uti`
- **event_type** (VARCHAR)
  - NOVATION, GIVE_UP, TAKE_UP, POSITION_NETTING or TRADE_CORRECTION.
  - *Examples*: NOVATION, GIVE_UP, TAKE_UP, POSITION_NETTING, TRADE_CORRECTION
- **counterparty_member** (VARCHAR)
  - The clearing member on this event. The source system labels this 'counterparty'; it is NOT the EMIR-reporting counterparty and is not LEI-identified.
  - *Concept*: `clearing_member`
  - *Synonyms*: counterparty, clearing member, member
- **symbol** (VARCHAR)
  - Exchange product symbol.
- **quantity** (INTEGER)
  - Event quantity in lots. Always positive.
- **account** (VARCHAR)
  - Account type: A (agent/client) or P (principal/house).
- **event_time** (TIMESTAMP)
  - Business clock: epoch millis the clearing system booked the event. Not the Kafka ingestion timestamp.
  - *Secondary time dimension*
  - *Synonyms*: event time, booking time

---

### etd.positions
- **Full Name**: etd.positions
- **Primary Key**: position_key
- **Description**: COMPACTED state topic: netted positions per (member, account, contract). Each record SUPERSEDES the previous one for its key.
- **Concept**: `position_snapshot`
- **Synonyms**: positions, net positions, position state
- **Application Context**: COMPACTED topic. The only valid aggregate is over latest-per-key state: in Lenses SQL, group by position_key and take the max-offset (max _meta.offset) record BEFORE aggregating. A naive SUM(net_quantity) over the topic sums every superseded historical snapshot and double-counts.
- **Time Dimension**: as_of — primary time axis; use for any per-day/month/quarter aggregation
- **Realizes concepts**: `clearing_member`, `net_position`

#### Columns
- **position_key** (VARCHAR)
  - Composite identity member_code|account|contract.
- **member_code** (VARCHAR)
  - Clearing member holding the position.
  - *Concept*: `clearing_member`
- **account** (VARCHAR)
  - Account type: A (agent/client) or P (principal/house).
- **contract** (VARCHAR)
  - Exchange product symbol, e.g. FDAX.
  - *Synonyms*: symbol, product
- **net_quantity** (INTEGER)
  - Signed net lots: positive LONG, negative SHORT. THIS — not execution side — is position direction. 'Who is short FDAX?' means net_quantity < 0 on the latest snapshot per key.
  - *Concept*: `net_position`
  - *Synonyms*: net position, position
  - *Rule*: Signed; do not take ABS() unless the question asks for gross.
  - *Rule*: Read latest-per-key first; never SUM across the compacted history.
- **margin_initial** (DECIMAL)
  - Lenses path `margin.initial`. Initial margin requirement in account currency.
  - *Synonyms*: initial margin, IM
- **margin_variation** (DECIMAL)
  - Lenses path `margin.variation`. Variation margin (daily settlement) in account currency.
  - *Synonyms*: variation margin, VM
- **as_of** (TIMESTAMP)
  - Business clock: epoch millis the snapshot was computed as of. For latest-per-key use the Kafka offset, not this field.
  - *Secondary time dimension*

---

### exchange.executions
- **Full Name**: exchange.executions
- **Primary Key**: execution_id
- **Description**: Exchange executions (fills). EVENT stream: every record is an immutable fact, so aggregates over the full topic are valid.
- **Concept**: `execution`
- **Synonyms**: fills, executions, matches
- **Application Context**: Event stream — COUNT/SUM over the whole topic is correct. A fill is not a position: a BUY fill can reduce a short. Never infer position direction from side.
- **Time Dimension**: exec_time — primary time axis; use for any per-day/month/quarter aggregation
- **Realizes concepts**: `uti`, `clearing_member`

#### Columns
- **execution_id** (VARCHAR)
  - Exchange-assigned fill identifier.
- **uti** (VARCHAR)
  - Unique Trade Identifier of the contract this fill belongs to.
  - *Concept*: `uti`
- **symbol** (VARCHAR)
  - Exchange product symbol, e.g. FDAX, FESX.
- **side** (VARCHAR)
  - BUY or SELL of THIS fill. This is not direction: a BUY can close a short. Position direction lives in etd.positions.net_quantity.
  - *Examples*: BUY, SELL
  - *Synonyms*: buy/sell
- **quantity** (INTEGER)
  - Filled lots, always positive.
- **price** (DECIMAL)
  - Fill price in the product's quote convention.
- **member_code** (VARCHAR)
  - Clearing member that submitted the order.
  - *Concept*: `clearing_member`
- **exec_time** (TIMESTAMP)
  - Business clock: epoch millis when the exchange matched the order. Use THIS for trade-time questions, never the Kafka ingestion timestamp (_meta.timestamp), which only records when the broker received the row.
  - *Secondary time dimension*
  - *Synonyms*: execution time, match time, trade time

---

## Glossary (4 terms)

- **compacted topic**: a Kafka topic where only the latest record per key is retained; aggregate latest-per-key, never the history
- **UTI**: Unique Trade Identifier per ISO 23897, shared bilaterally
- **net position**: signed lots on the latest etd.positions snapshot; positive LONG, negative SHORT
- **_meta.timestamp**: Kafka ingestion time (broker receive); NOT the business event time

## Summary
- **Total Tables**: 4
- **Total Columns**: 33
- **Total Relationships**: 0

## Concepts (7 in scope)

Business concepts realized by this schema. The concept id is the authoritative reference; labels may collide (see Disambiguation).

### `clearing_member` — Counterparty
- **Definition**: The clearing member on a clearing event or position, identified by a member code. Called 'counterparty' in the clearing system, but it is NOT the EMIR-reporting counterparty and is not LEI-identified.
- **Grain**: clearing_member
- **Synonyms**: counterparty, clearing member, member
- **Realized by**: etd.clearing-events.counterparty_member, etd.positions.member_code, exchange.executions.member_code
- **Relation**: distinct from → `counterparty_emir`

### `counterparty_emir` — Counterparty
- **Definition**: EMIR Refit Table 1 Field 4: the reporting counterparty, a legal party to the derivative contract, identified by LEI. The same legal entity may also be a clearing member, but the two roles are distinct concepts.
- **Grain**: legal_entity
- **Synonyms**: counterparty, reporting counterparty
- **Realized by**: emir.trade-reports.reporting_counterparty_lei
- **Relation**: distinct from → `clearing_member`

### `execution` — execution
- **Definition**: An immutable exchange fill. An event: every record is a new fact, so aggregating across the whole stream is valid. A fill is not a position — a BUY fill can reduce a short.
- **Grain**: execution
- **Synonyms**: fill, match
- **Realized by**: exchange.executions
- **Relation**: distinct from → `position_snapshot`

### `lei` — lei
- **Definition**: ISO 17442 Legal Entity Identifier. Identifies a legal entity, not a clearing relationship and not an account.
- **Grain**: legal_entity
- **Synonyms**: LEI, legal entity identifier
- **Realized by**: emir.trade-reports.other_counterparty_lei

### `net_position` — net position
- **Definition**: Signed net lots held on a position snapshot: positive LONG, negative SHORT. This — not execution side — is position direction.
- **Grain**: position_snapshot
- **Synonyms**: net quantity, net position, position
- **Realized by**: etd.positions.net_quantity

### `position_snapshot` — position snapshot
- **Definition**: The netted position state for one (member, account, contract) key at a point in time, published to a COMPACTED topic. Each record supersedes the previous one for its key: only latest-per-key is a position; any aggregate over the full history double-counts.
- **Grain**: position_snapshot
- **Synonyms**: position state, net position snapshot
- **Realized by**: etd.positions
- **Relation**: distinct from → `execution`

### `uti` — uti
- **Definition**: Unique Trade Identifier per ISO 23897. Identifies one derivative contract, shared bilaterally: both counterparties report the same UTI.
- **Grain**: contract
- **Synonyms**: UTI, trade identifier
- **Realized by**: emir.trade-reports.uti, etd.clearing-events.uti, exchange.executions.uti

## Disambiguation

The surface forms below are claimed by more than one distinct concept. Always resolve by concept id, never by label.

### "counterparty" — 2 distinct concepts
- `clearing_member` (etd.clearing-events.counterparty_member, etd.positions.member_code, exchange.executions.member_code): The clearing member on a clearing event or position, identified by a member code. Called 'counterparty' in the clearing system, but it is NOT the EMIR-reporting counterparty and is not LEI-identified.
- `counterparty_emir` (emir.trade-reports.reporting_counterparty_lei): EMIR Refit Table 1 Field 4: the reporting counterparty, a legal party to the derivative contract, identified by LEI. The same legal entity may also be a clearing member, but the two roles are distinct concepts.

Do not treat these as equivalent; do not join or compare their columns as if they carried the same meaning.
