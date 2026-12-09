CREATE TABLE counterparties (
	counterparty_id SERIAL NOT NULL, 
	lei VARCHAR(20) NOT NULL, 
	legal_name VARCHAR(255) NOT NULL, 
	emir_classification VARCHAR(4) NOT NULL, 
	jurisdiction VARCHAR(2) NOT NULL, 
	is_ccp BOOLEAN NOT NULL, 
	PRIMARY KEY (counterparty_id), 
	UNIQUE (lei)
);

CREATE TABLE instruments (
	instrument_id SERIAL NOT NULL, 
	isin VARCHAR(12), 
	asset_class VARCHAR(2) NOT NULL, 
	cfi_code VARCHAR(6), 
	notional_currency VARCHAR(3) NOT NULL, 
	PRIMARY KEY (instrument_id)
);

CREATE TABLE mifir_transactions (
	transaction_id SERIAL NOT NULL, 
	transaction_reference VARCHAR(52) NOT NULL, 
	instrument_id INTEGER NOT NULL, 
	buyer_id INTEGER NOT NULL, 
	seller_id INTEGER NOT NULL, 
	trading_datetime TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	price NUMERIC(20, 8) NOT NULL, 
	quantity NUMERIC(20, 4) NOT NULL, 
	venue_mic VARCHAR(4) NOT NULL, 
	report_status VARCHAR(4) NOT NULL, 
	PRIMARY KEY (transaction_id), 
	UNIQUE (transaction_reference), 
	FOREIGN KEY(instrument_id) REFERENCES instruments (instrument_id), 
	FOREIGN KEY(buyer_id) REFERENCES counterparties (counterparty_id), 
	FOREIGN KEY(seller_id) REFERENCES counterparties (counterparty_id)
);

CREATE TABLE trade_reports (
	trade_id SERIAL NOT NULL, 
	uti VARCHAR(52) NOT NULL, 
	instrument_id INTEGER NOT NULL, 
	execution_timestamp TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	effective_date DATE NOT NULL, 
	maturity_date DATE, 
	notional_amount NUMERIC(20, 2) NOT NULL, 
	direction VARCHAR(4) NOT NULL, 
	action_type VARCHAR(1) NOT NULL, 
	cleared BOOLEAN NOT NULL, 
	venue_mic VARCHAR(4), 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (trade_id), 
	UNIQUE (uti), 
	FOREIGN KEY(instrument_id) REFERENCES instruments (instrument_id)
);

CREATE TABLE trade_parties (
	trade_party_id SERIAL NOT NULL, 
	trade_id INTEGER NOT NULL, 
	counterparty_id INTEGER NOT NULL, 
	role VARCHAR(16) NOT NULL, 
	PRIMARY KEY (trade_party_id), 
	FOREIGN KEY(trade_id) REFERENCES trade_reports (trade_id), 
	FOREIGN KEY(counterparty_id) REFERENCES counterparties (counterparty_id)
);

CREATE TABLE trade_valuations (
	valuation_id SERIAL NOT NULL, 
	trade_id INTEGER NOT NULL, 
	valuation_date DATE NOT NULL, 
	valuation_amount NUMERIC(20, 2) NOT NULL, 
	valuation_currency VARCHAR(3) NOT NULL, 
	valuation_type VARCHAR(4) NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (valuation_id), 
	FOREIGN KEY(trade_id) REFERENCES trade_reports (trade_id)
);