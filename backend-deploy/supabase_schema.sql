-- RentSafe PostgreSQL Schema for Supabase SQL Editor
CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE users (
	email VARCHAR(255) NOT NULL, 
	phone VARCHAR(20), 
	password_hash VARCHAR(255) NOT NULL, 
	role VARCHAR(32) NOT NULL, 
	is_active BOOLEAN NOT NULL, 
	is_verified BOOLEAN NOT NULL, 
	id UUID NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id)
);
CREATE INDEX ix_users_role ON users (role);
CREATE UNIQUE INDEX ix_users_email ON users (email);
CREATE UNIQUE INDEX ix_users_phone ON users (phone);

CREATE TABLE ai_conversations (
	user_id UUID NOT NULL, 
	agent_type VARCHAR(64) NOT NULL, 
	title VARCHAR(200) NOT NULL, 
	id UUID NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE INDEX ix_ai_conversations_agent_type ON ai_conversations (agent_type);
CREATE INDEX ix_ai_conversations_user_id ON ai_conversations (user_id);

CREATE TABLE ai_pending_actions (
	user_id UUID NOT NULL, 
	agent_type VARCHAR(64) NOT NULL, 
	action_type VARCHAR(64) NOT NULL, 
	resource_type VARCHAR(64) NOT NULL, 
	resource_id VARCHAR(64), 
	payload_json JSONB NOT NULL, 
	status VARCHAR(32) NOT NULL, 
	id UUID NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE INDEX ix_ai_pending_actions_user_id ON ai_pending_actions (user_id);
CREATE INDEX ix_ai_pending_actions_status ON ai_pending_actions (status);

CREATE TABLE ai_usage_logs (
	user_id UUID NOT NULL, 
	agent_type VARCHAR(64) NOT NULL, 
	provider VARCHAR(64) NOT NULL, 
	model VARCHAR(128) NOT NULL, 
	prompt_tokens INTEGER NOT NULL, 
	completion_tokens INTEGER NOT NULL, 
	status VARCHAR(32) NOT NULL, 
	id UUID NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE INDEX ix_ai_usage_logs_user_id ON ai_usage_logs (user_id);
CREATE INDEX ix_ai_usage_logs_agent_type ON ai_usage_logs (agent_type);

CREATE TABLE audit_logs (
	actor_id UUID, 
	action VARCHAR(100) NOT NULL, 
	resource_type VARCHAR(64) NOT NULL, 
	resource_id VARCHAR(64), 
	metadata_json JSONB, 
	id UUID NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX ix_audit_logs_resource_type ON audit_logs (resource_type);
CREATE INDEX ix_audit_logs_actor_id ON audit_logs (actor_id);
CREATE INDEX ix_audit_logs_action ON audit_logs (action);
CREATE INDEX ix_audit_logs_resource_id ON audit_logs (resource_id);

CREATE TABLE notifications (
	user_id UUID NOT NULL, 
	title VARCHAR(200) NOT NULL, 
	body TEXT NOT NULL, 
	is_read BOOLEAN NOT NULL, 
	id UUID NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE INDEX ix_notifications_is_read ON notifications (is_read);
CREATE INDEX ix_notifications_user_id ON notifications (user_id);

CREATE TABLE password_reset_tokens (
	user_id UUID NOT NULL, 
	token_hash VARCHAR(128) NOT NULL, 
	expires_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	used_at TIMESTAMP WITH TIME ZONE, 
	id UUID NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE UNIQUE INDEX ix_password_reset_tokens_token_hash ON password_reset_tokens (token_hash);
CREATE INDEX ix_password_reset_tokens_user_id ON password_reset_tokens (user_id);

CREATE TABLE properties (
	owner_id UUID NOT NULL, 
	title VARCHAR(200) NOT NULL, 
	property_type VARCHAR(50) NOT NULL, 
	bhk INTEGER, 
	area_sqft INTEGER, 
	furnishing VARCHAR(32) NOT NULL, 
	verification_status VARCHAR(32) NOT NULL, 
	id UUID NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(owner_id) REFERENCES users (id) ON DELETE RESTRICT
);
CREATE INDEX ix_properties_verification_status ON properties (verification_status);
CREATE INDEX ix_properties_property_type ON properties (property_type);
CREATE INDEX ix_properties_owner_id ON properties (owner_id);

CREATE TABLE user_profiles (
	user_id UUID NOT NULL, 
	full_name VARCHAR(150) NOT NULL, 
	city VARCHAR(100), 
	state VARCHAR(100), 
	kyc_status VARCHAR(32) NOT NULL, 
	id UUID NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (user_id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE INDEX ix_user_profiles_city ON user_profiles (city);
CREATE INDEX ix_user_profiles_state ON user_profiles (state);

CREATE TABLE user_sessions (
	user_id UUID NOT NULL, 
	token_jti VARCHAR(128) NOT NULL, 
	expires_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	revoked_at TIMESTAMP WITH TIME ZONE, 
	user_agent VARCHAR(255), 
	ip_address VARCHAR(64), 
	id UUID NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE UNIQUE INDEX ix_user_sessions_token_jti ON user_sessions (token_jti);
CREATE INDEX ix_user_sessions_user_id ON user_sessions (user_id);

CREATE TABLE vendors (
	owner_id UUID NOT NULL, 
	name VARCHAR(150) NOT NULL, 
	category VARCHAR(32) NOT NULL, 
	phone VARCHAR(20) NOT NULL, 
	city VARCHAR(100), 
	id UUID NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(owner_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE INDEX ix_vendors_category ON vendors (category);
CREATE INDEX ix_vendors_owner_id ON vendors (owner_id);

CREATE TABLE ai_messages (
	conversation_id UUID NOT NULL, 
	role VARCHAR(32) NOT NULL, 
	content TEXT NOT NULL, 
	id UUID NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(conversation_id) REFERENCES ai_conversations (id) ON DELETE CASCADE
);
CREATE INDEX ix_ai_messages_conversation_id ON ai_messages (conversation_id);

CREATE TABLE listings (
	property_id UUID NOT NULL, 
	created_by_id UUID NOT NULL, 
	headline VARCHAR(200) NOT NULL, 
	description TEXT NOT NULL, 
	monthly_rent_paise BIGINT NOT NULL, 
	security_deposit_paise BIGINT NOT NULL, 
	currency VARCHAR(3) NOT NULL, 
	status VARCHAR(32) NOT NULL, 
	is_featured BOOLEAN NOT NULL, 
	id UUID NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(property_id) REFERENCES properties (id) ON DELETE CASCADE, 
	FOREIGN KEY(created_by_id) REFERENCES users (id) ON DELETE RESTRICT
);
CREATE INDEX ix_listings_monthly_rent_paise ON listings (monthly_rent_paise);
CREATE INDEX ix_listings_created_by_id ON listings (created_by_id);
CREATE INDEX ix_listings_property_id ON listings (property_id);
CREATE INDEX ix_listings_status ON listings (status);

CREATE TABLE property_addresses (
	property_id UUID NOT NULL, 
	line1 VARCHAR(255) NOT NULL, 
	locality VARCHAR(120) NOT NULL, 
	city VARCHAR(100) NOT NULL, 
	state VARCHAR(100) NOT NULL, 
	pincode VARCHAR(10) NOT NULL, 
	id UUID NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (property_id), 
	FOREIGN KEY(property_id) REFERENCES properties (id) ON DELETE CASCADE
);
CREATE INDEX ix_property_addresses_locality ON property_addresses (locality);
CREATE INDEX ix_property_addresses_city ON property_addresses (city);
CREATE INDEX ix_property_addresses_pincode ON property_addresses (pincode);
CREATE INDEX ix_property_addresses_state ON property_addresses (state);

CREATE TABLE tenancies (
	property_id UUID NOT NULL, 
	landlord_id UUID NOT NULL, 
	tenant_id UUID NOT NULL, 
	start_date DATE NOT NULL, 
	end_date DATE NOT NULL, 
	monthly_rent_paise BIGINT NOT NULL, 
	security_deposit_paise BIGINT NOT NULL, 
	currency VARCHAR(3) NOT NULL, 
	status VARCHAR(32) NOT NULL, 
	id UUID NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(property_id) REFERENCES properties (id) ON DELETE RESTRICT, 
	FOREIGN KEY(landlord_id) REFERENCES users (id) ON DELETE RESTRICT, 
	FOREIGN KEY(tenant_id) REFERENCES users (id) ON DELETE RESTRICT
);
CREATE INDEX ix_tenancies_landlord_id ON tenancies (landlord_id);
CREATE INDEX ix_tenancies_status ON tenancies (status);
CREATE INDEX ix_tenancies_property_id ON tenancies (property_id);
CREATE INDEX ix_tenancies_tenant_id ON tenancies (tenant_id);

CREATE TABLE agreements (
	tenancy_id UUID NOT NULL, 
	current_version INTEGER NOT NULL, 
	state_jurisdiction VARCHAR(100) NOT NULL, 
	compliance_note TEXT NOT NULL, 
	status VARCHAR(32) NOT NULL, 
	id UUID NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(tenancy_id) REFERENCES tenancies (id) ON DELETE CASCADE
);
CREATE INDEX ix_agreements_tenancy_id ON agreements (tenancy_id);
CREATE INDEX ix_agreements_status ON agreements (status);

CREATE TABLE conversations (
	listing_id UUID, 
	subject VARCHAR(200) NOT NULL, 
	id UUID NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(listing_id) REFERENCES listings (id) ON DELETE SET NULL
);
CREATE INDEX ix_conversations_listing_id ON conversations (listing_id);

CREATE TABLE deposits (
	tenancy_id UUID NOT NULL, 
	held_amount_paise BIGINT NOT NULL, 
	currency VARCHAR(3) NOT NULL, 
	status VARCHAR(32) NOT NULL, 
	id UUID NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (tenancy_id), 
	FOREIGN KEY(tenancy_id) REFERENCES tenancies (id) ON DELETE RESTRICT
);
CREATE INDEX ix_deposits_status ON deposits (status);

CREATE TABLE enquiries (
	listing_id UUID NOT NULL, 
	property_id UUID NOT NULL, 
	tenant_id UUID NOT NULL, 
	recipient_id UUID NOT NULL, 
	message TEXT NOT NULL, 
	status VARCHAR(32) NOT NULL, 
	id UUID NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(listing_id) REFERENCES listings (id) ON DELETE CASCADE, 
	FOREIGN KEY(property_id) REFERENCES properties (id) ON DELETE CASCADE, 
	FOREIGN KEY(tenant_id) REFERENCES users (id) ON DELETE CASCADE, 
	FOREIGN KEY(recipient_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE INDEX ix_enquiries_status ON enquiries (status);
CREATE INDEX ix_enquiries_recipient_id ON enquiries (recipient_id);
CREATE INDEX ix_enquiries_property_id ON enquiries (property_id);
CREATE INDEX ix_enquiries_listing_id ON enquiries (listing_id);
CREATE INDEX ix_enquiries_tenant_id ON enquiries (tenant_id);

CREATE TABLE inspections (
	tenancy_id UUID NOT NULL, 
	conducted_by_id UUID NOT NULL, 
	inspection_type VARCHAR(32) NOT NULL, 
	status VARCHAR(32) NOT NULL, 
	summary TEXT NOT NULL, 
	id UUID NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(tenancy_id) REFERENCES tenancies (id) ON DELETE CASCADE, 
	FOREIGN KEY(conducted_by_id) REFERENCES users (id) ON DELETE RESTRICT
);
CREATE INDEX ix_inspections_inspection_type ON inspections (inspection_type);
CREATE INDEX ix_inspections_status ON inspections (status);
CREATE INDEX ix_inspections_tenancy_id ON inspections (tenancy_id);

CREATE TABLE maintenance_requests (
	tenancy_id UUID NOT NULL, 
	property_id UUID NOT NULL, 
	reported_by_id UUID NOT NULL, 
	title VARCHAR(200) NOT NULL, 
	description TEXT NOT NULL, 
	category VARCHAR(32) NOT NULL, 
	priority VARCHAR(32) NOT NULL, 
	status VARCHAR(32) NOT NULL, 
	id UUID NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(tenancy_id) REFERENCES tenancies (id) ON DELETE CASCADE, 
	FOREIGN KEY(property_id) REFERENCES properties (id) ON DELETE CASCADE, 
	FOREIGN KEY(reported_by_id) REFERENCES users (id) ON DELETE RESTRICT
);
CREATE INDEX ix_maintenance_requests_property_id ON maintenance_requests (property_id);
CREATE INDEX ix_maintenance_requests_tenancy_id ON maintenance_requests (tenancy_id);
CREATE INDEX ix_maintenance_requests_priority ON maintenance_requests (priority);
CREATE INDEX ix_maintenance_requests_reported_by_id ON maintenance_requests (reported_by_id);
CREATE INDEX ix_maintenance_requests_category ON maintenance_requests (category);
CREATE INDEX ix_maintenance_requests_status ON maintenance_requests (status);

CREATE TABLE payments (
	tenancy_id UUID NOT NULL, 
	payer_id UUID NOT NULL, 
	amount_paise BIGINT NOT NULL, 
	currency VARCHAR(3) NOT NULL, 
	idempotency_key VARCHAR(128) NOT NULL, 
	status VARCHAR(32) NOT NULL, 
	id UUID NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(tenancy_id) REFERENCES tenancies (id) ON DELETE RESTRICT, 
	FOREIGN KEY(payer_id) REFERENCES users (id) ON DELETE RESTRICT, 
	UNIQUE (idempotency_key)
);
CREATE INDEX ix_payments_tenancy_id ON payments (tenancy_id);
CREATE INDEX ix_payments_status ON payments (status);
CREATE INDEX ix_payments_payer_id ON payments (payer_id);

CREATE TABLE property_visits (
	listing_id UUID NOT NULL, 
	property_id UUID NOT NULL, 
	tenant_id UUID NOT NULL, 
	host_id UUID NOT NULL, 
	scheduled_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	visit_type VARCHAR(32) NOT NULL, 
	status VARCHAR(32) NOT NULL, 
	notes TEXT, 
	id UUID NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(listing_id) REFERENCES listings (id) ON DELETE CASCADE, 
	FOREIGN KEY(property_id) REFERENCES properties (id) ON DELETE CASCADE, 
	FOREIGN KEY(tenant_id) REFERENCES users (id) ON DELETE CASCADE, 
	FOREIGN KEY(host_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE INDEX ix_property_visits_status ON property_visits (status);
CREATE INDEX ix_property_visits_host_id ON property_visits (host_id);
CREATE INDEX ix_property_visits_property_id ON property_visits (property_id);
CREATE INDEX ix_property_visits_listing_id ON property_visits (listing_id);
CREATE INDEX ix_property_visits_tenant_id ON property_visits (tenant_id);

CREATE TABLE rent_schedules (
	tenancy_id UUID NOT NULL, 
	due_date DATE NOT NULL, 
	amount_paise BIGINT NOT NULL, 
	currency VARCHAR(3) NOT NULL, 
	status VARCHAR(32) NOT NULL, 
	id UUID NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(tenancy_id) REFERENCES tenancies (id) ON DELETE CASCADE
);
CREATE INDEX ix_rent_schedules_due_date ON rent_schedules (due_date);
CREATE INDEX ix_rent_schedules_tenancy_id ON rent_schedules (tenancy_id);
CREATE INDEX ix_rent_schedules_status ON rent_schedules (status);

CREATE TABLE rental_applications (
	listing_id UUID NOT NULL, 
	property_id UUID NOT NULL, 
	tenant_id UUID NOT NULL, 
	landlord_id UUID NOT NULL, 
	move_in_date DATE NOT NULL, 
	lease_months INTEGER NOT NULL, 
	occupants_count INTEGER NOT NULL, 
	employment_status VARCHAR(64) NOT NULL, 
	monthly_income_paise BIGINT NOT NULL, 
	proposed_rent_paise BIGINT NOT NULL, 
	currency VARCHAR(3) NOT NULL, 
	notes TEXT, 
	status VARCHAR(32) NOT NULL, 
	id UUID NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(listing_id) REFERENCES listings (id) ON DELETE CASCADE, 
	FOREIGN KEY(property_id) REFERENCES properties (id) ON DELETE CASCADE, 
	FOREIGN KEY(tenant_id) REFERENCES users (id) ON DELETE CASCADE, 
	FOREIGN KEY(landlord_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE INDEX ix_rental_applications_landlord_id ON rental_applications (landlord_id);
CREATE INDEX ix_rental_applications_tenant_id ON rental_applications (tenant_id);
CREATE INDEX ix_rental_applications_property_id ON rental_applications (property_id);
CREATE INDEX ix_rental_applications_status ON rental_applications (status);
CREATE INDEX ix_rental_applications_listing_id ON rental_applications (listing_id);

CREATE TABLE saved_listings (
	user_id UUID NOT NULL, 
	listing_id UUID NOT NULL, 
	id UUID NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
	FOREIGN KEY(listing_id) REFERENCES listings (id) ON DELETE CASCADE
);
CREATE INDEX ix_saved_listings_listing_id ON saved_listings (listing_id);
CREATE INDEX ix_saved_listings_user_id ON saved_listings (user_id);

CREATE TABLE agreement_versions (
	agreement_id UUID NOT NULL, 
	version_number INTEGER NOT NULL, 
	created_by_id UUID NOT NULL, 
	summary VARCHAR(255) NOT NULL, 
	id UUID NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(agreement_id) REFERENCES agreements (id) ON DELETE CASCADE, 
	FOREIGN KEY(created_by_id) REFERENCES users (id) ON DELETE RESTRICT
);
CREATE INDEX ix_agreement_versions_agreement_id ON agreement_versions (agreement_id);

CREATE TABLE application_reviews (
	application_id UUID NOT NULL, 
	reviewer_id UUID NOT NULL, 
	decision VARCHAR(32) NOT NULL, 
	notes TEXT, 
	id UUID NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(application_id) REFERENCES rental_applications (id) ON DELETE CASCADE, 
	FOREIGN KEY(reviewer_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE INDEX ix_application_reviews_application_id ON application_reviews (application_id);
CREATE INDEX ix_application_reviews_reviewer_id ON application_reviews (reviewer_id);

CREATE TABLE conversation_participants (
	conversation_id UUID NOT NULL, 
	user_id UUID NOT NULL, 
	id UUID NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(conversation_id) REFERENCES conversations (id) ON DELETE CASCADE, 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE INDEX ix_conversation_participants_conversation_id ON conversation_participants (conversation_id);
CREATE INDEX ix_conversation_participants_user_id ON conversation_participants (user_id);

CREATE TABLE deposit_transactions (
	deposit_id UUID NOT NULL, 
	tx_type VARCHAR(32) NOT NULL, 
	amount_paise BIGINT NOT NULL, 
	currency VARCHAR(3) NOT NULL, 
	description VARCHAR(255) NOT NULL, 
	id UUID NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(deposit_id) REFERENCES deposits (id) ON DELETE CASCADE
);
CREATE INDEX ix_deposit_transactions_deposit_id ON deposit_transactions (deposit_id);

CREATE TABLE inspection_acknowledgements (
	inspection_id UUID NOT NULL, 
	user_id UUID NOT NULL, 
	acknowledged_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	notes TEXT, 
	id UUID NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(inspection_id) REFERENCES inspections (id) ON DELETE CASCADE, 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE INDEX ix_inspection_acknowledgements_user_id ON inspection_acknowledgements (user_id);
CREATE INDEX ix_inspection_acknowledgements_inspection_id ON inspection_acknowledgements (inspection_id);

CREATE TABLE inspection_items (
	inspection_id UUID NOT NULL, 
	room_name VARCHAR(100) NOT NULL, 
	item_name VARCHAR(120) NOT NULL, 
	condition VARCHAR(32) NOT NULL, 
	notes TEXT, 
	id UUID NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(inspection_id) REFERENCES inspections (id) ON DELETE CASCADE
);
CREATE INDEX ix_inspection_items_inspection_id ON inspection_items (inspection_id);

CREATE TABLE maintenance_updates (
	request_id UUID NOT NULL, 
	author_id UUID NOT NULL, 
	message TEXT NOT NULL, 
	status_snapshot VARCHAR(32) NOT NULL, 
	id UUID NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(request_id) REFERENCES maintenance_requests (id) ON DELETE CASCADE, 
	FOREIGN KEY(author_id) REFERENCES users (id) ON DELETE RESTRICT
);
CREATE INDEX ix_maintenance_updates_request_id ON maintenance_updates (request_id);

CREATE TABLE messages (
	conversation_id UUID NOT NULL, 
	sender_id UUID NOT NULL, 
	body TEXT NOT NULL, 
	id UUID NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(conversation_id) REFERENCES conversations (id) ON DELETE CASCADE, 
	FOREIGN KEY(sender_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE INDEX ix_messages_conversation_id ON messages (conversation_id);
CREATE INDEX ix_messages_sender_id ON messages (sender_id);

CREATE TABLE settlements (
	tenancy_id UUID NOT NULL, 
	deposit_id UUID NOT NULL, 
	gross_deposit_paise BIGINT NOT NULL, 
	total_deductions_paise BIGINT NOT NULL, 
	refundable_amount_paise BIGINT NOT NULL, 
	currency VARCHAR(3) NOT NULL, 
	status VARCHAR(32) NOT NULL, 
	id UUID NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (tenancy_id), 
	FOREIGN KEY(tenancy_id) REFERENCES tenancies (id) ON DELETE RESTRICT, 
	FOREIGN KEY(deposit_id) REFERENCES deposits (id) ON DELETE RESTRICT
);
CREATE INDEX ix_settlements_status ON settlements (status);
CREATE INDEX ix_settlements_deposit_id ON settlements (deposit_id);

CREATE TABLE work_orders (
	request_id UUID NOT NULL, 
	vendor_id UUID NOT NULL, 
	assigned_by_id UUID NOT NULL, 
	estimated_cost_paise BIGINT NOT NULL, 
	actual_cost_paise BIGINT, 
	currency VARCHAR(3) NOT NULL, 
	status VARCHAR(32) NOT NULL, 
	notes TEXT, 
	id UUID NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(request_id) REFERENCES maintenance_requests (id) ON DELETE CASCADE, 
	FOREIGN KEY(vendor_id) REFERENCES vendors (id) ON DELETE RESTRICT, 
	FOREIGN KEY(assigned_by_id) REFERENCES users (id) ON DELETE RESTRICT
);
CREATE INDEX ix_work_orders_vendor_id ON work_orders (vendor_id);
CREATE INDEX ix_work_orders_request_id ON work_orders (request_id);
CREATE INDEX ix_work_orders_status ON work_orders (status);

CREATE TABLE agreement_approvals (
	version_id UUID NOT NULL, 
	user_id UUID NOT NULL, 
	role VARCHAR(32) NOT NULL, 
	approved_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	id UUID NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(version_id) REFERENCES agreement_versions (id) ON DELETE CASCADE, 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE INDEX ix_agreement_approvals_user_id ON agreement_approvals (user_id);
CREATE INDEX ix_agreement_approvals_version_id ON agreement_approvals (version_id);

CREATE TABLE agreement_clauses (
	version_id UUID NOT NULL, 
	clause_order INTEGER NOT NULL, 
	title VARCHAR(200) NOT NULL, 
	body TEXT NOT NULL, 
	id UUID NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(version_id) REFERENCES agreement_versions (id) ON DELETE CASCADE
);
CREATE INDEX ix_agreement_clauses_version_id ON agreement_clauses (version_id);

CREATE TABLE settlement_items (
	settlement_id UUID NOT NULL, 
	title VARCHAR(200) NOT NULL, 
	category VARCHAR(32) NOT NULL, 
	amount_paise BIGINT NOT NULL, 
	notes TEXT, 
	id UUID NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(settlement_id) REFERENCES settlements (id) ON DELETE CASCADE
);
CREATE INDEX ix_settlement_items_settlement_id ON settlement_items (settlement_id);
