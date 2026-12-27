--
-- PostgreSQL database dump
--

\restrict wnJBHlpFIRWoHXbzPQjD7WXb3qmp35hLZX2lcIoI8nCKq5E3Huo8Xu0IYcyAfNK

-- Dumped from database version 18.6
-- Dumped by pg_dump version 18.6

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET transaction_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: analytics_demandforecastrecord; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.analytics_demandforecastrecord (
    id uuid NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    reference_bank_code character varying(64) NOT NULL,
    blood_group character varying(20) NOT NULL,
    component_code character varying(40) NOT NULL,
    horizon_days integer NOT NULL,
    reference_date date,
    data_source character varying(48) NOT NULL,
    predicted_total_units double precision NOT NULL,
    mean_daily_demand double precision NOT NULL,
    surge_risk_detected boolean NOT NULL,
    daily_predictions jsonb NOT NULL,
    blood_bank_id uuid,
    created_by_id uuid,
    model_version_id uuid,
    CONSTRAINT analytics_demandforecastrecord_horizon_days_check CHECK ((horizon_days >= 0))
);


ALTER TABLE public.analytics_demandforecastrecord OWNER TO postgres;

--
-- Name: analytics_dssrecommendationrecord; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.analytics_dssrecommendationrecord (
    id uuid NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    blood_group character varying(20) NOT NULL,
    component_code character varying(40) NOT NULL,
    units_requested integer NOT NULL,
    supplying_available_units integer CONSTRAINT analytics_dssrecommendationr_supplying_available_units_not_null NOT NULL,
    supplying_forecast_demand double precision CONSTRAINT analytics_dssrecommendationr_supplying_forecast_demand_not_null NOT NULL,
    supplying_shareable_surplus integer CONSTRAINT analytics_dssrecommendation_supplying_shareable_surplu_not_null NOT NULL,
    distance_km double precision NOT NULL,
    estimated_transit_hours double precision CONSTRAINT analytics_dssrecommendationrec_estimated_transit_hours_not_null NOT NULL,
    compatibility_type character varying(32) NOT NULL,
    composite_tfi_score double precision NOT NULL,
    scores jsonb NOT NULL,
    explanation_text text NOT NULL,
    is_safe_recommended boolean NOT NULL,
    forecast_record_id uuid,
    requesting_bank_id uuid NOT NULL,
    shortage_report_id uuid,
    supplying_bank_id uuid NOT NULL,
    model_version_id uuid,
    CONSTRAINT analytics_dssrecommendationreco_supplying_available_units_check CHECK ((supplying_available_units >= 0)),
    CONSTRAINT analytics_dssrecommendationrecord_units_requested_check CHECK ((units_requested >= 0))
);


ALTER TABLE public.analytics_dssrecommendationrecord OWNER TO postgres;

--
-- Name: analytics_federatedclientparticipation; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.analytics_federatedclientparticipation (
    id uuid NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    client_id character varying(64) NOT NULL,
    bank_name character varying(150) NOT NULL,
    participated boolean NOT NULL,
    failure_reason text NOT NULL,
    num_examples integer NOT NULL,
    train_loss double precision,
    eval_loss double precision,
    val_mae double precision,
    bytes_sent bigint NOT NULL,
    bytes_received bigint NOT NULL,
    parameter_delta_l2_norm double precision CONSTRAINT analytics_federatedclientparti_parameter_delta_l2_norm_not_null NOT NULL,
    payload_sha256 character varying(64) NOT NULL,
    round_record_id uuid NOT NULL,
    CONSTRAINT analytics_federatedclientparticipation_num_examples_check CHECK ((num_examples >= 0))
);


ALTER TABLE public.analytics_federatedclientparticipation OWNER TO postgres;

--
-- Name: analytics_federatedexperimentrun; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.analytics_federatedexperimentrun (
    id uuid NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    experiment_name character varying(140) NOT NULL,
    model_type character varying(32) NOT NULL,
    num_rounds integer NOT NULL,
    local_epochs integer NOT NULL,
    learning_rate double precision NOT NULL,
    random_seed integer NOT NULL,
    dropout_enabled boolean NOT NULL,
    total_clients_configured integer CONSTRAINT analytics_federatedexperiment_total_clients_configured_not_null NOT NULL,
    total_communication_bytes bigint CONSTRAINT analytics_federatedexperimen_total_communication_bytes_not_null NOT NULL,
    raw_dataset_bytes bigint NOT NULL,
    total_duration_seconds double precision CONSTRAINT analytics_federatedexperimentru_total_duration_seconds_not_null NOT NULL,
    final_metrics jsonb NOT NULL,
    privacy_note text NOT NULL,
    execution_mode character varying(64) NOT NULL,
    status character varying(20) NOT NULL,
    global_model_version_id uuid,
    CONSTRAINT analytics_federatedexperimentrun_local_epochs_check CHECK ((local_epochs >= 0)),
    CONSTRAINT analytics_federatedexperimentrun_num_rounds_check CHECK ((num_rounds >= 0)),
    CONSTRAINT analytics_federatedexperimentrun_total_clients_configured_check CHECK ((total_clients_configured >= 0))
);


ALTER TABLE public.analytics_federatedexperimentrun OWNER TO postgres;

--
-- Name: analytics_federatedroundrecord; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.analytics_federatedroundrecord (
    id uuid NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    round_number integer NOT NULL,
    participating_clients jsonb NOT NULL,
    dropped_clients jsonb NOT NULL,
    aggregated_train_loss double precision,
    fed_val_loss double precision,
    fed_val_mae double precision,
    fed_val_rmse double precision,
    fed_val_wape double precision,
    global_test_loss double precision,
    global_test_mae double precision,
    global_test_rmse double precision,
    global_test_wape double precision,
    parameter_delta_l2_norm double precision NOT NULL,
    global_weights_sha256 character varying(64) NOT NULL,
    round_bytes bigint NOT NULL,
    cumulative_bytes bigint NOT NULL,
    duration_seconds double precision NOT NULL,
    experiment_run_id uuid NOT NULL,
    CONSTRAINT analytics_federatedroundrecord_round_number_check CHECK ((round_number >= 0))
);


ALTER TABLE public.analytics_federatedroundrecord OWNER TO postgres;

--
-- Name: analytics_forecastevaluationmetric; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.analytics_forecastevaluationmetric (
    id uuid NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    horizon_days integer NOT NULL,
    eval_split character varying(40) NOT NULL,
    mae double precision NOT NULL,
    rmse double precision NOT NULL,
    mape_percent double precision,
    mape_valid_count integer NOT NULL,
    wape_percent double precision NOT NULL,
    r2_score double precision,
    sample_count integer NOT NULL,
    per_step_metrics jsonb NOT NULL,
    notes text NOT NULL,
    experiment_run_id uuid,
    model_version_id uuid NOT NULL,
    CONSTRAINT analytics_forecastevaluationmetric_horizon_days_check CHECK ((horizon_days >= 0)),
    CONSTRAINT analytics_forecastevaluationmetric_mape_valid_count_check CHECK ((mape_valid_count >= 0)),
    CONSTRAINT analytics_forecastevaluationmetric_sample_count_check CHECK ((sample_count >= 0))
);


ALTER TABLE public.analytics_forecastevaluationmetric OWNER TO postgres;

--
-- Name: analytics_inventoryauditsummary; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.analytics_inventoryauditsummary (
    id uuid NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    date date NOT NULL,
    total_units_in_stock integer NOT NULL,
    units_collected integer NOT NULL,
    units_issued integer NOT NULL,
    units_expired integer NOT NULL,
    units_transferred integer NOT NULL,
    blood_bank_id uuid NOT NULL,
    CONSTRAINT analytics_inventoryauditsummary_total_units_in_stock_check CHECK ((total_units_in_stock >= 0)),
    CONSTRAINT analytics_inventoryauditsummary_units_collected_check CHECK ((units_collected >= 0)),
    CONSTRAINT analytics_inventoryauditsummary_units_expired_check CHECK ((units_expired >= 0)),
    CONSTRAINT analytics_inventoryauditsummary_units_issued_check CHECK ((units_issued >= 0)),
    CONSTRAINT analytics_inventoryauditsummary_units_transferred_check CHECK ((units_transferred >= 0))
);


ALTER TABLE public.analytics_inventoryauditsummary OWNER TO postgres;

--
-- Name: analytics_mlmodelversion; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.analytics_mlmodelversion (
    id uuid NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    name character varying(120) NOT NULL,
    model_type character varying(32) NOT NULL,
    version_tag character varying(64) NOT NULL,
    architecture character varying(100) NOT NULL,
    artifact_path character varying(255) NOT NULL,
    artifact_sha256 character varying(64) NOT NULL,
    input_dim integer NOT NULL,
    output_dim integer NOT NULL,
    random_seed integer,
    dataset_label character varying(32) NOT NULL,
    hyperparameters jsonb NOT NULL,
    metrics jsonb NOT NULL,
    is_active boolean NOT NULL,
    trained_at timestamp with time zone,
    CONSTRAINT analytics_mlmodelversion_input_dim_check CHECK ((input_dim >= 0)),
    CONSTRAINT analytics_mlmodelversion_output_dim_check CHECK ((output_dim >= 0))
);


ALTER TABLE public.analytics_mlmodelversion OWNER TO postgres;

--
-- Name: analytics_shapexplanationlog; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.analytics_shapexplanationlog (
    id uuid NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    explainer_type character varying(48) NOT NULL,
    blood_bank_ref character varying(64) NOT NULL,
    blood_group character varying(20) NOT NULL,
    component_code character varying(40) NOT NULL,
    horizon_day integer NOT NULL,
    base_value double precision NOT NULL,
    predicted_value double precision NOT NULL,
    efficiency_axiom_verified boolean NOT NULL,
    efficiency_error double precision NOT NULL,
    top_features jsonb NOT NULL,
    scenario_params jsonb NOT NULL,
    created_by_id uuid,
    model_version_id uuid,
    CONSTRAINT analytics_shapexplanationlog_horizon_day_check CHECK ((horizon_day >= 0))
);


ALTER TABLE public.analytics_shapexplanationlog OWNER TO postgres;

--
-- Name: analytics_transfermetric; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.analytics_transfermetric (
    id uuid NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    date date NOT NULL,
    total_transfers_completed integer NOT NULL,
    units_moved integer NOT NULL,
    average_transit_hours numeric(4,2) NOT NULL,
    cold_chain_breaches_detected integer NOT NULL,
    estimated_wastage_prevented_units integer CONSTRAINT analytics_transfermetric_estimated_wastage_prevented_u_not_null NOT NULL,
    CONSTRAINT analytics_transfermetric_cold_chain_breaches_detected_check CHECK ((cold_chain_breaches_detected >= 0)),
    CONSTRAINT analytics_transfermetric_estimated_wastage_prevented_unit_check CHECK ((estimated_wastage_prevented_units >= 0)),
    CONSTRAINT analytics_transfermetric_total_transfers_completed_check CHECK ((total_transfers_completed >= 0)),
    CONSTRAINT analytics_transfermetric_units_moved_check CHECK ((units_moved >= 0))
);


ALTER TABLE public.analytics_transfermetric OWNER TO postgres;

--
-- Name: auth_group; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.auth_group (
    id integer NOT NULL,
    name character varying(150) NOT NULL
);


ALTER TABLE public.auth_group OWNER TO postgres;

--
-- Name: auth_group_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

ALTER TABLE public.auth_group ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.auth_group_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: auth_group_permissions; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.auth_group_permissions (
    id bigint NOT NULL,
    group_id integer NOT NULL,
    permission_id integer NOT NULL
);


ALTER TABLE public.auth_group_permissions OWNER TO postgres;

--
-- Name: auth_group_permissions_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

ALTER TABLE public.auth_group_permissions ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.auth_group_permissions_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: auth_permission; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.auth_permission (
    id integer NOT NULL,
    name character varying(255) NOT NULL,
    content_type_id integer NOT NULL,
    codename character varying(100) NOT NULL
);


ALTER TABLE public.auth_permission OWNER TO postgres;

--
-- Name: auth_permission_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

ALTER TABLE public.auth_permission ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.auth_permission_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: blood_requests_bloodrequisition; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.blood_requests_bloodrequisition (
    id uuid NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    requisition_number character varying(64) NOT NULL,
    patient_token character varying(64) NOT NULL,
    urgency character varying(30) NOT NULL,
    status character varying(30) NOT NULL,
    required_by timestamp with time zone NOT NULL,
    hospital_id uuid NOT NULL,
    requested_by_id uuid,
    target_blood_bank_id uuid NOT NULL,
    approved_at timestamp with time zone,
    approved_by_id uuid,
    cancellation_reason text NOT NULL,
    completed_at timestamp with time zone,
    dispatched_at timestamp with time zone,
    notes text NOT NULL,
    rejection_reason text NOT NULL
);


ALTER TABLE public.blood_requests_bloodrequisition OWNER TO postgres;

--
-- Name: blood_requests_fulfillmentlog; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.blood_requests_fulfillmentlog (
    id uuid NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    allocated_at timestamp with time zone NOT NULL,
    allocated_by_id uuid,
    blood_unit_id uuid NOT NULL,
    requisition_item_id uuid NOT NULL
);


ALTER TABLE public.blood_requests_fulfillmentlog OWNER TO postgres;

--
-- Name: blood_requests_requisitionauditevent; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.blood_requests_requisitionauditevent (
    id uuid NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    from_status character varying(30) NOT NULL,
    to_status character varying(30) NOT NULL,
    action character varying(64) NOT NULL,
    note text NOT NULL,
    actor_id uuid,
    requisition_id uuid NOT NULL
);


ALTER TABLE public.blood_requests_requisitionauditevent OWNER TO postgres;

--
-- Name: blood_requests_requisitionitem; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.blood_requests_requisitionitem (
    id uuid NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    blood_group character varying(20) NOT NULL,
    units_requested integer NOT NULL,
    units_allocated integer NOT NULL,
    component_type_id bigint NOT NULL,
    requisition_id uuid NOT NULL,
    CONSTRAINT blood_requests_requisitionitem_units_allocated_check CHECK ((units_allocated >= 0)),
    CONSTRAINT blood_requests_requisitionitem_units_requested_check CHECK ((units_requested >= 0))
);


ALTER TABLE public.blood_requests_requisitionitem OWNER TO postgres;

--
-- Name: blood_transfers_bloodbanklocation; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.blood_transfers_bloodbanklocation (
    id uuid NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    address_line text NOT NULL,
    city character varying(100) NOT NULL,
    state character varying(100) NOT NULL,
    postal_code character varying(20) NOT NULL,
    latitude numeric(9,6) NOT NULL,
    longitude numeric(9,6) NOT NULL,
    service_radius_km integer NOT NULL,
    max_transit_time_hours numeric(4,2) CONSTRAINT blood_transfers_bloodbanklocati_max_transit_time_hours_not_null NOT NULL,
    is_interbank_sharing_enabled boolean CONSTRAINT blood_transfers_bloodbanklo_is_interbank_sharing_enabl_not_null NOT NULL,
    blood_bank_id uuid NOT NULL,
    CONSTRAINT blood_transfers_bloodbanklocation_service_radius_km_check CHECK ((service_radius_km >= 0))
);


ALTER TABLE public.blood_transfers_bloodbanklocation OWNER TO postgres;

--
-- Name: blood_transfers_bloodtransferitem; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.blood_transfers_bloodtransferitem (
    id uuid NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    status character varying(30) NOT NULL,
    notes text,
    blood_unit_id uuid NOT NULL,
    transfer_id uuid NOT NULL
);


ALTER TABLE public.blood_transfers_bloodtransferitem OWNER TO postgres;

--
-- Name: blood_transfers_coldchainlog; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.blood_transfers_coldchainlog (
    id uuid NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    temperature_celsius numeric(5,2) NOT NULL,
    logged_at timestamp with time zone NOT NULL,
    is_alert boolean NOT NULL,
    dispatch_id uuid NOT NULL
);


ALTER TABLE public.blood_transfers_coldchainlog OWNER TO postgres;

--
-- Name: blood_transfers_shortagereport; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.blood_transfers_shortagereport (
    id uuid NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    report_number character varying(64) NOT NULL,
    blood_group character varying(20) NOT NULL,
    units_needed integer NOT NULL,
    urgency character varying(30) NOT NULL,
    clinical_reason text,
    is_active boolean NOT NULL,
    resolved_at timestamp with time zone,
    blood_bank_id uuid NOT NULL,
    component_type_id bigint NOT NULL,
    reported_by_id uuid,
    CONSTRAINT blood_transfers_shortagereport_units_needed_check CHECK ((units_needed >= 0))
);


ALTER TABLE public.blood_transfers_shortagereport OWNER TO postgres;

--
-- Name: blood_transfers_surpluslisting; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.blood_transfers_surpluslisting (
    id uuid NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    blood_group character varying(20) NOT NULL,
    quantity_available integer NOT NULL,
    earliest_expiry timestamp with time zone NOT NULL,
    listed_at timestamp with time zone NOT NULL,
    is_active boolean NOT NULL,
    blood_bank_id uuid NOT NULL,
    component_type_id bigint NOT NULL,
    CONSTRAINT blood_transfers_surpluslisting_quantity_available_check CHECK ((quantity_available >= 0))
);


ALTER TABLE public.blood_transfers_surpluslisting OWNER TO postgres;

--
-- Name: blood_transfers_transferapproval; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.blood_transfers_transferapproval (
    id uuid NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    stage character varying(40) NOT NULL,
    decision character varying(20) NOT NULL,
    digital_signature_hash character varying(128),
    comments text,
    clinical_crossmatch_acknowledged boolean CONSTRAINT blood_transfers_transferapp_clinical_crossmatch_acknow_not_null NOT NULL,
    approved_at timestamp with time zone NOT NULL,
    approver_id uuid,
    transfer_id uuid NOT NULL
);


ALTER TABLE public.blood_transfers_transferapproval OWNER TO postgres;

--
-- Name: blood_transfers_transferdispatch; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.blood_transfers_transferdispatch (
    id uuid NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    shipping_container_code character varying(64) CONSTRAINT blood_transfers_transferdispat_shipping_container_code_not_null NOT NULL,
    courier_service_name character varying(100) NOT NULL,
    courier_contact character varying(30) NOT NULL,
    dispatch_temperature numeric(5,2) NOT NULL,
    dispatched_at timestamp with time zone NOT NULL,
    arrival_temperature numeric(5,2),
    delivered_at timestamp with time zone,
    is_cold_chain_breached boolean CONSTRAINT blood_transfers_transferdispatc_is_cold_chain_breached_not_null NOT NULL,
    receiving_officer_id uuid,
    transfer_request_id uuid NOT NULL
);


ALTER TABLE public.blood_transfers_transferdispatch OWNER TO postgres;

--
-- Name: blood_transfers_transferrecommendation; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.blood_transfers_transferrecommendation (
    id uuid NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    distance_km numeric(6,2) NOT NULL,
    estimated_transit_hours numeric(4,2) CONSTRAINT blood_transfers_transferrecomm_estimated_transit_hours_not_null NOT NULL,
    compatibility_score numeric(3,2) CONSTRAINT blood_transfers_transferrecommenda_compatibility_score_not_null NOT NULL,
    shelf_life_margin_hours numeric(6,2) CONSTRAINT blood_transfers_transferrecomm_shelf_life_margin_hours_not_null NOT NULL,
    composite_tfi_score numeric(3,2) CONSTRAINT blood_transfers_transferrecommenda_composite_tfi_score_not_null NOT NULL,
    transfer_request_id uuid CONSTRAINT blood_transfers_transferrecommenda_transfer_request_id_not_null NOT NULL
);


ALTER TABLE public.blood_transfers_transferrecommendation OWNER TO postgres;

--
-- Name: blood_transfers_transferrequest; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.blood_transfers_transferrequest (
    id uuid NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    request_number character varying(64) NOT NULL,
    blood_group character varying(20) NOT NULL,
    units_requested integer NOT NULL,
    units_approved integer NOT NULL,
    priority character varying(30) NOT NULL,
    status character varying(30) NOT NULL,
    component_type_id bigint NOT NULL,
    requester_officer_id uuid,
    requesting_bank_id uuid NOT NULL,
    supplier_officer_id uuid,
    supplying_bank_id uuid NOT NULL,
    cancellation_reason text,
    clinical_justification text,
    clinical_verification_notes text,
    rejection_reason text,
    shortage_report_id uuid,
    CONSTRAINT blood_transfers_transferrequest_units_approved_check CHECK ((units_approved >= 0)),
    CONSTRAINT blood_transfers_transferrequest_units_requested_check CHECK ((units_requested >= 0))
);


ALTER TABLE public.blood_transfers_transferrequest OWNER TO postgres;

--
-- Name: django_admin_log; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.django_admin_log (
    id integer NOT NULL,
    action_time timestamp with time zone NOT NULL,
    object_id text,
    object_repr character varying(200) NOT NULL,
    action_flag smallint NOT NULL,
    change_message text NOT NULL,
    content_type_id integer,
    user_id uuid NOT NULL,
    CONSTRAINT django_admin_log_action_flag_check CHECK ((action_flag >= 0))
);


ALTER TABLE public.django_admin_log OWNER TO postgres;

--
-- Name: django_admin_log_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

ALTER TABLE public.django_admin_log ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.django_admin_log_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: django_content_type; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.django_content_type (
    id integer NOT NULL,
    app_label character varying(100) NOT NULL,
    model character varying(100) NOT NULL
);


ALTER TABLE public.django_content_type OWNER TO postgres;

--
-- Name: django_content_type_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

ALTER TABLE public.django_content_type ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.django_content_type_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: django_migrations; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.django_migrations (
    id bigint NOT NULL,
    app character varying(255) NOT NULL,
    name character varying(255) NOT NULL,
    applied timestamp with time zone NOT NULL
);


ALTER TABLE public.django_migrations OWNER TO postgres;

--
-- Name: django_migrations_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

ALTER TABLE public.django_migrations ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.django_migrations_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: django_session; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.django_session (
    session_key character varying(40) NOT NULL,
    session_data text NOT NULL,
    expire_date timestamp with time zone NOT NULL
);


ALTER TABLE public.django_session OWNER TO postgres;

--
-- Name: donations_donationcamp; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.donations_donationcamp (
    id uuid NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    camp_name character varying(200) NOT NULL,
    location_address text NOT NULL,
    start_date date NOT NULL,
    end_date date NOT NULL,
    target_units integer NOT NULL,
    organized_by character varying(200) NOT NULL,
    is_completed boolean NOT NULL,
    blood_bank_id uuid NOT NULL,
    CONSTRAINT donations_donationcamp_target_units_check CHECK ((target_units >= 0))
);


ALTER TABLE public.donations_donationcamp OWNER TO postgres;

--
-- Name: donations_donationrecord; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.donations_donationrecord (
    id uuid NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    donation_number character varying(64) NOT NULL,
    collection_date timestamp with time zone NOT NULL,
    volume_ml integer NOT NULL,
    donation_type character varying(30) NOT NULL,
    blood_bank_id uuid NOT NULL,
    camp_id uuid,
    donor_id uuid NOT NULL,
    phlebotomist_id uuid,
    CONSTRAINT donations_donationrecord_volume_ml_check CHECK ((volume_ml >= 0))
);


ALTER TABLE public.donations_donationrecord OWNER TO postgres;

--
-- Name: donors_donationappointment; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.donors_donationappointment (
    id uuid NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    scheduled_date date NOT NULL,
    preferred_slot character varying(40) NOT NULL,
    status character varying(20) NOT NULL,
    notes text NOT NULL,
    rejection_reason text NOT NULL,
    reviewed_at timestamp with time zone,
    blood_bank_id uuid NOT NULL,
    camp_id uuid,
    donor_id uuid NOT NULL,
    reviewed_by_id uuid
);


ALTER TABLE public.donors_donationappointment OWNER TO postgres;

--
-- Name: donors_donor; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.donors_donor (
    id uuid NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    first_name character varying(100) NOT NULL,
    last_name character varying(100) NOT NULL,
    national_id character varying(50) NOT NULL,
    date_of_birth date NOT NULL,
    gender character varying(20) NOT NULL,
    blood_group character varying(20) NOT NULL,
    last_donation_date date,
    is_permanently_deferred boolean NOT NULL,
    deferral_reason text,
    user_id uuid,
    registered_bank_id uuid
);


ALTER TABLE public.donors_donor OWNER TO postgres;

--
-- Name: donors_healthscreening; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.donors_healthscreening (
    id uuid NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    screening_date timestamp with time zone NOT NULL,
    weight_kg numeric(5,2) NOT NULL,
    hemoglobin_g_dl numeric(4,2) NOT NULL,
    systolic_bp integer NOT NULL,
    diastolic_bp integer NOT NULL,
    pulse_rate integer NOT NULL,
    is_eligible boolean NOT NULL,
    notes text,
    donor_id uuid NOT NULL,
    screened_by_id uuid,
    CONSTRAINT donors_healthscreening_diastolic_bp_check CHECK ((diastolic_bp >= 0)),
    CONSTRAINT donors_healthscreening_pulse_rate_check CHECK ((pulse_rate >= 0)),
    CONSTRAINT donors_healthscreening_systolic_bp_check CHECK ((systolic_bp >= 0))
);


ALTER TABLE public.donors_healthscreening OWNER TO postgres;

--
-- Name: hospitals_bloodbank; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.hospitals_bloodbank (
    id uuid NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    name character varying(255) NOT NULL,
    license_number character varying(100) NOT NULL,
    contact_email character varying(254) NOT NULL,
    contact_phone character varying(30) NOT NULL,
    address_line text NOT NULL,
    city character varying(100) NOT NULL,
    state character varying(100) NOT NULL,
    postal_code character varying(20) NOT NULL,
    latitude numeric(9,6) NOT NULL,
    longitude numeric(9,6) NOT NULL,
    is_active boolean NOT NULL
);


ALTER TABLE public.hospitals_bloodbank OWNER TO postgres;

--
-- Name: hospitals_hospital; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.hospitals_hospital (
    id uuid NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    name character varying(255) NOT NULL,
    license_number character varying(100) NOT NULL,
    trauma_level smallint NOT NULL,
    latitude numeric(9,6) NOT NULL,
    longitude numeric(9,6) NOT NULL,
    contact_phone character varying(30) NOT NULL,
    address_line text,
    is_active boolean NOT NULL,
    CONSTRAINT hospitals_hospital_trauma_level_check CHECK ((trauma_level >= 0))
);


ALTER TABLE public.hospitals_hospital OWNER TO postgres;

--
-- Name: hospitals_storagetemperaturelog; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.hospitals_storagetemperaturelog (
    id uuid NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    temperature_c numeric(5,2) NOT NULL,
    is_excursion boolean NOT NULL,
    notes text NOT NULL,
    recorded_at timestamp with time zone NOT NULL,
    recorded_by_id uuid,
    storage_unit_id uuid NOT NULL
);


ALTER TABLE public.hospitals_storagetemperaturelog OWNER TO postgres;

--
-- Name: hospitals_storageunit; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.hospitals_storageunit (
    id uuid NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    unit_name character varying(100) NOT NULL,
    target_temp_min numeric(5,2) NOT NULL,
    target_temp_max numeric(5,2) NOT NULL,
    capacity_units integer NOT NULL,
    is_operational boolean NOT NULL,
    blood_bank_id uuid NOT NULL,
    CONSTRAINT hospitals_storageunit_capacity_units_check CHECK ((capacity_units >= 0))
);


ALTER TABLE public.hospitals_storageunit OWNER TO postgres;

--
-- Name: inventory_bloodcomponenttype; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.inventory_bloodcomponenttype (
    id bigint NOT NULL,
    code character varying(40) NOT NULL,
    name character varying(100) NOT NULL,
    shelf_life_days integer NOT NULL,
    storage_temp_min numeric(5,2) NOT NULL,
    storage_temp_max numeric(5,2) NOT NULL,
    requires_agitation boolean NOT NULL,
    CONSTRAINT inventory_bloodcomponenttype_shelf_life_days_check CHECK ((shelf_life_days >= 0))
);


ALTER TABLE public.inventory_bloodcomponenttype OWNER TO postgres;

--
-- Name: inventory_bloodcomponenttype_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

ALTER TABLE public.inventory_bloodcomponenttype ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.inventory_bloodcomponenttype_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: inventory_bloodinventory; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.inventory_bloodinventory (
    id uuid NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    blood_group character varying(20) NOT NULL,
    available_units integer NOT NULL,
    reserved_units integer NOT NULL,
    quarantine_units integer NOT NULL,
    expired_units integer NOT NULL,
    total_units integer NOT NULL,
    blood_bank_id uuid NOT NULL,
    component_type_id bigint NOT NULL,
    CONSTRAINT inventory_bloodinventory_available_units_check CHECK ((available_units >= 0)),
    CONSTRAINT inventory_bloodinventory_expired_units_check CHECK ((expired_units >= 0)),
    CONSTRAINT inventory_bloodinventory_quarantine_units_check CHECK ((quarantine_units >= 0)),
    CONSTRAINT inventory_bloodinventory_reserved_units_check CHECK ((reserved_units >= 0)),
    CONSTRAINT inventory_bloodinventory_total_units_check CHECK ((total_units >= 0))
);


ALTER TABLE public.inventory_bloodinventory OWNER TO postgres;

--
-- Name: inventory_bloodtype; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.inventory_bloodtype (
    id bigint NOT NULL,
    "group" character varying(20) NOT NULL,
    abo_type character varying(5) NOT NULL,
    rh_factor character varying(10) NOT NULL,
    can_donate_prbc_to jsonb NOT NULL,
    can_receive_prbc_from jsonb NOT NULL,
    can_donate_plasma_to jsonb NOT NULL,
    can_receive_plasma_from jsonb NOT NULL
);


ALTER TABLE public.inventory_bloodtype OWNER TO postgres;

--
-- Name: inventory_bloodtype_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

ALTER TABLE public.inventory_bloodtype ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.inventory_bloodtype_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: inventory_bloodunit; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.inventory_bloodunit (
    id uuid NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    unit_barcode character varying(64) NOT NULL,
    blood_group character varying(20) NOT NULL,
    volume_ml integer NOT NULL,
    status character varying(30) NOT NULL,
    collection_date timestamp with time zone NOT NULL,
    expiry_date timestamp with time zone NOT NULL,
    blood_bank_id uuid NOT NULL,
    component_type_id bigint NOT NULL,
    donation_record_id uuid NOT NULL,
    storage_unit_id uuid,
    CONSTRAINT inventory_bloodunit_volume_ml_check CHECK ((volume_ml >= 0))
);


ALTER TABLE public.inventory_bloodunit OWNER TO postgres;

--
-- Name: inventory_discardlog; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.inventory_discardlog (
    id uuid NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    reason character varying(100) NOT NULL,
    disposal_method character varying(100) NOT NULL,
    discard_timestamp timestamp with time zone NOT NULL,
    blood_unit_id uuid NOT NULL,
    discarded_by_id uuid
);


ALTER TABLE public.inventory_discardlog OWNER TO postgres;

--
-- Name: inventory_infectioustestrecord; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.inventory_infectioustestrecord (
    id uuid NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    hiv_test character varying(30) NOT NULL,
    hbsag_test character varying(30) NOT NULL,
    hcv_test character varying(30) NOT NULL,
    syphilis_test character varying(30) NOT NULL,
    malaria_test character varying(30) NOT NULL,
    overall_safe boolean NOT NULL,
    tested_at timestamp with time zone NOT NULL,
    blood_unit_id uuid NOT NULL,
    tested_by_id uuid
);


ALTER TABLE public.inventory_infectioustestrecord OWNER TO postgres;

--
-- Name: inventory_inventoryauditlog; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.inventory_inventoryauditlog (
    id uuid NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    action character varying(100) NOT NULL,
    previous_status character varying(30) NOT NULL,
    new_status character varying(30) NOT NULL,
    reason text,
    blood_unit_id uuid NOT NULL,
    performed_by_id uuid
);


ALTER TABLE public.inventory_inventoryauditlog OWNER TO postgres;

--
-- Name: notifications_systemalert; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.notifications_systemalert (
    id uuid NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    severity character varying(20) NOT NULL,
    title character varying(200) NOT NULL,
    message text NOT NULL,
    is_resolved boolean NOT NULL,
    resolved_at timestamp with time zone,
    blood_bank_id uuid NOT NULL
);


ALTER TABLE public.notifications_systemalert OWNER TO postgres;

--
-- Name: notifications_usernotification; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.notifications_usernotification (
    id uuid NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    category character varying(32) NOT NULL,
    severity character varying(20) NOT NULL,
    title character varying(200) NOT NULL,
    message text NOT NULL,
    is_read boolean NOT NULL,
    read_at timestamp with time zone,
    delivery_status character varying(32) NOT NULL,
    delivery_detail character varying(255) NOT NULL,
    related_object_type character varying(64) NOT NULL,
    related_object_id character varying(64) NOT NULL,
    blood_bank_id uuid,
    recipient_id uuid NOT NULL
);


ALTER TABLE public.notifications_usernotification OWNER TO postgres;

--
-- Name: token_blacklist_blacklistedtoken; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.token_blacklist_blacklistedtoken (
    id bigint NOT NULL,
    blacklisted_at timestamp with time zone NOT NULL,
    token_id bigint NOT NULL
);


ALTER TABLE public.token_blacklist_blacklistedtoken OWNER TO postgres;

--
-- Name: token_blacklist_blacklistedtoken_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

ALTER TABLE public.token_blacklist_blacklistedtoken ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.token_blacklist_blacklistedtoken_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: token_blacklist_outstandingtoken; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.token_blacklist_outstandingtoken (
    id bigint NOT NULL,
    token text NOT NULL,
    created_at timestamp with time zone,
    expires_at timestamp with time zone NOT NULL,
    user_id uuid,
    jti character varying(255) CONSTRAINT token_blacklist_outstandingtoken_jti_hex_not_null NOT NULL
);


ALTER TABLE public.token_blacklist_outstandingtoken OWNER TO postgres;

--
-- Name: token_blacklist_outstandingtoken_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

ALTER TABLE public.token_blacklist_outstandingtoken ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.token_blacklist_outstandingtoken_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: users_customuser; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.users_customuser (
    password character varying(128) NOT NULL,
    last_login timestamp with time zone,
    is_superuser boolean NOT NULL,
    username character varying(150) NOT NULL,
    first_name character varying(150) NOT NULL,
    last_name character varying(150) NOT NULL,
    email character varying(254) NOT NULL,
    is_staff boolean NOT NULL,
    is_active boolean NOT NULL,
    date_joined timestamp with time zone NOT NULL,
    id uuid NOT NULL,
    role character varying(30) NOT NULL,
    phone_number character varying(20),
    is_verified boolean NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    blood_bank_id uuid,
    hospital_id uuid
);


ALTER TABLE public.users_customuser OWNER TO postgres;

--
-- Name: users_customuser_groups; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.users_customuser_groups (
    id bigint NOT NULL,
    customuser_id uuid NOT NULL,
    group_id integer NOT NULL
);


ALTER TABLE public.users_customuser_groups OWNER TO postgres;

--
-- Name: users_customuser_groups_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

ALTER TABLE public.users_customuser_groups ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.users_customuser_groups_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: users_customuser_user_permissions; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.users_customuser_user_permissions (
    id bigint NOT NULL,
    customuser_id uuid NOT NULL,
    permission_id integer NOT NULL
);


ALTER TABLE public.users_customuser_user_permissions OWNER TO postgres;

--
-- Name: users_customuser_user_permissions_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

ALTER TABLE public.users_customuser_user_permissions ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.users_customuser_user_permissions_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: users_userroleaudit; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.users_userroleaudit (
    id uuid NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    previous_role character varying(30) NOT NULL,
    new_role character varying(30) NOT NULL,
    reason text,
    assigned_by_id uuid,
    user_id uuid NOT NULL,
    assigned_from_ip inet
);


ALTER TABLE public.users_userroleaudit OWNER TO postgres;

--
-- Data for Name: analytics_demandforecastrecord; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.analytics_demandforecastrecord (id, created_at, updated_at, reference_bank_code, blood_group, component_code, horizon_days, reference_date, data_source, predicted_total_units, mean_daily_demand, surge_risk_detected, daily_predictions, blood_bank_id, created_by_id, model_version_id) FROM stdin;
\.


--
-- Data for Name: analytics_dssrecommendationrecord; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.analytics_dssrecommendationrecord (id, created_at, updated_at, blood_group, component_code, units_requested, supplying_available_units, supplying_forecast_demand, supplying_shareable_surplus, distance_km, estimated_transit_hours, compatibility_type, composite_tfi_score, scores, explanation_text, is_safe_recommended, forecast_record_id, requesting_bank_id, shortage_report_id, supplying_bank_id, model_version_id) FROM stdin;
\.


--
-- Data for Name: analytics_federatedclientparticipation; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.analytics_federatedclientparticipation (id, created_at, updated_at, client_id, bank_name, participated, failure_reason, num_examples, train_loss, eval_loss, val_mae, bytes_sent, bytes_received, parameter_delta_l2_norm, payload_sha256, round_record_id) FROM stdin;
\.


--
-- Data for Name: analytics_federatedexperimentrun; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.analytics_federatedexperimentrun (id, created_at, updated_at, experiment_name, model_type, num_rounds, local_epochs, learning_rate, random_seed, dropout_enabled, total_clients_configured, total_communication_bytes, raw_dataset_bytes, total_duration_seconds, final_metrics, privacy_note, execution_mode, status, global_model_version_id) FROM stdin;
\.


--
-- Data for Name: analytics_federatedroundrecord; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.analytics_federatedroundrecord (id, created_at, updated_at, round_number, participating_clients, dropped_clients, aggregated_train_loss, fed_val_loss, fed_val_mae, fed_val_rmse, fed_val_wape, global_test_loss, global_test_mae, global_test_rmse, global_test_wape, parameter_delta_l2_norm, global_weights_sha256, round_bytes, cumulative_bytes, duration_seconds, experiment_run_id) FROM stdin;
\.


--
-- Data for Name: analytics_forecastevaluationmetric; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.analytics_forecastevaluationmetric (id, created_at, updated_at, horizon_days, eval_split, mae, rmse, mape_percent, mape_valid_count, wape_percent, r2_score, sample_count, per_step_metrics, notes, experiment_run_id, model_version_id) FROM stdin;
\.


--
-- Data for Name: analytics_inventoryauditsummary; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.analytics_inventoryauditsummary (id, created_at, updated_at, date, total_units_in_stock, units_collected, units_issued, units_expired, units_transferred, blood_bank_id) FROM stdin;
\.


--
-- Data for Name: analytics_mlmodelversion; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.analytics_mlmodelversion (id, created_at, updated_at, name, model_type, version_tag, architecture, artifact_path, artifact_sha256, input_dim, output_dim, random_seed, dataset_label, hyperparameters, metrics, is_active, trained_at) FROM stdin;
\.


--
-- Data for Name: analytics_shapexplanationlog; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.analytics_shapexplanationlog (id, created_at, updated_at, explainer_type, blood_bank_ref, blood_group, component_code, horizon_day, base_value, predicted_value, efficiency_axiom_verified, efficiency_error, top_features, scenario_params, created_by_id, model_version_id) FROM stdin;
\.


--
-- Data for Name: analytics_transfermetric; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.analytics_transfermetric (id, created_at, updated_at, date, total_transfers_completed, units_moved, average_transit_hours, cold_chain_breaches_detected, estimated_wastage_prevented_units) FROM stdin;
\.


--
-- Data for Name: auth_group; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.auth_group (id, name) FROM stdin;
\.


--
-- Data for Name: auth_group_permissions; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.auth_group_permissions (id, group_id, permission_id) FROM stdin;
\.


--
-- Data for Name: auth_permission; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.auth_permission (id, name, content_type_id, codename) FROM stdin;
7201	Can add log entry	1801	add_logentry
7202	Can change log entry	1801	change_logentry
7203	Can delete log entry	1801	delete_logentry
7204	Can view log entry	1801	view_logentry
7205	Can add permission	1802	add_permission
7206	Can change permission	1802	change_permission
7207	Can delete permission	1802	delete_permission
7208	Can view permission	1802	view_permission
7209	Can add group	1803	add_group
7210	Can change group	1803	change_group
7211	Can delete group	1803	delete_group
7212	Can view group	1803	view_group
7213	Can add content type	1804	add_contenttype
7214	Can change content type	1804	change_contenttype
7215	Can delete content type	1804	delete_contenttype
7216	Can view content type	1804	view_contenttype
7217	Can add session	1805	add_session
7218	Can change session	1805	change_session
7219	Can delete session	1805	delete_session
7220	Can view session	1805	view_session
7221	Can add Outstanding Token	1806	add_outstandingtoken
7222	Can change Outstanding Token	1806	change_outstandingtoken
7223	Can delete Outstanding Token	1806	delete_outstandingtoken
7224	Can view Outstanding Token	1806	view_outstandingtoken
7225	Can add Blacklisted Token	1807	add_blacklistedtoken
7226	Can change Blacklisted Token	1807	change_blacklistedtoken
7227	Can delete Blacklisted Token	1807	delete_blacklistedtoken
7228	Can view Blacklisted Token	1807	view_blacklistedtoken
7229	Can add custom user	1808	add_customuser
7230	Can change custom user	1808	change_customuser
7231	Can delete custom user	1808	delete_customuser
7232	Can view custom user	1808	view_customuser
7233	Can add user role audit	1809	add_userroleaudit
7234	Can change user role audit	1809	change_userroleaudit
7235	Can delete user role audit	1809	delete_userroleaudit
7236	Can view user role audit	1809	view_userroleaudit
7237	Can add blood bank	1810	add_bloodbank
7238	Can change blood bank	1810	change_bloodbank
7239	Can delete blood bank	1810	delete_bloodbank
7240	Can view blood bank	1810	view_bloodbank
7241	Can add hospital	1811	add_hospital
7242	Can change hospital	1811	change_hospital
7243	Can delete hospital	1811	delete_hospital
7244	Can view hospital	1811	view_hospital
7245	Can add storage unit	1812	add_storageunit
7246	Can change storage unit	1812	change_storageunit
7247	Can delete storage unit	1812	delete_storageunit
7248	Can view storage unit	1812	view_storageunit
7249	Can add storage temperature log	1813	add_storagetemperaturelog
7250	Can change storage temperature log	1813	change_storagetemperaturelog
7251	Can delete storage temperature log	1813	delete_storagetemperaturelog
7252	Can view storage temperature log	1813	view_storagetemperaturelog
7253	Can add donor	1814	add_donor
7254	Can change donor	1814	change_donor
7255	Can delete donor	1814	delete_donor
7256	Can view donor	1814	view_donor
7257	Can add health screening	1815	add_healthscreening
7258	Can change health screening	1815	change_healthscreening
7259	Can delete health screening	1815	delete_healthscreening
7260	Can view health screening	1815	view_healthscreening
7261	Can add donation appointment	1816	add_donationappointment
7262	Can change donation appointment	1816	change_donationappointment
7263	Can delete donation appointment	1816	delete_donationappointment
7264	Can view donation appointment	1816	view_donationappointment
7265	Can add donation camp	1817	add_donationcamp
7266	Can change donation camp	1817	change_donationcamp
7267	Can delete donation camp	1817	delete_donationcamp
7268	Can view donation camp	1817	view_donationcamp
7269	Can add donation record	1818	add_donationrecord
7270	Can change donation record	1818	change_donationrecord
7271	Can delete donation record	1818	delete_donationrecord
7272	Can view donation record	1818	view_donationrecord
7273	Can add blood type	1819	add_bloodtype
7274	Can change blood type	1819	change_bloodtype
7275	Can delete blood type	1819	delete_bloodtype
7276	Can view blood type	1819	view_bloodtype
7277	Can add blood component type	1820	add_bloodcomponenttype
7278	Can change blood component type	1820	change_bloodcomponenttype
7279	Can delete blood component type	1820	delete_bloodcomponenttype
7280	Can view blood component type	1820	view_bloodcomponenttype
7281	Can add blood unit	1821	add_bloodunit
7282	Can change blood unit	1821	change_bloodunit
7283	Can delete blood unit	1821	delete_bloodunit
7284	Can view blood unit	1821	view_bloodunit
7285	Can add blood inventory	1822	add_bloodinventory
7286	Can change blood inventory	1822	change_bloodinventory
7287	Can delete blood inventory	1822	delete_bloodinventory
7288	Can view blood inventory	1822	view_bloodinventory
7289	Can add infectious test record	1823	add_infectioustestrecord
7290	Can change infectious test record	1823	change_infectioustestrecord
7291	Can delete infectious test record	1823	delete_infectioustestrecord
7292	Can view infectious test record	1823	view_infectioustestrecord
7293	Can add inventory audit log	1824	add_inventoryauditlog
7294	Can change inventory audit log	1824	change_inventoryauditlog
7295	Can delete inventory audit log	1824	delete_inventoryauditlog
7296	Can view inventory audit log	1824	view_inventoryauditlog
7297	Can add discard log	1825	add_discardlog
7298	Can change discard log	1825	change_discardlog
7299	Can delete discard log	1825	delete_discardlog
7300	Can view discard log	1825	view_discardlog
7301	Can add blood requisition	1826	add_bloodrequisition
7302	Can change blood requisition	1826	change_bloodrequisition
7303	Can delete blood requisition	1826	delete_bloodrequisition
7304	Can view blood requisition	1826	view_bloodrequisition
7305	Can add requisition item	1827	add_requisitionitem
7306	Can change requisition item	1827	change_requisitionitem
7307	Can delete requisition item	1827	delete_requisitionitem
7308	Can view requisition item	1827	view_requisitionitem
7309	Can add fulfillment log	1828	add_fulfillmentlog
7310	Can change fulfillment log	1828	change_fulfillmentlog
7311	Can delete fulfillment log	1828	delete_fulfillmentlog
7312	Can view fulfillment log	1828	view_fulfillmentlog
7313	Can add requisition audit event	1829	add_requisitionauditevent
7314	Can change requisition audit event	1829	change_requisitionauditevent
7315	Can delete requisition audit event	1829	delete_requisitionauditevent
7316	Can view requisition audit event	1829	view_requisitionauditevent
7317	Can add blood bank location	1830	add_bloodbanklocation
7318	Can change blood bank location	1830	change_bloodbanklocation
7319	Can delete blood bank location	1830	delete_bloodbanklocation
7320	Can view blood bank location	1830	view_bloodbanklocation
7321	Can add shortage report	1831	add_shortagereport
7322	Can change shortage report	1831	change_shortagereport
7323	Can delete shortage report	1831	delete_shortagereport
7324	Can view shortage report	1831	view_shortagereport
7325	Can add surplus listing	1832	add_surpluslisting
7326	Can change surplus listing	1832	change_surpluslisting
7327	Can delete surplus listing	1832	delete_surpluslisting
7328	Can view surplus listing	1832	view_surpluslisting
7329	Can add transfer request	1833	add_transferrequest
7330	Can change transfer request	1833	change_transferrequest
7331	Can delete transfer request	1833	delete_transferrequest
7332	Can view transfer request	1833	view_transferrequest
7333	Can add blood transfer item	1834	add_bloodtransferitem
7334	Can change blood transfer item	1834	change_bloodtransferitem
7335	Can delete blood transfer item	1834	delete_bloodtransferitem
7336	Can view blood transfer item	1834	view_bloodtransferitem
7337	Can add transfer approval	1835	add_transferapproval
7338	Can change transfer approval	1835	change_transferapproval
7339	Can delete transfer approval	1835	delete_transferapproval
7340	Can view transfer approval	1835	view_transferapproval
7341	Can add transfer recommendation	1836	add_transferrecommendation
7342	Can change transfer recommendation	1836	change_transferrecommendation
7343	Can delete transfer recommendation	1836	delete_transferrecommendation
7344	Can view transfer recommendation	1836	view_transferrecommendation
7345	Can add transfer dispatch	1837	add_transferdispatch
7346	Can change transfer dispatch	1837	change_transferdispatch
7347	Can delete transfer dispatch	1837	delete_transferdispatch
7348	Can view transfer dispatch	1837	view_transferdispatch
7349	Can add cold chain log	1838	add_coldchainlog
7350	Can change cold chain log	1838	change_coldchainlog
7351	Can delete cold chain log	1838	delete_coldchainlog
7352	Can view cold chain log	1838	view_coldchainlog
7353	Can add system alert	1839	add_systemalert
7354	Can change system alert	1839	change_systemalert
7355	Can delete system alert	1839	delete_systemalert
7356	Can view system alert	1839	view_systemalert
7357	Can add user notification	1840	add_usernotification
7358	Can change user notification	1840	change_usernotification
7359	Can delete user notification	1840	delete_usernotification
7360	Can view user notification	1840	view_usernotification
7361	Can add inventory audit summary	1841	add_inventoryauditsummary
7362	Can change inventory audit summary	1841	change_inventoryauditsummary
7363	Can delete inventory audit summary	1841	delete_inventoryauditsummary
7364	Can view inventory audit summary	1841	view_inventoryauditsummary
7365	Can add transfer metric	1842	add_transfermetric
7366	Can change transfer metric	1842	change_transfermetric
7367	Can delete transfer metric	1842	delete_transfermetric
7368	Can view transfer metric	1842	view_transfermetric
7369	Can add ml model version	1843	add_mlmodelversion
7370	Can change ml model version	1843	change_mlmodelversion
7371	Can delete ml model version	1843	delete_mlmodelversion
7372	Can view ml model version	1843	view_mlmodelversion
7373	Can add federated experiment run	1844	add_federatedexperimentrun
7374	Can change federated experiment run	1844	change_federatedexperimentrun
7375	Can delete federated experiment run	1844	delete_federatedexperimentrun
7376	Can view federated experiment run	1844	view_federatedexperimentrun
7377	Can add federated round record	1845	add_federatedroundrecord
7378	Can change federated round record	1845	change_federatedroundrecord
7379	Can delete federated round record	1845	delete_federatedroundrecord
7380	Can view federated round record	1845	view_federatedroundrecord
7381	Can add federated client participation	1846	add_federatedclientparticipation
7382	Can change federated client participation	1846	change_federatedclientparticipation
7383	Can delete federated client participation	1846	delete_federatedclientparticipation
7384	Can view federated client participation	1846	view_federatedclientparticipation
7385	Can add forecast evaluation metric	1847	add_forecastevaluationmetric
7386	Can change forecast evaluation metric	1847	change_forecastevaluationmetric
7387	Can delete forecast evaluation metric	1847	delete_forecastevaluationmetric
7388	Can view forecast evaluation metric	1847	view_forecastevaluationmetric
7389	Can add demand forecast record	1848	add_demandforecastrecord
7390	Can change demand forecast record	1848	change_demandforecastrecord
7391	Can delete demand forecast record	1848	delete_demandforecastrecord
7392	Can view demand forecast record	1848	view_demandforecastrecord
7393	Can add shap explanation log	1849	add_shapexplanationlog
7394	Can change shap explanation log	1849	change_shapexplanationlog
7395	Can delete shap explanation log	1849	delete_shapexplanationlog
7396	Can view shap explanation log	1849	view_shapexplanationlog
7397	Can add dss recommendation record	1850	add_dssrecommendationrecord
7398	Can change dss recommendation record	1850	change_dssrecommendationrecord
7399	Can delete dss recommendation record	1850	delete_dssrecommendationrecord
7400	Can view dss recommendation record	1850	view_dssrecommendationrecord
\.


--
-- Data for Name: blood_requests_bloodrequisition; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.blood_requests_bloodrequisition (id, created_at, updated_at, requisition_number, patient_token, urgency, status, required_by, hospital_id, requested_by_id, target_blood_bank_id, approved_at, approved_by_id, cancellation_reason, completed_at, dispatched_at, notes, rejection_reason) FROM stdin;
\.


--
-- Data for Name: blood_requests_fulfillmentlog; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.blood_requests_fulfillmentlog (id, created_at, updated_at, allocated_at, allocated_by_id, blood_unit_id, requisition_item_id) FROM stdin;
\.


--
-- Data for Name: blood_requests_requisitionauditevent; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.blood_requests_requisitionauditevent (id, created_at, updated_at, from_status, to_status, action, note, actor_id, requisition_id) FROM stdin;
\.


--
-- Data for Name: blood_requests_requisitionitem; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.blood_requests_requisitionitem (id, created_at, updated_at, blood_group, units_requested, units_allocated, component_type_id, requisition_id) FROM stdin;
\.


--
-- Data for Name: blood_transfers_bloodbanklocation; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.blood_transfers_bloodbanklocation (id, created_at, updated_at, address_line, city, state, postal_code, latitude, longitude, service_radius_km, max_transit_time_hours, is_interbank_sharing_enabled, blood_bank_id) FROM stdin;
\.


--
-- Data for Name: blood_transfers_bloodtransferitem; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.blood_transfers_bloodtransferitem (id, created_at, updated_at, status, notes, blood_unit_id, transfer_id) FROM stdin;
\.


--
-- Data for Name: blood_transfers_coldchainlog; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.blood_transfers_coldchainlog (id, created_at, updated_at, temperature_celsius, logged_at, is_alert, dispatch_id) FROM stdin;
\.


--
-- Data for Name: blood_transfers_shortagereport; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.blood_transfers_shortagereport (id, created_at, updated_at, report_number, blood_group, units_needed, urgency, clinical_reason, is_active, resolved_at, blood_bank_id, component_type_id, reported_by_id) FROM stdin;
\.


--
-- Data for Name: blood_transfers_surpluslisting; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.blood_transfers_surpluslisting (id, created_at, updated_at, blood_group, quantity_available, earliest_expiry, listed_at, is_active, blood_bank_id, component_type_id) FROM stdin;
\.


--
-- Data for Name: blood_transfers_transferapproval; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.blood_transfers_transferapproval (id, created_at, updated_at, stage, decision, digital_signature_hash, comments, clinical_crossmatch_acknowledged, approved_at, approver_id, transfer_id) FROM stdin;
\.


--
-- Data for Name: blood_transfers_transferdispatch; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.blood_transfers_transferdispatch (id, created_at, updated_at, shipping_container_code, courier_service_name, courier_contact, dispatch_temperature, dispatched_at, arrival_temperature, delivered_at, is_cold_chain_breached, receiving_officer_id, transfer_request_id) FROM stdin;
\.


--
-- Data for Name: blood_transfers_transferrecommendation; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.blood_transfers_transferrecommendation (id, created_at, updated_at, distance_km, estimated_transit_hours, compatibility_score, shelf_life_margin_hours, composite_tfi_score, transfer_request_id) FROM stdin;
\.


--
-- Data for Name: blood_transfers_transferrequest; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.blood_transfers_transferrequest (id, created_at, updated_at, request_number, blood_group, units_requested, units_approved, priority, status, component_type_id, requester_officer_id, requesting_bank_id, supplier_officer_id, supplying_bank_id, cancellation_reason, clinical_justification, clinical_verification_notes, rejection_reason, shortage_report_id) FROM stdin;
\.


--
-- Data for Name: django_admin_log; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.django_admin_log (id, action_time, object_id, object_repr, action_flag, change_message, content_type_id, user_id) FROM stdin;
\.


--
-- Data for Name: django_content_type; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.django_content_type (id, app_label, model) FROM stdin;
1801	admin	logentry
1802	auth	permission
1803	auth	group
1804	contenttypes	contenttype
1805	sessions	session
1806	token_blacklist	outstandingtoken
1807	token_blacklist	blacklistedtoken
1808	users	customuser
1809	users	userroleaudit
1810	hospitals	bloodbank
1811	hospitals	hospital
1812	hospitals	storageunit
1813	hospitals	storagetemperaturelog
1814	donors	donor
1815	donors	healthscreening
1816	donors	donationappointment
1817	donations	donationcamp
1818	donations	donationrecord
1819	inventory	bloodtype
1820	inventory	bloodcomponenttype
1821	inventory	bloodunit
1822	inventory	bloodinventory
1823	inventory	infectioustestrecord
1824	inventory	inventoryauditlog
1825	inventory	discardlog
1826	blood_requests	bloodrequisition
1827	blood_requests	requisitionitem
1828	blood_requests	fulfillmentlog
1829	blood_requests	requisitionauditevent
1830	blood_transfers	bloodbanklocation
1831	blood_transfers	shortagereport
1832	blood_transfers	surpluslisting
1833	blood_transfers	transferrequest
1834	blood_transfers	bloodtransferitem
1835	blood_transfers	transferapproval
1836	blood_transfers	transferrecommendation
1837	blood_transfers	transferdispatch
1838	blood_transfers	coldchainlog
1839	notifications	systemalert
1840	notifications	usernotification
1841	analytics	inventoryauditsummary
1842	analytics	transfermetric
1843	analytics	mlmodelversion
1844	analytics	federatedexperimentrun
1845	analytics	federatedroundrecord
1846	analytics	federatedclientparticipation
1847	analytics	forecastevaluationmetric
1848	analytics	demandforecastrecord
1849	analytics	shapexplanationlog
1850	analytics	dssrecommendationrecord
\.


--
-- Data for Name: django_migrations; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.django_migrations (id, app, name, applied) FROM stdin;
1	hospitals	0001_initial	2026-11-20 23:16:48.149487+05:30
2	contenttypes	0001_initial	2026-11-20 23:16:48.159245+05:30
3	contenttypes	0002_remove_content_type_name	2026-11-20 23:16:48.16764+05:30
4	auth	0001_initial	2026-11-20 23:16:48.209973+05:30
5	auth	0002_alter_permission_name_max_length	2026-11-20 23:16:48.216425+05:30
6	auth	0003_alter_user_email_max_length	2026-11-20 23:16:48.220311+05:30
7	auth	0004_alter_user_username_opts	2026-11-20 23:16:48.22327+05:30
8	auth	0005_alter_user_last_login_null	2026-11-20 23:16:48.22685+05:30
9	auth	0006_require_contenttypes_0002	2026-11-20 23:16:48.22866+05:30
10	auth	0007_alter_validators_add_error_messages	2026-11-20 23:16:48.233478+05:30
11	auth	0008_alter_user_username_max_length	2026-11-20 23:16:48.236342+05:30
12	auth	0009_alter_user_last_name_max_length	2026-11-20 23:16:48.239964+05:30
13	auth	0010_alter_group_name_max_length	2026-11-20 23:16:48.246557+05:30
14	auth	0011_update_proxy_permissions	2026-11-20 23:16:48.251076+05:30
15	auth	0012_alter_user_first_name_max_length	2026-11-20 23:16:48.254077+05:30
16	users	0001_initial	2026-11-20 23:16:48.327767+05:30
17	admin	0001_initial	2026-11-20 23:16:48.3486+05:30
18	admin	0002_logentry_remove_auto_add	2026-11-20 23:16:48.355271+05:30
19	admin	0003_logentry_add_action_flag_choices	2026-11-20 23:16:48.362306+05:30
20	analytics	0001_initial	2026-11-20 23:16:48.402001+05:30
21	donors	0001_initial	2026-11-20 23:16:48.421293+05:30
22	donations	0001_initial	2026-11-20 23:16:48.465738+05:30
23	donations	0002_initial	2026-11-20 23:16:48.479823+05:30
24	inventory	0001_initial	2026-11-20 23:16:48.561076+05:30
25	blood_requests	0001_initial	2026-11-20 23:16:48.59704+05:30
26	blood_requests	0002_initial	2026-11-20 23:16:48.744743+05:30
27	blood_transfers	0001_initial	2026-11-20 23:16:48.789816+05:30
28	blood_transfers	0002_initial	2026-11-20 23:16:48.807217+05:30
29	blood_transfers	0003_initial	2026-11-20 23:16:48.993128+05:30
30	donations	0003_initial	2026-11-20 23:16:49.052946+05:30
31	donors	0002_initial	2026-11-20 23:16:49.130366+05:30
32	inventory	0002_initial	2026-11-20 23:16:49.33226+05:30
33	notifications	0001_initial	2026-11-20 23:16:49.36556+05:30
34	sessions	0001_initial	2026-11-20 23:16:49.374671+05:30
35	token_blacklist	0001_initial	2026-11-20 23:26:00.663845+05:30
36	token_blacklist	0002_outstandingtoken_jti_hex	2026-11-20 23:26:00.686111+05:30
37	token_blacklist	0003_auto_20171017_2007	2026-11-20 23:26:00.72001+05:30
38	token_blacklist	0004_auto_20171017_2013	2026-11-20 23:26:00.749595+05:30
39	token_blacklist	0005_remove_outstandingtoken_jti	2026-11-20 23:26:00.771302+05:30
40	token_blacklist	0006_auto_20171017_2113	2026-11-20 23:26:00.792167+05:30
41	token_blacklist	0007_auto_20171017_2214	2026-11-20 23:26:00.900266+05:30
42	token_blacklist	0008_migrate_to_bigautofield	2026-11-20 23:26:00.978445+05:30
43	token_blacklist	0010_fix_migrate_to_bigautofield	2026-11-20 23:26:01.057427+05:30
44	token_blacklist	0011_linearizes_history	2026-11-20 23:26:01.059428+05:30
45	token_blacklist	0012_alter_outstandingtoken_user	2026-11-20 23:26:01.084507+05:30
46	token_blacklist	0013_alter_blacklistedtoken_options_and_more	2026-11-20 23:26:01.102413+05:30
47	inventory	0003_bloodtype_bloodinventory	2026-11-20 23:33:25.767086+05:30
48	blood_transfers	0004_transferrequest_cancellation_reason_and_more	2026-11-20 23:57:30.544709+05:30
49	users	0002_alter_customuser_role_alter_userroleaudit_new_role_and_more	2026-11-20 23:57:30.593174+05:30
50	analytics	0002_federatedexperimentrun_mlmodelversion_and_more	2026-12-18 23:10:18.214259+05:30
51	blood_requests	0003_bloodrequisition_approved_at_and_more	2026-12-18 23:26:09.462353+05:30
52	hospitals	0002_storagetemperaturelog	2026-12-18 23:26:09.505912+05:30
53	donors	0003_donor_registered_bank_donationappointment	2026-12-18 23:26:09.583343+05:30
54	notifications	0002_usernotification	2026-12-18 23:26:09.62516+05:30
55	users	0003_userroleaudit_assigned_from_ip	2026-12-18 23:55:48.918287+05:30
56	blood_requests	0004_sprint3_integrity_and_recall	2026-12-20 01:13:39.445956+05:30
57	inventory	0004_sprint3_integrity_and_recall	2026-12-20 01:13:39.54977+05:30
58	notifications	0003_sprint3_integrity_and_recall	2026-12-20 01:13:39.591689+05:30
59	users	0004_sprint3_integrity_and_recall	2026-12-20 01:13:39.71918+05:30
\.


--
-- Data for Name: django_session; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.django_session (session_key, session_data, expire_date) FROM stdin;
\.


--
-- Data for Name: donations_donationcamp; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.donations_donationcamp (id, created_at, updated_at, camp_name, location_address, start_date, end_date, target_units, organized_by, is_completed, blood_bank_id) FROM stdin;
\.


--
-- Data for Name: donations_donationrecord; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.donations_donationrecord (id, created_at, updated_at, donation_number, collection_date, volume_ml, donation_type, blood_bank_id, camp_id, donor_id, phlebotomist_id) FROM stdin;
\.


--
-- Data for Name: donors_donationappointment; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.donors_donationappointment (id, created_at, updated_at, scheduled_date, preferred_slot, status, notes, rejection_reason, reviewed_at, blood_bank_id, camp_id, donor_id, reviewed_by_id) FROM stdin;
\.


--
-- Data for Name: donors_donor; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.donors_donor (id, created_at, updated_at, first_name, last_name, national_id, date_of_birth, gender, blood_group, last_donation_date, is_permanently_deferred, deferral_reason, user_id, registered_bank_id) FROM stdin;
\.


--
-- Data for Name: donors_healthscreening; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.donors_healthscreening (id, created_at, updated_at, screening_date, weight_kg, hemoglobin_g_dl, systolic_bp, diastolic_bp, pulse_rate, is_eligible, notes, donor_id, screened_by_id) FROM stdin;
\.


--
-- Data for Name: hospitals_bloodbank; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.hospitals_bloodbank (id, created_at, updated_at, name, license_number, contact_email, contact_phone, address_line, city, state, postal_code, latitude, longitude, is_active) FROM stdin;
\.


--
-- Data for Name: hospitals_hospital; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.hospitals_hospital (id, created_at, updated_at, name, license_number, trauma_level, latitude, longitude, contact_phone, address_line, is_active) FROM stdin;
\.


--
-- Data for Name: hospitals_storagetemperaturelog; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.hospitals_storagetemperaturelog (id, created_at, updated_at, temperature_c, is_excursion, notes, recorded_at, recorded_by_id, storage_unit_id) FROM stdin;
\.


--
-- Data for Name: hospitals_storageunit; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.hospitals_storageunit (id, created_at, updated_at, unit_name, target_temp_min, target_temp_max, capacity_units, is_operational, blood_bank_id) FROM stdin;
\.


--
-- Data for Name: inventory_bloodcomponenttype; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.inventory_bloodcomponenttype (id, code, name, shelf_life_days, storage_temp_min, storage_temp_max, requires_agitation) FROM stdin;
\.


--
-- Data for Name: inventory_bloodinventory; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.inventory_bloodinventory (id, created_at, updated_at, blood_group, available_units, reserved_units, quarantine_units, expired_units, total_units, blood_bank_id, component_type_id) FROM stdin;
\.


--
-- Data for Name: inventory_bloodtype; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.inventory_bloodtype (id, "group", abo_type, rh_factor, can_donate_prbc_to, can_receive_prbc_from, can_donate_plasma_to, can_receive_plasma_from) FROM stdin;
\.


--
-- Data for Name: inventory_bloodunit; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.inventory_bloodunit (id, created_at, updated_at, unit_barcode, blood_group, volume_ml, status, collection_date, expiry_date, blood_bank_id, component_type_id, donation_record_id, storage_unit_id) FROM stdin;
\.


--
-- Data for Name: inventory_discardlog; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.inventory_discardlog (id, created_at, updated_at, reason, disposal_method, discard_timestamp, blood_unit_id, discarded_by_id) FROM stdin;
\.


--
-- Data for Name: inventory_infectioustestrecord; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.inventory_infectioustestrecord (id, created_at, updated_at, hiv_test, hbsag_test, hcv_test, syphilis_test, malaria_test, overall_safe, tested_at, blood_unit_id, tested_by_id) FROM stdin;
\.


--
-- Data for Name: inventory_inventoryauditlog; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.inventory_inventoryauditlog (id, created_at, updated_at, action, previous_status, new_status, reason, blood_unit_id, performed_by_id) FROM stdin;
\.


--
-- Data for Name: notifications_systemalert; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.notifications_systemalert (id, created_at, updated_at, severity, title, message, is_resolved, resolved_at, blood_bank_id) FROM stdin;
\.


--
-- Data for Name: notifications_usernotification; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.notifications_usernotification (id, created_at, updated_at, category, severity, title, message, is_read, read_at, delivery_status, delivery_detail, related_object_type, related_object_id, blood_bank_id, recipient_id) FROM stdin;
\.


--
-- Data for Name: token_blacklist_blacklistedtoken; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.token_blacklist_blacklistedtoken (id, blacklisted_at, token_id) FROM stdin;
\.


--
-- Data for Name: token_blacklist_outstandingtoken; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.token_blacklist_outstandingtoken (id, token, created_at, expires_at, user_id, jti) FROM stdin;
\.


--
-- Data for Name: users_customuser; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.users_customuser (password, last_login, is_superuser, username, first_name, last_name, email, is_staff, is_active, date_joined, id, role, phone_number, is_verified, created_at, updated_at, blood_bank_id, hospital_id) FROM stdin;
\.


--
-- Data for Name: users_customuser_groups; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.users_customuser_groups (id, customuser_id, group_id) FROM stdin;
\.


--
-- Data for Name: users_customuser_user_permissions; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.users_customuser_user_permissions (id, customuser_id, permission_id) FROM stdin;
\.


--
-- Data for Name: users_userroleaudit; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.users_userroleaudit (id, created_at, updated_at, previous_role, new_role, reason, assigned_by_id, user_id, assigned_from_ip) FROM stdin;
\.


--
-- Name: auth_group_id_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.auth_group_id_seq', 1, false);


--
-- Name: auth_group_permissions_id_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.auth_group_permissions_id_seq', 1, false);


--
-- Name: auth_permission_id_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.auth_permission_id_seq', 7400, true);


--
-- Name: django_admin_log_id_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.django_admin_log_id_seq', 1, false);


--
-- Name: django_content_type_id_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.django_content_type_id_seq', 1850, true);


--
-- Name: django_migrations_id_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.django_migrations_id_seq', 59, true);


--
-- Name: inventory_bloodcomponenttype_id_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.inventory_bloodcomponenttype_id_seq', 201, true);


--
-- Name: inventory_bloodtype_id_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.inventory_bloodtype_id_seq', 8, true);


--
-- Name: token_blacklist_blacklistedtoken_id_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.token_blacklist_blacklistedtoken_id_seq', 11, true);


--
-- Name: token_blacklist_outstandingtoken_id_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.token_blacklist_outstandingtoken_id_seq', 245, true);


--
-- Name: users_customuser_groups_id_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.users_customuser_groups_id_seq', 1, false);


--
-- Name: users_customuser_user_permissions_id_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.users_customuser_user_permissions_id_seq', 1, false);


--
-- Name: analytics_demandforecastrecord analytics_demandforecastrecord_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.analytics_demandforecastrecord
    ADD CONSTRAINT analytics_demandforecastrecord_pkey PRIMARY KEY (id);


--
-- Name: analytics_dssrecommendationrecord analytics_dssrecommendationrecord_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.analytics_dssrecommendationrecord
    ADD CONSTRAINT analytics_dssrecommendationrecord_pkey PRIMARY KEY (id);


--
-- Name: analytics_federatedclientparticipation analytics_federatedclien_round_record_id_client_i_e297b40e_uniq; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.analytics_federatedclientparticipation
    ADD CONSTRAINT analytics_federatedclien_round_record_id_client_i_e297b40e_uniq UNIQUE (round_record_id, client_id);


--
-- Name: analytics_federatedclientparticipation analytics_federatedclientparticipation_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.analytics_federatedclientparticipation
    ADD CONSTRAINT analytics_federatedclientparticipation_pkey PRIMARY KEY (id);


--
-- Name: analytics_federatedexperimentrun analytics_federatedexperimentrun_experiment_name_key; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.analytics_federatedexperimentrun
    ADD CONSTRAINT analytics_federatedexperimentrun_experiment_name_key UNIQUE (experiment_name);


--
-- Name: analytics_federatedexperimentrun analytics_federatedexperimentrun_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.analytics_federatedexperimentrun
    ADD CONSTRAINT analytics_federatedexperimentrun_pkey PRIMARY KEY (id);


--
-- Name: analytics_federatedroundrecord analytics_federatedround_experiment_run_id_round__d49472d8_uniq; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.analytics_federatedroundrecord
    ADD CONSTRAINT analytics_federatedround_experiment_run_id_round__d49472d8_uniq UNIQUE (experiment_run_id, round_number);


--
-- Name: analytics_federatedroundrecord analytics_federatedroundrecord_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.analytics_federatedroundrecord
    ADD CONSTRAINT analytics_federatedroundrecord_pkey PRIMARY KEY (id);


--
-- Name: analytics_forecastevaluationmetric analytics_forecastevaluationmetric_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.analytics_forecastevaluationmetric
    ADD CONSTRAINT analytics_forecastevaluationmetric_pkey PRIMARY KEY (id);


--
-- Name: analytics_inventoryauditsummary analytics_inventoryaudit_blood_bank_id_date_404331fc_uniq; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.analytics_inventoryauditsummary
    ADD CONSTRAINT analytics_inventoryaudit_blood_bank_id_date_404331fc_uniq UNIQUE (blood_bank_id, date);


--
-- Name: analytics_inventoryauditsummary analytics_inventoryauditsummary_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.analytics_inventoryauditsummary
    ADD CONSTRAINT analytics_inventoryauditsummary_pkey PRIMARY KEY (id);


--
-- Name: analytics_mlmodelversion analytics_mlmodelversion_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.analytics_mlmodelversion
    ADD CONSTRAINT analytics_mlmodelversion_pkey PRIMARY KEY (id);


--
-- Name: analytics_mlmodelversion analytics_mlmodelversion_version_tag_key; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.analytics_mlmodelversion
    ADD CONSTRAINT analytics_mlmodelversion_version_tag_key UNIQUE (version_tag);


--
-- Name: analytics_shapexplanationlog analytics_shapexplanationlog_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.analytics_shapexplanationlog
    ADD CONSTRAINT analytics_shapexplanationlog_pkey PRIMARY KEY (id);


--
-- Name: analytics_transfermetric analytics_transfermetric_date_key; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.analytics_transfermetric
    ADD CONSTRAINT analytics_transfermetric_date_key UNIQUE (date);


--
-- Name: analytics_transfermetric analytics_transfermetric_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.analytics_transfermetric
    ADD CONSTRAINT analytics_transfermetric_pkey PRIMARY KEY (id);


--
-- Name: auth_group auth_group_name_key; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.auth_group
    ADD CONSTRAINT auth_group_name_key UNIQUE (name);


--
-- Name: auth_group_permissions auth_group_permissions_group_id_permission_id_0cd325b0_uniq; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.auth_group_permissions
    ADD CONSTRAINT auth_group_permissions_group_id_permission_id_0cd325b0_uniq UNIQUE (group_id, permission_id);


--
-- Name: auth_group_permissions auth_group_permissions_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.auth_group_permissions
    ADD CONSTRAINT auth_group_permissions_pkey PRIMARY KEY (id);


--
-- Name: auth_group auth_group_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.auth_group
    ADD CONSTRAINT auth_group_pkey PRIMARY KEY (id);


--
-- Name: auth_permission auth_permission_content_type_id_codename_01ab375a_uniq; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.auth_permission
    ADD CONSTRAINT auth_permission_content_type_id_codename_01ab375a_uniq UNIQUE (content_type_id, codename);


--
-- Name: auth_permission auth_permission_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.auth_permission
    ADD CONSTRAINT auth_permission_pkey PRIMARY KEY (id);


--
-- Name: blood_requests_bloodrequisition blood_requests_bloodrequisition_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.blood_requests_bloodrequisition
    ADD CONSTRAINT blood_requests_bloodrequisition_pkey PRIMARY KEY (id);


--
-- Name: blood_requests_bloodrequisition blood_requests_bloodrequisition_requisition_number_key; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.blood_requests_bloodrequisition
    ADD CONSTRAINT blood_requests_bloodrequisition_requisition_number_key UNIQUE (requisition_number);


--
-- Name: blood_requests_fulfillmentlog blood_requests_fulfillmentlog_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.blood_requests_fulfillmentlog
    ADD CONSTRAINT blood_requests_fulfillmentlog_pkey PRIMARY KEY (id);


--
-- Name: blood_requests_requisitionauditevent blood_requests_requisitionauditevent_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.blood_requests_requisitionauditevent
    ADD CONSTRAINT blood_requests_requisitionauditevent_pkey PRIMARY KEY (id);


--
-- Name: blood_requests_requisitionitem blood_requests_requisitionitem_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.blood_requests_requisitionitem
    ADD CONSTRAINT blood_requests_requisitionitem_pkey PRIMARY KEY (id);


--
-- Name: blood_transfers_bloodbanklocation blood_transfers_bloodbanklocation_blood_bank_id_key; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.blood_transfers_bloodbanklocation
    ADD CONSTRAINT blood_transfers_bloodbanklocation_blood_bank_id_key UNIQUE (blood_bank_id);


--
-- Name: blood_transfers_bloodbanklocation blood_transfers_bloodbanklocation_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.blood_transfers_bloodbanklocation
    ADD CONSTRAINT blood_transfers_bloodbanklocation_pkey PRIMARY KEY (id);


--
-- Name: blood_transfers_bloodtransferitem blood_transfers_bloodtra_transfer_id_blood_unit_i_0f3f2f1f_uniq; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.blood_transfers_bloodtransferitem
    ADD CONSTRAINT blood_transfers_bloodtra_transfer_id_blood_unit_i_0f3f2f1f_uniq UNIQUE (transfer_id, blood_unit_id);


--
-- Name: blood_transfers_bloodtransferitem blood_transfers_bloodtransferitem_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.blood_transfers_bloodtransferitem
    ADD CONSTRAINT blood_transfers_bloodtransferitem_pkey PRIMARY KEY (id);


--
-- Name: blood_transfers_coldchainlog blood_transfers_coldchainlog_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.blood_transfers_coldchainlog
    ADD CONSTRAINT blood_transfers_coldchainlog_pkey PRIMARY KEY (id);


--
-- Name: blood_transfers_shortagereport blood_transfers_shortagereport_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.blood_transfers_shortagereport
    ADD CONSTRAINT blood_transfers_shortagereport_pkey PRIMARY KEY (id);


--
-- Name: blood_transfers_shortagereport blood_transfers_shortagereport_report_number_key; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.blood_transfers_shortagereport
    ADD CONSTRAINT blood_transfers_shortagereport_report_number_key UNIQUE (report_number);


--
-- Name: blood_transfers_surpluslisting blood_transfers_surpluslisting_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.blood_transfers_surpluslisting
    ADD CONSTRAINT blood_transfers_surpluslisting_pkey PRIMARY KEY (id);


--
-- Name: blood_transfers_transferapproval blood_transfers_transferapproval_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.blood_transfers_transferapproval
    ADD CONSTRAINT blood_transfers_transferapproval_pkey PRIMARY KEY (id);


--
-- Name: blood_transfers_transferdispatch blood_transfers_transferdispatch_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.blood_transfers_transferdispatch
    ADD CONSTRAINT blood_transfers_transferdispatch_pkey PRIMARY KEY (id);


--
-- Name: blood_transfers_transferdispatch blood_transfers_transferdispatch_transfer_request_id_key; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.blood_transfers_transferdispatch
    ADD CONSTRAINT blood_transfers_transferdispatch_transfer_request_id_key UNIQUE (transfer_request_id);


--
-- Name: blood_transfers_transferrecommendation blood_transfers_transferrecommendation_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.blood_transfers_transferrecommendation
    ADD CONSTRAINT blood_transfers_transferrecommendation_pkey PRIMARY KEY (id);


--
-- Name: blood_transfers_transferrecommendation blood_transfers_transferrecommendation_transfer_request_id_key; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.blood_transfers_transferrecommendation
    ADD CONSTRAINT blood_transfers_transferrecommendation_transfer_request_id_key UNIQUE (transfer_request_id);


--
-- Name: blood_transfers_transferrequest blood_transfers_transferrequest_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.blood_transfers_transferrequest
    ADD CONSTRAINT blood_transfers_transferrequest_pkey PRIMARY KEY (id);


--
-- Name: blood_transfers_transferrequest blood_transfers_transferrequest_request_number_key; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.blood_transfers_transferrequest
    ADD CONSTRAINT blood_transfers_transferrequest_request_number_key UNIQUE (request_number);


--
-- Name: django_admin_log django_admin_log_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.django_admin_log
    ADD CONSTRAINT django_admin_log_pkey PRIMARY KEY (id);


--
-- Name: django_content_type django_content_type_app_label_model_76bd3d3b_uniq; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.django_content_type
    ADD CONSTRAINT django_content_type_app_label_model_76bd3d3b_uniq UNIQUE (app_label, model);


--
-- Name: django_content_type django_content_type_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.django_content_type
    ADD CONSTRAINT django_content_type_pkey PRIMARY KEY (id);


--
-- Name: django_migrations django_migrations_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.django_migrations
    ADD CONSTRAINT django_migrations_pkey PRIMARY KEY (id);


--
-- Name: django_session django_session_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.django_session
    ADD CONSTRAINT django_session_pkey PRIMARY KEY (session_key);


--
-- Name: donations_donationcamp donations_donationcamp_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.donations_donationcamp
    ADD CONSTRAINT donations_donationcamp_pkey PRIMARY KEY (id);


--
-- Name: donations_donationrecord donations_donationrecord_donation_number_key; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.donations_donationrecord
    ADD CONSTRAINT donations_donationrecord_donation_number_key UNIQUE (donation_number);


--
-- Name: donations_donationrecord donations_donationrecord_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.donations_donationrecord
    ADD CONSTRAINT donations_donationrecord_pkey PRIMARY KEY (id);


--
-- Name: donors_donationappointment donors_donationappointment_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.donors_donationappointment
    ADD CONSTRAINT donors_donationappointment_pkey PRIMARY KEY (id);


--
-- Name: donors_donor donors_donor_national_id_key; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.donors_donor
    ADD CONSTRAINT donors_donor_national_id_key UNIQUE (national_id);


--
-- Name: donors_donor donors_donor_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.donors_donor
    ADD CONSTRAINT donors_donor_pkey PRIMARY KEY (id);


--
-- Name: donors_donor donors_donor_user_id_key; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.donors_donor
    ADD CONSTRAINT donors_donor_user_id_key UNIQUE (user_id);


--
-- Name: donors_healthscreening donors_healthscreening_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.donors_healthscreening
    ADD CONSTRAINT donors_healthscreening_pkey PRIMARY KEY (id);


--
-- Name: hospitals_bloodbank hospitals_bloodbank_license_number_key; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.hospitals_bloodbank
    ADD CONSTRAINT hospitals_bloodbank_license_number_key UNIQUE (license_number);


--
-- Name: hospitals_bloodbank hospitals_bloodbank_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.hospitals_bloodbank
    ADD CONSTRAINT hospitals_bloodbank_pkey PRIMARY KEY (id);


--
-- Name: hospitals_hospital hospitals_hospital_license_number_key; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.hospitals_hospital
    ADD CONSTRAINT hospitals_hospital_license_number_key UNIQUE (license_number);


--
-- Name: hospitals_hospital hospitals_hospital_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.hospitals_hospital
    ADD CONSTRAINT hospitals_hospital_pkey PRIMARY KEY (id);


--
-- Name: hospitals_storagetemperaturelog hospitals_storagetemperaturelog_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.hospitals_storagetemperaturelog
    ADD CONSTRAINT hospitals_storagetemperaturelog_pkey PRIMARY KEY (id);


--
-- Name: hospitals_storageunit hospitals_storageunit_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.hospitals_storageunit
    ADD CONSTRAINT hospitals_storageunit_pkey PRIMARY KEY (id);


--
-- Name: inventory_bloodcomponenttype inventory_bloodcomponenttype_code_key; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.inventory_bloodcomponenttype
    ADD CONSTRAINT inventory_bloodcomponenttype_code_key UNIQUE (code);


--
-- Name: inventory_bloodcomponenttype inventory_bloodcomponenttype_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.inventory_bloodcomponenttype
    ADD CONSTRAINT inventory_bloodcomponenttype_pkey PRIMARY KEY (id);


--
-- Name: inventory_bloodinventory inventory_bloodinventory_blood_bank_id_blood_grou_81d0ce23_uniq; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.inventory_bloodinventory
    ADD CONSTRAINT inventory_bloodinventory_blood_bank_id_blood_grou_81d0ce23_uniq UNIQUE (blood_bank_id, blood_group, component_type_id);


--
-- Name: inventory_bloodinventory inventory_bloodinventory_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.inventory_bloodinventory
    ADD CONSTRAINT inventory_bloodinventory_pkey PRIMARY KEY (id);


--
-- Name: inventory_bloodtype inventory_bloodtype_group_key; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.inventory_bloodtype
    ADD CONSTRAINT inventory_bloodtype_group_key UNIQUE ("group");


--
-- Name: inventory_bloodtype inventory_bloodtype_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.inventory_bloodtype
    ADD CONSTRAINT inventory_bloodtype_pkey PRIMARY KEY (id);


--
-- Name: inventory_bloodunit inventory_bloodunit_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.inventory_bloodunit
    ADD CONSTRAINT inventory_bloodunit_pkey PRIMARY KEY (id);


--
-- Name: inventory_bloodunit inventory_bloodunit_unit_barcode_key; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.inventory_bloodunit
    ADD CONSTRAINT inventory_bloodunit_unit_barcode_key UNIQUE (unit_barcode);


--
-- Name: inventory_discardlog inventory_discardlog_blood_unit_id_key; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.inventory_discardlog
    ADD CONSTRAINT inventory_discardlog_blood_unit_id_key UNIQUE (blood_unit_id);


--
-- Name: inventory_discardlog inventory_discardlog_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.inventory_discardlog
    ADD CONSTRAINT inventory_discardlog_pkey PRIMARY KEY (id);


--
-- Name: inventory_infectioustestrecord inventory_infectioustestrecord_blood_unit_id_key; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.inventory_infectioustestrecord
    ADD CONSTRAINT inventory_infectioustestrecord_blood_unit_id_key UNIQUE (blood_unit_id);


--
-- Name: inventory_infectioustestrecord inventory_infectioustestrecord_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.inventory_infectioustestrecord
    ADD CONSTRAINT inventory_infectioustestrecord_pkey PRIMARY KEY (id);


--
-- Name: inventory_inventoryauditlog inventory_inventoryauditlog_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.inventory_inventoryauditlog
    ADD CONSTRAINT inventory_inventoryauditlog_pkey PRIMARY KEY (id);


--
-- Name: notifications_systemalert notifications_systemalert_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.notifications_systemalert
    ADD CONSTRAINT notifications_systemalert_pkey PRIMARY KEY (id);


--
-- Name: notifications_usernotification notifications_usernotification_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.notifications_usernotification
    ADD CONSTRAINT notifications_usernotification_pkey PRIMARY KEY (id);


--
-- Name: token_blacklist_blacklistedtoken token_blacklist_blacklistedtoken_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.token_blacklist_blacklistedtoken
    ADD CONSTRAINT token_blacklist_blacklistedtoken_pkey PRIMARY KEY (id);


--
-- Name: token_blacklist_blacklistedtoken token_blacklist_blacklistedtoken_token_id_key; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.token_blacklist_blacklistedtoken
    ADD CONSTRAINT token_blacklist_blacklistedtoken_token_id_key UNIQUE (token_id);


--
-- Name: token_blacklist_outstandingtoken token_blacklist_outstandingtoken_jti_hex_d9bdf6f7_uniq; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.token_blacklist_outstandingtoken
    ADD CONSTRAINT token_blacklist_outstandingtoken_jti_hex_d9bdf6f7_uniq UNIQUE (jti);


--
-- Name: token_blacklist_outstandingtoken token_blacklist_outstandingtoken_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.token_blacklist_outstandingtoken
    ADD CONSTRAINT token_blacklist_outstandingtoken_pkey PRIMARY KEY (id);


--
-- Name: users_customuser_groups users_customuser_groups_customuser_id_group_id_76b619e3_uniq; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.users_customuser_groups
    ADD CONSTRAINT users_customuser_groups_customuser_id_group_id_76b619e3_uniq UNIQUE (customuser_id, group_id);


--
-- Name: users_customuser_groups users_customuser_groups_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.users_customuser_groups
    ADD CONSTRAINT users_customuser_groups_pkey PRIMARY KEY (id);


--
-- Name: users_customuser users_customuser_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.users_customuser
    ADD CONSTRAINT users_customuser_pkey PRIMARY KEY (id);


--
-- Name: users_customuser_user_permissions users_customuser_user_pe_customuser_id_permission_7a7debf6_uniq; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.users_customuser_user_permissions
    ADD CONSTRAINT users_customuser_user_pe_customuser_id_permission_7a7debf6_uniq UNIQUE (customuser_id, permission_id);


--
-- Name: users_customuser_user_permissions users_customuser_user_permissions_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.users_customuser_user_permissions
    ADD CONSTRAINT users_customuser_user_permissions_pkey PRIMARY KEY (id);


--
-- Name: users_customuser users_customuser_username_key; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.users_customuser
    ADD CONSTRAINT users_customuser_username_key UNIQUE (username);


--
-- Name: users_userroleaudit users_userroleaudit_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.users_userroleaudit
    ADD CONSTRAINT users_userroleaudit_pkey PRIMARY KEY (id);


--
-- Name: analytics_demandforecast_reference_bank_code_123f8d4b_like; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX analytics_demandforecast_reference_bank_code_123f8d4b_like ON public.analytics_demandforecastrecord USING btree (reference_bank_code varchar_pattern_ops);


--
-- Name: analytics_demandforecastrecord_blood_bank_id_f58cae5a; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX analytics_demandforecastrecord_blood_bank_id_f58cae5a ON public.analytics_demandforecastrecord USING btree (blood_bank_id);


--
-- Name: analytics_demandforecastrecord_created_at_5a3fe758; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX analytics_demandforecastrecord_created_at_5a3fe758 ON public.analytics_demandforecastrecord USING btree (created_at);


--
-- Name: analytics_demandforecastrecord_created_by_id_c60638c3; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX analytics_demandforecastrecord_created_by_id_c60638c3 ON public.analytics_demandforecastrecord USING btree (created_by_id);


--
-- Name: analytics_demandforecastrecord_model_version_id_072c963c; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX analytics_demandforecastrecord_model_version_id_072c963c ON public.analytics_demandforecastrecord USING btree (model_version_id);


--
-- Name: analytics_demandforecastrecord_reference_bank_code_123f8d4b; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX analytics_demandforecastrecord_reference_bank_code_123f8d4b ON public.analytics_demandforecastrecord USING btree (reference_bank_code);


--
-- Name: analytics_dssrecommendationrecord_created_at_ac79ab07; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX analytics_dssrecommendationrecord_created_at_ac79ab07 ON public.analytics_dssrecommendationrecord USING btree (created_at);


--
-- Name: analytics_dssrecommendationrecord_forecast_record_id_108d90d7; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX analytics_dssrecommendationrecord_forecast_record_id_108d90d7 ON public.analytics_dssrecommendationrecord USING btree (forecast_record_id);


--
-- Name: analytics_dssrecommendationrecord_model_version_id_ddd99656; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX analytics_dssrecommendationrecord_model_version_id_ddd99656 ON public.analytics_dssrecommendationrecord USING btree (model_version_id);


--
-- Name: analytics_dssrecommendationrecord_requesting_bank_id_d908ad05; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX analytics_dssrecommendationrecord_requesting_bank_id_d908ad05 ON public.analytics_dssrecommendationrecord USING btree (requesting_bank_id);


--
-- Name: analytics_dssrecommendationrecord_shortage_report_id_692d8449; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX analytics_dssrecommendationrecord_shortage_report_id_692d8449 ON public.analytics_dssrecommendationrecord USING btree (shortage_report_id);


--
-- Name: analytics_dssrecommendationrecord_supplying_bank_id_47d94725; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX analytics_dssrecommendationrecord_supplying_bank_id_47d94725 ON public.analytics_dssrecommendationrecord USING btree (supplying_bank_id);


--
-- Name: analytics_federatedclientparticipation_client_id_3249f80c; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX analytics_federatedclientparticipation_client_id_3249f80c ON public.analytics_federatedclientparticipation USING btree (client_id);


--
-- Name: analytics_federatedclientparticipation_client_id_3249f80c_like; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX analytics_federatedclientparticipation_client_id_3249f80c_like ON public.analytics_federatedclientparticipation USING btree (client_id varchar_pattern_ops);


--
-- Name: analytics_federatedclientparticipation_created_at_a603e754; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX analytics_federatedclientparticipation_created_at_a603e754 ON public.analytics_federatedclientparticipation USING btree (created_at);


--
-- Name: analytics_federatedclientparticipation_round_record_id_c07065d2; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX analytics_federatedclientparticipation_round_record_id_c07065d2 ON public.analytics_federatedclientparticipation USING btree (round_record_id);


--
-- Name: analytics_federatedexperim_global_model_version_id_cab0c361; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX analytics_federatedexperim_global_model_version_id_cab0c361 ON public.analytics_federatedexperimentrun USING btree (global_model_version_id);


--
-- Name: analytics_federatedexperimentrun_created_at_88182e79; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX analytics_federatedexperimentrun_created_at_88182e79 ON public.analytics_federatedexperimentrun USING btree (created_at);


--
-- Name: analytics_federatedexperimentrun_experiment_name_c79c1bcf_like; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX analytics_federatedexperimentrun_experiment_name_c79c1bcf_like ON public.analytics_federatedexperimentrun USING btree (experiment_name varchar_pattern_ops);


--
-- Name: analytics_federatedroundrecord_created_at_757d6886; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX analytics_federatedroundrecord_created_at_757d6886 ON public.analytics_federatedroundrecord USING btree (created_at);


--
-- Name: analytics_federatedroundrecord_experiment_run_id_9886d6ec; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX analytics_federatedroundrecord_experiment_run_id_9886d6ec ON public.analytics_federatedroundrecord USING btree (experiment_run_id);


--
-- Name: analytics_forecastevaluationmetric_created_at_25bbc6d1; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX analytics_forecastevaluationmetric_created_at_25bbc6d1 ON public.analytics_forecastevaluationmetric USING btree (created_at);


--
-- Name: analytics_forecastevaluationmetric_experiment_run_id_09fe6b0e; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX analytics_forecastevaluationmetric_experiment_run_id_09fe6b0e ON public.analytics_forecastevaluationmetric USING btree (experiment_run_id);


--
-- Name: analytics_forecastevaluationmetric_model_version_id_3e22505f; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX analytics_forecastevaluationmetric_model_version_id_3e22505f ON public.analytics_forecastevaluationmetric USING btree (model_version_id);


--
-- Name: analytics_inventoryauditsummary_blood_bank_id_e944c485; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX analytics_inventoryauditsummary_blood_bank_id_e944c485 ON public.analytics_inventoryauditsummary USING btree (blood_bank_id);


--
-- Name: analytics_inventoryauditsummary_created_at_e90b0e35; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX analytics_inventoryauditsummary_created_at_e90b0e35 ON public.analytics_inventoryauditsummary USING btree (created_at);


--
-- Name: analytics_inventoryauditsummary_date_813e80b4; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX analytics_inventoryauditsummary_date_813e80b4 ON public.analytics_inventoryauditsummary USING btree (date);


--
-- Name: analytics_mlmodelversion_created_at_030a39ce; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX analytics_mlmodelversion_created_at_030a39ce ON public.analytics_mlmodelversion USING btree (created_at);


--
-- Name: analytics_mlmodelversion_model_type_0a14f1df; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX analytics_mlmodelversion_model_type_0a14f1df ON public.analytics_mlmodelversion USING btree (model_type);


--
-- Name: analytics_mlmodelversion_model_type_0a14f1df_like; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX analytics_mlmodelversion_model_type_0a14f1df_like ON public.analytics_mlmodelversion USING btree (model_type varchar_pattern_ops);


--
-- Name: analytics_mlmodelversion_version_tag_574d696d_like; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX analytics_mlmodelversion_version_tag_574d696d_like ON public.analytics_mlmodelversion USING btree (version_tag varchar_pattern_ops);


--
-- Name: analytics_shapexplanationlog_blood_bank_ref_273bfda3; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX analytics_shapexplanationlog_blood_bank_ref_273bfda3 ON public.analytics_shapexplanationlog USING btree (blood_bank_ref);


--
-- Name: analytics_shapexplanationlog_blood_bank_ref_273bfda3_like; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX analytics_shapexplanationlog_blood_bank_ref_273bfda3_like ON public.analytics_shapexplanationlog USING btree (blood_bank_ref varchar_pattern_ops);


--
-- Name: analytics_shapexplanationlog_created_at_d3f1f287; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX analytics_shapexplanationlog_created_at_d3f1f287 ON public.analytics_shapexplanationlog USING btree (created_at);


--
-- Name: analytics_shapexplanationlog_created_by_id_cdf721ed; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX analytics_shapexplanationlog_created_by_id_cdf721ed ON public.analytics_shapexplanationlog USING btree (created_by_id);


--
-- Name: analytics_shapexplanationlog_model_version_id_2da47962; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX analytics_shapexplanationlog_model_version_id_2da47962 ON public.analytics_shapexplanationlog USING btree (model_version_id);


--
-- Name: analytics_transfermetric_created_at_5ce62b68; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX analytics_transfermetric_created_at_5ce62b68 ON public.analytics_transfermetric USING btree (created_at);


--
-- Name: auth_group_name_a6ea08ec_like; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX auth_group_name_a6ea08ec_like ON public.auth_group USING btree (name varchar_pattern_ops);


--
-- Name: auth_group_permissions_group_id_b120cbf9; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX auth_group_permissions_group_id_b120cbf9 ON public.auth_group_permissions USING btree (group_id);


--
-- Name: auth_group_permissions_permission_id_84c5c92e; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX auth_group_permissions_permission_id_84c5c92e ON public.auth_group_permissions USING btree (permission_id);


--
-- Name: auth_permission_content_type_id_2f476e4b; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX auth_permission_content_type_id_2f476e4b ON public.auth_permission USING btree (content_type_id);


--
-- Name: blood_reque_requisi_0a3cd1_idx; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX blood_reque_requisi_0a3cd1_idx ON public.blood_requests_requisitionauditevent USING btree (requisition_id, created_at);


--
-- Name: blood_reque_status_0c73d9_idx; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX blood_reque_status_0c73d9_idx ON public.blood_requests_bloodrequisition USING btree (status, urgency);


--
-- Name: blood_reque_target__f8375c_idx; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX blood_reque_target__f8375c_idx ON public.blood_requests_bloodrequisition USING btree (target_blood_bank_id, status);


--
-- Name: blood_requests_bloodrequ_requisition_number_d7ee4d27_like; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX blood_requests_bloodrequ_requisition_number_d7ee4d27_like ON public.blood_requests_bloodrequisition USING btree (requisition_number varchar_pattern_ops);


--
-- Name: blood_requests_bloodrequisition_approved_by_id_2414910b; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX blood_requests_bloodrequisition_approved_by_id_2414910b ON public.blood_requests_bloodrequisition USING btree (approved_by_id);


--
-- Name: blood_requests_bloodrequisition_created_at_84c53c08; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX blood_requests_bloodrequisition_created_at_84c53c08 ON public.blood_requests_bloodrequisition USING btree (created_at);


--
-- Name: blood_requests_bloodrequisition_hospital_id_63884742; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX blood_requests_bloodrequisition_hospital_id_63884742 ON public.blood_requests_bloodrequisition USING btree (hospital_id);


--
-- Name: blood_requests_bloodrequisition_requested_by_id_4c337d55; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX blood_requests_bloodrequisition_requested_by_id_4c337d55 ON public.blood_requests_bloodrequisition USING btree (requested_by_id);


--
-- Name: blood_requests_bloodrequisition_status_ee217895; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX blood_requests_bloodrequisition_status_ee217895 ON public.blood_requests_bloodrequisition USING btree (status);


--
-- Name: blood_requests_bloodrequisition_status_ee217895_like; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX blood_requests_bloodrequisition_status_ee217895_like ON public.blood_requests_bloodrequisition USING btree (status varchar_pattern_ops);


--
-- Name: blood_requests_bloodrequisition_target_blood_bank_id_a041664b; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX blood_requests_bloodrequisition_target_blood_bank_id_a041664b ON public.blood_requests_bloodrequisition USING btree (target_blood_bank_id);


--
-- Name: blood_requests_bloodrequisition_urgency_3f43fd28; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX blood_requests_bloodrequisition_urgency_3f43fd28 ON public.blood_requests_bloodrequisition USING btree (urgency);


--
-- Name: blood_requests_bloodrequisition_urgency_3f43fd28_like; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX blood_requests_bloodrequisition_urgency_3f43fd28_like ON public.blood_requests_bloodrequisition USING btree (urgency varchar_pattern_ops);


--
-- Name: blood_requests_fulfillmentlog_allocated_by_id_beae8126; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX blood_requests_fulfillmentlog_allocated_by_id_beae8126 ON public.blood_requests_fulfillmentlog USING btree (allocated_by_id);


--
-- Name: blood_requests_fulfillmentlog_blood_unit_id_516d2642; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX blood_requests_fulfillmentlog_blood_unit_id_516d2642 ON public.blood_requests_fulfillmentlog USING btree (blood_unit_id);


--
-- Name: blood_requests_fulfillmentlog_created_at_e04b4e8a; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX blood_requests_fulfillmentlog_created_at_e04b4e8a ON public.blood_requests_fulfillmentlog USING btree (created_at);


--
-- Name: blood_requests_fulfillmentlog_requisition_item_id_13d812f6; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX blood_requests_fulfillmentlog_requisition_item_id_13d812f6 ON public.blood_requests_fulfillmentlog USING btree (requisition_item_id);


--
-- Name: blood_requests_requisitionauditevent_actor_id_f5c17ad2; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX blood_requests_requisitionauditevent_actor_id_f5c17ad2 ON public.blood_requests_requisitionauditevent USING btree (actor_id);


--
-- Name: blood_requests_requisitionauditevent_created_at_ce8a55d0; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX blood_requests_requisitionauditevent_created_at_ce8a55d0 ON public.blood_requests_requisitionauditevent USING btree (created_at);


--
-- Name: blood_requests_requisitionauditevent_requisition_id_52e4afdd; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX blood_requests_requisitionauditevent_requisition_id_52e4afdd ON public.blood_requests_requisitionauditevent USING btree (requisition_id);


--
-- Name: blood_requests_requisitionitem_component_type_id_19cc8b7b; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX blood_requests_requisitionitem_component_type_id_19cc8b7b ON public.blood_requests_requisitionitem USING btree (component_type_id);


--
-- Name: blood_requests_requisitionitem_created_at_a21986c5; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX blood_requests_requisitionitem_created_at_a21986c5 ON public.blood_requests_requisitionitem USING btree (created_at);


--
-- Name: blood_requests_requisitionitem_requisition_id_ef8cd99d; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX blood_requests_requisitionitem_requisition_id_ef8cd99d ON public.blood_requests_requisitionitem USING btree (requisition_id);


--
-- Name: blood_trans_blood_b_eb1213_idx; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX blood_trans_blood_b_eb1213_idx ON public.blood_transfers_shortagereport USING btree (blood_bank_id, is_active);


--
-- Name: blood_trans_blood_g_8da028_idx; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX blood_trans_blood_g_8da028_idx ON public.blood_transfers_shortagereport USING btree (blood_group, component_type_id, is_active);


--
-- Name: blood_transfers_bloodbanklocation_created_at_b33b7b66; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX blood_transfers_bloodbanklocation_created_at_b33b7b66 ON public.blood_transfers_bloodbanklocation USING btree (created_at);


--
-- Name: blood_transfers_bloodtransferitem_blood_unit_id_5277c3bd; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX blood_transfers_bloodtransferitem_blood_unit_id_5277c3bd ON public.blood_transfers_bloodtransferitem USING btree (blood_unit_id);


--
-- Name: blood_transfers_bloodtransferitem_created_at_bebc6c8e; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX blood_transfers_bloodtransferitem_created_at_bebc6c8e ON public.blood_transfers_bloodtransferitem USING btree (created_at);


--
-- Name: blood_transfers_bloodtransferitem_status_cdbd2a20; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX blood_transfers_bloodtransferitem_status_cdbd2a20 ON public.blood_transfers_bloodtransferitem USING btree (status);


--
-- Name: blood_transfers_bloodtransferitem_status_cdbd2a20_like; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX blood_transfers_bloodtransferitem_status_cdbd2a20_like ON public.blood_transfers_bloodtransferitem USING btree (status varchar_pattern_ops);


--
-- Name: blood_transfers_bloodtransferitem_transfer_id_f1f8da05; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX blood_transfers_bloodtransferitem_transfer_id_f1f8da05 ON public.blood_transfers_bloodtransferitem USING btree (transfer_id);


--
-- Name: blood_transfers_coldchainlog_created_at_7169cccd; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX blood_transfers_coldchainlog_created_at_7169cccd ON public.blood_transfers_coldchainlog USING btree (created_at);


--
-- Name: blood_transfers_coldchainlog_dispatch_id_b3059481; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX blood_transfers_coldchainlog_dispatch_id_b3059481 ON public.blood_transfers_coldchainlog USING btree (dispatch_id);


--
-- Name: blood_transfers_shortagereport_blood_bank_id_f18d5d64; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX blood_transfers_shortagereport_blood_bank_id_f18d5d64 ON public.blood_transfers_shortagereport USING btree (blood_bank_id);


--
-- Name: blood_transfers_shortagereport_component_type_id_d3bbe9d2; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX blood_transfers_shortagereport_component_type_id_d3bbe9d2 ON public.blood_transfers_shortagereport USING btree (component_type_id);


--
-- Name: blood_transfers_shortagereport_created_at_b601f2d0; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX blood_transfers_shortagereport_created_at_b601f2d0 ON public.blood_transfers_shortagereport USING btree (created_at);


--
-- Name: blood_transfers_shortagereport_is_active_381c0ce0; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX blood_transfers_shortagereport_is_active_381c0ce0 ON public.blood_transfers_shortagereport USING btree (is_active);


--
-- Name: blood_transfers_shortagereport_report_number_3825598c_like; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX blood_transfers_shortagereport_report_number_3825598c_like ON public.blood_transfers_shortagereport USING btree (report_number varchar_pattern_ops);


--
-- Name: blood_transfers_shortagereport_reported_by_id_acefd3f6; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX blood_transfers_shortagereport_reported_by_id_acefd3f6 ON public.blood_transfers_shortagereport USING btree (reported_by_id);


--
-- Name: blood_transfers_shortagereport_urgency_43475324; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX blood_transfers_shortagereport_urgency_43475324 ON public.blood_transfers_shortagereport USING btree (urgency);


--
-- Name: blood_transfers_shortagereport_urgency_43475324_like; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX blood_transfers_shortagereport_urgency_43475324_like ON public.blood_transfers_shortagereport USING btree (urgency varchar_pattern_ops);


--
-- Name: blood_transfers_surpluslisting_blood_bank_id_c2573761; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX blood_transfers_surpluslisting_blood_bank_id_c2573761 ON public.blood_transfers_surpluslisting USING btree (blood_bank_id);


--
-- Name: blood_transfers_surpluslisting_component_type_id_5954401c; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX blood_transfers_surpluslisting_component_type_id_5954401c ON public.blood_transfers_surpluslisting USING btree (component_type_id);


--
-- Name: blood_transfers_surpluslisting_created_at_76d8df9b; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX blood_transfers_surpluslisting_created_at_76d8df9b ON public.blood_transfers_surpluslisting USING btree (created_at);


--
-- Name: blood_transfers_transferapproval_approver_id_d19bc6d5; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX blood_transfers_transferapproval_approver_id_d19bc6d5 ON public.blood_transfers_transferapproval USING btree (approver_id);


--
-- Name: blood_transfers_transferapproval_created_at_b5626c53; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX blood_transfers_transferapproval_created_at_b5626c53 ON public.blood_transfers_transferapproval USING btree (created_at);


--
-- Name: blood_transfers_transferapproval_transfer_id_4311367f; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX blood_transfers_transferapproval_transfer_id_4311367f ON public.blood_transfers_transferapproval USING btree (transfer_id);


--
-- Name: blood_transfers_transferdispatch_created_at_3bdf3eca; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX blood_transfers_transferdispatch_created_at_3bdf3eca ON public.blood_transfers_transferdispatch USING btree (created_at);


--
-- Name: blood_transfers_transferdispatch_receiving_officer_id_7da313a2; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX blood_transfers_transferdispatch_receiving_officer_id_7da313a2 ON public.blood_transfers_transferdispatch USING btree (receiving_officer_id);


--
-- Name: blood_transfers_transferrecommendation_created_at_4f0adf28; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX blood_transfers_transferrecommendation_created_at_4f0adf28 ON public.blood_transfers_transferrecommendation USING btree (created_at);


--
-- Name: blood_transfers_transferrequest_component_type_id_275b4686; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX blood_transfers_transferrequest_component_type_id_275b4686 ON public.blood_transfers_transferrequest USING btree (component_type_id);


--
-- Name: blood_transfers_transferrequest_created_at_736225d9; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX blood_transfers_transferrequest_created_at_736225d9 ON public.blood_transfers_transferrequest USING btree (created_at);


--
-- Name: blood_transfers_transferrequest_request_number_5d28a92f_like; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX blood_transfers_transferrequest_request_number_5d28a92f_like ON public.blood_transfers_transferrequest USING btree (request_number varchar_pattern_ops);


--
-- Name: blood_transfers_transferrequest_requester_officer_id_87663b13; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX blood_transfers_transferrequest_requester_officer_id_87663b13 ON public.blood_transfers_transferrequest USING btree (requester_officer_id);


--
-- Name: blood_transfers_transferrequest_requesting_bank_id_a3db868a; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX blood_transfers_transferrequest_requesting_bank_id_a3db868a ON public.blood_transfers_transferrequest USING btree (requesting_bank_id);


--
-- Name: blood_transfers_transferrequest_shortage_report_id_77c27581; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX blood_transfers_transferrequest_shortage_report_id_77c27581 ON public.blood_transfers_transferrequest USING btree (shortage_report_id);


--
-- Name: blood_transfers_transferrequest_status_33149e80; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX blood_transfers_transferrequest_status_33149e80 ON public.blood_transfers_transferrequest USING btree (status);


--
-- Name: blood_transfers_transferrequest_status_33149e80_like; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX blood_transfers_transferrequest_status_33149e80_like ON public.blood_transfers_transferrequest USING btree (status varchar_pattern_ops);


--
-- Name: blood_transfers_transferrequest_supplier_officer_id_1f48e747; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX blood_transfers_transferrequest_supplier_officer_id_1f48e747 ON public.blood_transfers_transferrequest USING btree (supplier_officer_id);


--
-- Name: blood_transfers_transferrequest_supplying_bank_id_57fc1a24; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX blood_transfers_transferrequest_supplying_bank_id_57fc1a24 ON public.blood_transfers_transferrequest USING btree (supplying_bank_id);


--
-- Name: django_admin_log_content_type_id_c4bce8eb; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX django_admin_log_content_type_id_c4bce8eb ON public.django_admin_log USING btree (content_type_id);


--
-- Name: django_admin_log_user_id_c564eba6; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX django_admin_log_user_id_c564eba6 ON public.django_admin_log USING btree (user_id);


--
-- Name: django_session_expire_date_a5c62663; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX django_session_expire_date_a5c62663 ON public.django_session USING btree (expire_date);


--
-- Name: django_session_session_key_c0390e0f_like; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX django_session_session_key_c0390e0f_like ON public.django_session USING btree (session_key varchar_pattern_ops);


--
-- Name: donations_d_blood_b_2c53bd_idx; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX donations_d_blood_b_2c53bd_idx ON public.donations_donationrecord USING btree (blood_bank_id, collection_date);


--
-- Name: donations_d_donatio_a81e44_idx; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX donations_d_donatio_a81e44_idx ON public.donations_donationrecord USING btree (donation_number);


--
-- Name: donations_donationcamp_blood_bank_id_34ad95ca; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX donations_donationcamp_blood_bank_id_34ad95ca ON public.donations_donationcamp USING btree (blood_bank_id);


--
-- Name: donations_donationcamp_created_at_6dedb5b4; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX donations_donationcamp_created_at_6dedb5b4 ON public.donations_donationcamp USING btree (created_at);


--
-- Name: donations_donationrecord_blood_bank_id_8de94743; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX donations_donationrecord_blood_bank_id_8de94743 ON public.donations_donationrecord USING btree (blood_bank_id);


--
-- Name: donations_donationrecord_camp_id_03b5a2ec; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX donations_donationrecord_camp_id_03b5a2ec ON public.donations_donationrecord USING btree (camp_id);


--
-- Name: donations_donationrecord_created_at_7e6d7335; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX donations_donationrecord_created_at_7e6d7335 ON public.donations_donationrecord USING btree (created_at);


--
-- Name: donations_donationrecord_donation_number_8afd2250_like; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX donations_donationrecord_donation_number_8afd2250_like ON public.donations_donationrecord USING btree (donation_number varchar_pattern_ops);


--
-- Name: donations_donationrecord_donor_id_a5349481; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX donations_donationrecord_donor_id_a5349481 ON public.donations_donationrecord USING btree (donor_id);


--
-- Name: donations_donationrecord_phlebotomist_id_0244d6b2; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX donations_donationrecord_phlebotomist_id_0244d6b2 ON public.donations_donationrecord USING btree (phlebotomist_id);


--
-- Name: donors_dona_blood_b_f42f7d_idx; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX donors_dona_blood_b_f42f7d_idx ON public.donors_donationappointment USING btree (blood_bank_id, status, scheduled_date);


--
-- Name: donors_dona_donor_i_193bd2_idx; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX donors_dona_donor_i_193bd2_idx ON public.donors_donationappointment USING btree (donor_id, status);


--
-- Name: donors_donationappointment_blood_bank_id_0e1e1e55; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX donors_donationappointment_blood_bank_id_0e1e1e55 ON public.donors_donationappointment USING btree (blood_bank_id);


--
-- Name: donors_donationappointment_camp_id_90590ff9; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX donors_donationappointment_camp_id_90590ff9 ON public.donors_donationappointment USING btree (camp_id);


--
-- Name: donors_donationappointment_created_at_5a126db4; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX donors_donationappointment_created_at_5a126db4 ON public.donors_donationappointment USING btree (created_at);


--
-- Name: donors_donationappointment_donor_id_a703fe93; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX donors_donationappointment_donor_id_a703fe93 ON public.donors_donationappointment USING btree (donor_id);


--
-- Name: donors_donationappointment_reviewed_by_id_f4ae4eab; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX donors_donationappointment_reviewed_by_id_f4ae4eab ON public.donors_donationappointment USING btree (reviewed_by_id);


--
-- Name: donors_donationappointment_scheduled_date_5ff4a7c1; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX donors_donationappointment_scheduled_date_5ff4a7c1 ON public.donors_donationappointment USING btree (scheduled_date);


--
-- Name: donors_donationappointment_status_66062a16; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX donors_donationappointment_status_66062a16 ON public.donors_donationappointment USING btree (status);


--
-- Name: donors_donationappointment_status_66062a16_like; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX donors_donationappointment_status_66062a16_like ON public.donors_donationappointment USING btree (status varchar_pattern_ops);


--
-- Name: donors_dono_blood_g_392fc8_idx; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX donors_dono_blood_g_392fc8_idx ON public.donors_donor USING btree (blood_group, is_permanently_deferred);


--
-- Name: donors_donor_created_at_427b6e58; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX donors_donor_created_at_427b6e58 ON public.donors_donor USING btree (created_at);


--
-- Name: donors_donor_national_id_92ab3e64_like; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX donors_donor_national_id_92ab3e64_like ON public.donors_donor USING btree (national_id varchar_pattern_ops);


--
-- Name: donors_donor_registered_bank_id_0b6fbd6a; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX donors_donor_registered_bank_id_0b6fbd6a ON public.donors_donor USING btree (registered_bank_id);


--
-- Name: donors_healthscreening_created_at_afc86769; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX donors_healthscreening_created_at_afc86769 ON public.donors_healthscreening USING btree (created_at);


--
-- Name: donors_healthscreening_donor_id_2f607260; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX donors_healthscreening_donor_id_2f607260 ON public.donors_healthscreening USING btree (donor_id);


--
-- Name: donors_healthscreening_screened_by_id_eb959f85; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX donors_healthscreening_screened_by_id_eb959f85 ON public.donors_healthscreening USING btree (screened_by_id);


--
-- Name: hospitals_b_city_493e9f_idx; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX hospitals_b_city_493e9f_idx ON public.hospitals_bloodbank USING btree (city, is_active);


--
-- Name: hospitals_bloodbank_created_at_81b7a62d; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX hospitals_bloodbank_created_at_81b7a62d ON public.hospitals_bloodbank USING btree (created_at);


--
-- Name: hospitals_bloodbank_license_number_63b11af8_like; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX hospitals_bloodbank_license_number_63b11af8_like ON public.hospitals_bloodbank USING btree (license_number varchar_pattern_ops);


--
-- Name: hospitals_hospital_created_at_de512933; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX hospitals_hospital_created_at_de512933 ON public.hospitals_hospital USING btree (created_at);


--
-- Name: hospitals_hospital_license_number_071d586f_like; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX hospitals_hospital_license_number_071d586f_like ON public.hospitals_hospital USING btree (license_number varchar_pattern_ops);


--
-- Name: hospitals_s_storage_bc01e2_idx; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX hospitals_s_storage_bc01e2_idx ON public.hospitals_storagetemperaturelog USING btree (storage_unit_id, is_excursion);


--
-- Name: hospitals_storagetemperaturelog_created_at_75a1be55; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX hospitals_storagetemperaturelog_created_at_75a1be55 ON public.hospitals_storagetemperaturelog USING btree (created_at);


--
-- Name: hospitals_storagetemperaturelog_is_excursion_dd3ad952; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX hospitals_storagetemperaturelog_is_excursion_dd3ad952 ON public.hospitals_storagetemperaturelog USING btree (is_excursion);


--
-- Name: hospitals_storagetemperaturelog_recorded_at_196fa1ef; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX hospitals_storagetemperaturelog_recorded_at_196fa1ef ON public.hospitals_storagetemperaturelog USING btree (recorded_at);


--
-- Name: hospitals_storagetemperaturelog_recorded_by_id_8b50161c; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX hospitals_storagetemperaturelog_recorded_by_id_8b50161c ON public.hospitals_storagetemperaturelog USING btree (recorded_by_id);


--
-- Name: hospitals_storagetemperaturelog_storage_unit_id_84927547; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX hospitals_storagetemperaturelog_storage_unit_id_84927547 ON public.hospitals_storagetemperaturelog USING btree (storage_unit_id);


--
-- Name: hospitals_storageunit_blood_bank_id_6a88494a; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX hospitals_storageunit_blood_bank_id_6a88494a ON public.hospitals_storageunit USING btree (blood_bank_id);


--
-- Name: hospitals_storageunit_created_at_a63d3c8d; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX hospitals_storageunit_created_at_a63d3c8d ON public.hospitals_storageunit USING btree (created_at);


--
-- Name: inventory_b_blood_b_c69b1e_idx; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX inventory_b_blood_b_c69b1e_idx ON public.inventory_bloodinventory USING btree (blood_bank_id, blood_group, component_type_id);


--
-- Name: inventory_b_blood_b_f087b8_idx; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX inventory_b_blood_b_f087b8_idx ON public.inventory_bloodunit USING btree (blood_bank_id, status);


--
-- Name: inventory_b_blood_g_fd2758_idx; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX inventory_b_blood_g_fd2758_idx ON public.inventory_bloodunit USING btree (blood_group, component_type_id, status);


--
-- Name: inventory_b_expiry__04ff11_idx; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX inventory_b_expiry__04ff11_idx ON public.inventory_bloodunit USING btree (expiry_date, status);


--
-- Name: inventory_bloodcomponenttype_code_d8bc66d2_like; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX inventory_bloodcomponenttype_code_d8bc66d2_like ON public.inventory_bloodcomponenttype USING btree (code varchar_pattern_ops);


--
-- Name: inventory_bloodinventory_blood_bank_id_f53eb60f; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX inventory_bloodinventory_blood_bank_id_f53eb60f ON public.inventory_bloodinventory USING btree (blood_bank_id);


--
-- Name: inventory_bloodinventory_component_type_id_79930ddd; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX inventory_bloodinventory_component_type_id_79930ddd ON public.inventory_bloodinventory USING btree (component_type_id);


--
-- Name: inventory_bloodinventory_created_at_82446a7f; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX inventory_bloodinventory_created_at_82446a7f ON public.inventory_bloodinventory USING btree (created_at);


--
-- Name: inventory_bloodtype_group_31a980d7_like; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX inventory_bloodtype_group_31a980d7_like ON public.inventory_bloodtype USING btree ("group" varchar_pattern_ops);


--
-- Name: inventory_bloodunit_blood_bank_id_fe477aec; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX inventory_bloodunit_blood_bank_id_fe477aec ON public.inventory_bloodunit USING btree (blood_bank_id);


--
-- Name: inventory_bloodunit_component_type_id_9bbddb52; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX inventory_bloodunit_component_type_id_9bbddb52 ON public.inventory_bloodunit USING btree (component_type_id);


--
-- Name: inventory_bloodunit_created_at_bf52a58c; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX inventory_bloodunit_created_at_bf52a58c ON public.inventory_bloodunit USING btree (created_at);


--
-- Name: inventory_bloodunit_donation_record_id_8cbe40df; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX inventory_bloodunit_donation_record_id_8cbe40df ON public.inventory_bloodunit USING btree (donation_record_id);


--
-- Name: inventory_bloodunit_expiry_date_56d0baa2; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX inventory_bloodunit_expiry_date_56d0baa2 ON public.inventory_bloodunit USING btree (expiry_date);


--
-- Name: inventory_bloodunit_status_0971fb36; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX inventory_bloodunit_status_0971fb36 ON public.inventory_bloodunit USING btree (status);


--
-- Name: inventory_bloodunit_status_0971fb36_like; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX inventory_bloodunit_status_0971fb36_like ON public.inventory_bloodunit USING btree (status varchar_pattern_ops);


--
-- Name: inventory_bloodunit_storage_unit_id_c56a0cf6; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX inventory_bloodunit_storage_unit_id_c56a0cf6 ON public.inventory_bloodunit USING btree (storage_unit_id);


--
-- Name: inventory_bloodunit_unit_barcode_45435683_like; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX inventory_bloodunit_unit_barcode_45435683_like ON public.inventory_bloodunit USING btree (unit_barcode varchar_pattern_ops);


--
-- Name: inventory_discardlog_created_at_2daf66f5; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX inventory_discardlog_created_at_2daf66f5 ON public.inventory_discardlog USING btree (created_at);


--
-- Name: inventory_discardlog_discarded_by_id_c19b604e; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX inventory_discardlog_discarded_by_id_c19b604e ON public.inventory_discardlog USING btree (discarded_by_id);


--
-- Name: inventory_infectioustestrecord_created_at_6528fbf8; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX inventory_infectioustestrecord_created_at_6528fbf8 ON public.inventory_infectioustestrecord USING btree (created_at);


--
-- Name: inventory_infectioustestrecord_tested_by_id_ccecea30; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX inventory_infectioustestrecord_tested_by_id_ccecea30 ON public.inventory_infectioustestrecord USING btree (tested_by_id);


--
-- Name: inventory_inventoryauditlog_blood_unit_id_45bbf13b; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX inventory_inventoryauditlog_blood_unit_id_45bbf13b ON public.inventory_inventoryauditlog USING btree (blood_unit_id);


--
-- Name: inventory_inventoryauditlog_created_at_e22cb22a; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX inventory_inventoryauditlog_created_at_e22cb22a ON public.inventory_inventoryauditlog USING btree (created_at);


--
-- Name: inventory_inventoryauditlog_performed_by_id_4df6d518; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX inventory_inventoryauditlog_performed_by_id_4df6d518 ON public.inventory_inventoryauditlog USING btree (performed_by_id);


--
-- Name: notificatio_blood_b_63bee2_idx; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX notificatio_blood_b_63bee2_idx ON public.notifications_systemalert USING btree (blood_bank_id, is_resolved, severity);


--
-- Name: notificatio_recipie_a315a6_idx; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX notificatio_recipie_a315a6_idx ON public.notifications_usernotification USING btree (recipient_id, is_read, created_at);


--
-- Name: notifications_systemalert_blood_bank_id_8dfef0f3; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX notifications_systemalert_blood_bank_id_8dfef0f3 ON public.notifications_systemalert USING btree (blood_bank_id);


--
-- Name: notifications_systemalert_created_at_eeab141a; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX notifications_systemalert_created_at_eeab141a ON public.notifications_systemalert USING btree (created_at);


--
-- Name: notifications_systemalert_is_resolved_8aa74356; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX notifications_systemalert_is_resolved_8aa74356 ON public.notifications_systemalert USING btree (is_resolved);


--
-- Name: notifications_systemalert_severity_fdbd5225; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX notifications_systemalert_severity_fdbd5225 ON public.notifications_systemalert USING btree (severity);


--
-- Name: notifications_systemalert_severity_fdbd5225_like; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX notifications_systemalert_severity_fdbd5225_like ON public.notifications_systemalert USING btree (severity varchar_pattern_ops);


--
-- Name: notifications_usernotification_blood_bank_id_b2330a97; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX notifications_usernotification_blood_bank_id_b2330a97 ON public.notifications_usernotification USING btree (blood_bank_id);


--
-- Name: notifications_usernotification_category_0d8f9ec7; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX notifications_usernotification_category_0d8f9ec7 ON public.notifications_usernotification USING btree (category);


--
-- Name: notifications_usernotification_category_0d8f9ec7_like; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX notifications_usernotification_category_0d8f9ec7_like ON public.notifications_usernotification USING btree (category varchar_pattern_ops);


--
-- Name: notifications_usernotification_created_at_b4685b74; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX notifications_usernotification_created_at_b4685b74 ON public.notifications_usernotification USING btree (created_at);


--
-- Name: notifications_usernotification_is_read_600428d1; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX notifications_usernotification_is_read_600428d1 ON public.notifications_usernotification USING btree (is_read);


--
-- Name: notifications_usernotification_recipient_id_710db37f; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX notifications_usernotification_recipient_id_710db37f ON public.notifications_usernotification USING btree (recipient_id);


--
-- Name: notifications_usernotification_severity_ad3c2b81; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX notifications_usernotification_severity_ad3c2b81 ON public.notifications_usernotification USING btree (severity);


--
-- Name: notifications_usernotification_severity_ad3c2b81_like; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX notifications_usernotification_severity_ad3c2b81_like ON public.notifications_usernotification USING btree (severity varchar_pattern_ops);


--
-- Name: token_blacklist_outstandingtoken_jti_hex_d9bdf6f7_like; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX token_blacklist_outstandingtoken_jti_hex_d9bdf6f7_like ON public.token_blacklist_outstandingtoken USING btree (jti varchar_pattern_ops);


--
-- Name: token_blacklist_outstandingtoken_user_id_83bc629a; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX token_blacklist_outstandingtoken_user_id_83bc629a ON public.token_blacklist_outstandingtoken USING btree (user_id);


--
-- Name: uniq_customuser_email_ci; Type: INDEX; Schema: public; Owner: postgres
--

CREATE UNIQUE INDEX uniq_customuser_email_ci ON public.users_customuser USING btree (lower((email)::text)) WHERE (NOT ((email)::text = ''::text));


--
-- Name: users_customuser_blood_bank_id_7aa9dacc; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX users_customuser_blood_bank_id_7aa9dacc ON public.users_customuser USING btree (blood_bank_id);


--
-- Name: users_customuser_groups_customuser_id_958147bf; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX users_customuser_groups_customuser_id_958147bf ON public.users_customuser_groups USING btree (customuser_id);


--
-- Name: users_customuser_groups_group_id_01390b14; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX users_customuser_groups_group_id_01390b14 ON public.users_customuser_groups USING btree (group_id);


--
-- Name: users_customuser_hospital_id_42ffe44a; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX users_customuser_hospital_id_42ffe44a ON public.users_customuser USING btree (hospital_id);


--
-- Name: users_customuser_user_permissions_customuser_id_5771478b; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX users_customuser_user_permissions_customuser_id_5771478b ON public.users_customuser_user_permissions USING btree (customuser_id);


--
-- Name: users_customuser_user_permissions_permission_id_baaa2f74; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX users_customuser_user_permissions_permission_id_baaa2f74 ON public.users_customuser_user_permissions USING btree (permission_id);


--
-- Name: users_customuser_username_80452fdf_like; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX users_customuser_username_80452fdf_like ON public.users_customuser USING btree (username varchar_pattern_ops);


--
-- Name: users_userroleaudit_assigned_by_id_fac7b40b; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX users_userroleaudit_assigned_by_id_fac7b40b ON public.users_userroleaudit USING btree (assigned_by_id);


--
-- Name: users_userroleaudit_created_at_2d286b40; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX users_userroleaudit_created_at_2d286b40 ON public.users_userroleaudit USING btree (created_at);


--
-- Name: users_userroleaudit_user_id_18a66add; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX users_userroleaudit_user_id_18a66add ON public.users_userroleaudit USING btree (user_id);


--
-- Name: analytics_demandforecastrecord analytics_demandfore_blood_bank_id_f58cae5a_fk_hospitals; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.analytics_demandforecastrecord
    ADD CONSTRAINT analytics_demandfore_blood_bank_id_f58cae5a_fk_hospitals FOREIGN KEY (blood_bank_id) REFERENCES public.hospitals_bloodbank(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: analytics_demandforecastrecord analytics_demandfore_created_by_id_c60638c3_fk_users_cus; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.analytics_demandforecastrecord
    ADD CONSTRAINT analytics_demandfore_created_by_id_c60638c3_fk_users_cus FOREIGN KEY (created_by_id) REFERENCES public.users_customuser(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: analytics_demandforecastrecord analytics_demandfore_model_version_id_072c963c_fk_analytics; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.analytics_demandforecastrecord
    ADD CONSTRAINT analytics_demandfore_model_version_id_072c963c_fk_analytics FOREIGN KEY (model_version_id) REFERENCES public.analytics_mlmodelversion(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: analytics_dssrecommendationrecord analytics_dssrecomme_forecast_record_id_108d90d7_fk_analytics; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.analytics_dssrecommendationrecord
    ADD CONSTRAINT analytics_dssrecomme_forecast_record_id_108d90d7_fk_analytics FOREIGN KEY (forecast_record_id) REFERENCES public.analytics_demandforecastrecord(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: analytics_dssrecommendationrecord analytics_dssrecomme_model_version_id_ddd99656_fk_analytics; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.analytics_dssrecommendationrecord
    ADD CONSTRAINT analytics_dssrecomme_model_version_id_ddd99656_fk_analytics FOREIGN KEY (model_version_id) REFERENCES public.analytics_mlmodelversion(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: analytics_dssrecommendationrecord analytics_dssrecomme_requesting_bank_id_d908ad05_fk_hospitals; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.analytics_dssrecommendationrecord
    ADD CONSTRAINT analytics_dssrecomme_requesting_bank_id_d908ad05_fk_hospitals FOREIGN KEY (requesting_bank_id) REFERENCES public.hospitals_bloodbank(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: analytics_dssrecommendationrecord analytics_dssrecomme_shortage_report_id_692d8449_fk_blood_tra; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.analytics_dssrecommendationrecord
    ADD CONSTRAINT analytics_dssrecomme_shortage_report_id_692d8449_fk_blood_tra FOREIGN KEY (shortage_report_id) REFERENCES public.blood_transfers_shortagereport(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: analytics_dssrecommendationrecord analytics_dssrecomme_supplying_bank_id_47d94725_fk_hospitals; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.analytics_dssrecommendationrecord
    ADD CONSTRAINT analytics_dssrecomme_supplying_bank_id_47d94725_fk_hospitals FOREIGN KEY (supplying_bank_id) REFERENCES public.hospitals_bloodbank(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: analytics_federatedclientparticipation analytics_federatedc_round_record_id_c07065d2_fk_analytics; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.analytics_federatedclientparticipation
    ADD CONSTRAINT analytics_federatedc_round_record_id_c07065d2_fk_analytics FOREIGN KEY (round_record_id) REFERENCES public.analytics_federatedroundrecord(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: analytics_federatedexperimentrun analytics_federatede_global_model_version_cab0c361_fk_analytics; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.analytics_federatedexperimentrun
    ADD CONSTRAINT analytics_federatede_global_model_version_cab0c361_fk_analytics FOREIGN KEY (global_model_version_id) REFERENCES public.analytics_mlmodelversion(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: analytics_federatedroundrecord analytics_federatedr_experiment_run_id_9886d6ec_fk_analytics; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.analytics_federatedroundrecord
    ADD CONSTRAINT analytics_federatedr_experiment_run_id_9886d6ec_fk_analytics FOREIGN KEY (experiment_run_id) REFERENCES public.analytics_federatedexperimentrun(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: analytics_forecastevaluationmetric analytics_forecastev_experiment_run_id_09fe6b0e_fk_analytics; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.analytics_forecastevaluationmetric
    ADD CONSTRAINT analytics_forecastev_experiment_run_id_09fe6b0e_fk_analytics FOREIGN KEY (experiment_run_id) REFERENCES public.analytics_federatedexperimentrun(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: analytics_forecastevaluationmetric analytics_forecastev_model_version_id_3e22505f_fk_analytics; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.analytics_forecastevaluationmetric
    ADD CONSTRAINT analytics_forecastev_model_version_id_3e22505f_fk_analytics FOREIGN KEY (model_version_id) REFERENCES public.analytics_mlmodelversion(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: analytics_inventoryauditsummary analytics_inventorya_blood_bank_id_e944c485_fk_hospitals; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.analytics_inventoryauditsummary
    ADD CONSTRAINT analytics_inventorya_blood_bank_id_e944c485_fk_hospitals FOREIGN KEY (blood_bank_id) REFERENCES public.hospitals_bloodbank(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: analytics_shapexplanationlog analytics_shapexplan_created_by_id_cdf721ed_fk_users_cus; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.analytics_shapexplanationlog
    ADD CONSTRAINT analytics_shapexplan_created_by_id_cdf721ed_fk_users_cus FOREIGN KEY (created_by_id) REFERENCES public.users_customuser(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: analytics_shapexplanationlog analytics_shapexplan_model_version_id_2da47962_fk_analytics; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.analytics_shapexplanationlog
    ADD CONSTRAINT analytics_shapexplan_model_version_id_2da47962_fk_analytics FOREIGN KEY (model_version_id) REFERENCES public.analytics_mlmodelversion(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: auth_group_permissions auth_group_permissio_permission_id_84c5c92e_fk_auth_perm; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.auth_group_permissions
    ADD CONSTRAINT auth_group_permissio_permission_id_84c5c92e_fk_auth_perm FOREIGN KEY (permission_id) REFERENCES public.auth_permission(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: auth_group_permissions auth_group_permissions_group_id_b120cbf9_fk_auth_group_id; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.auth_group_permissions
    ADD CONSTRAINT auth_group_permissions_group_id_b120cbf9_fk_auth_group_id FOREIGN KEY (group_id) REFERENCES public.auth_group(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: auth_permission auth_permission_content_type_id_2f476e4b_fk_django_co; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.auth_permission
    ADD CONSTRAINT auth_permission_content_type_id_2f476e4b_fk_django_co FOREIGN KEY (content_type_id) REFERENCES public.django_content_type(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: blood_requests_bloodrequisition blood_requests_blood_approved_by_id_2414910b_fk_users_cus; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.blood_requests_bloodrequisition
    ADD CONSTRAINT blood_requests_blood_approved_by_id_2414910b_fk_users_cus FOREIGN KEY (approved_by_id) REFERENCES public.users_customuser(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: blood_requests_bloodrequisition blood_requests_blood_hospital_id_63884742_fk_hospitals; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.blood_requests_bloodrequisition
    ADD CONSTRAINT blood_requests_blood_hospital_id_63884742_fk_hospitals FOREIGN KEY (hospital_id) REFERENCES public.hospitals_hospital(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: blood_requests_bloodrequisition blood_requests_blood_requested_by_id_4c337d55_fk_users_cus; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.blood_requests_bloodrequisition
    ADD CONSTRAINT blood_requests_blood_requested_by_id_4c337d55_fk_users_cus FOREIGN KEY (requested_by_id) REFERENCES public.users_customuser(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: blood_requests_bloodrequisition blood_requests_blood_target_blood_bank_id_a041664b_fk_hospitals; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.blood_requests_bloodrequisition
    ADD CONSTRAINT blood_requests_blood_target_blood_bank_id_a041664b_fk_hospitals FOREIGN KEY (target_blood_bank_id) REFERENCES public.hospitals_bloodbank(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: blood_requests_fulfillmentlog blood_requests_fulfi_allocated_by_id_beae8126_fk_users_cus; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.blood_requests_fulfillmentlog
    ADD CONSTRAINT blood_requests_fulfi_allocated_by_id_beae8126_fk_users_cus FOREIGN KEY (allocated_by_id) REFERENCES public.users_customuser(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: blood_requests_fulfillmentlog blood_requests_fulfi_blood_unit_id_516d2642_fk_inventory; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.blood_requests_fulfillmentlog
    ADD CONSTRAINT blood_requests_fulfi_blood_unit_id_516d2642_fk_inventory FOREIGN KEY (blood_unit_id) REFERENCES public.inventory_bloodunit(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: blood_requests_fulfillmentlog blood_requests_fulfi_requisition_item_id_13d812f6_fk_blood_req; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.blood_requests_fulfillmentlog
    ADD CONSTRAINT blood_requests_fulfi_requisition_item_id_13d812f6_fk_blood_req FOREIGN KEY (requisition_item_id) REFERENCES public.blood_requests_requisitionitem(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: blood_requests_requisitionauditevent blood_requests_requi_actor_id_f5c17ad2_fk_users_cus; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.blood_requests_requisitionauditevent
    ADD CONSTRAINT blood_requests_requi_actor_id_f5c17ad2_fk_users_cus FOREIGN KEY (actor_id) REFERENCES public.users_customuser(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: blood_requests_requisitionitem blood_requests_requi_component_type_id_19cc8b7b_fk_inventory; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.blood_requests_requisitionitem
    ADD CONSTRAINT blood_requests_requi_component_type_id_19cc8b7b_fk_inventory FOREIGN KEY (component_type_id) REFERENCES public.inventory_bloodcomponenttype(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: blood_requests_requisitionauditevent blood_requests_requi_requisition_id_52e4afdd_fk_blood_req; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.blood_requests_requisitionauditevent
    ADD CONSTRAINT blood_requests_requi_requisition_id_52e4afdd_fk_blood_req FOREIGN KEY (requisition_id) REFERENCES public.blood_requests_bloodrequisition(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: blood_requests_requisitionitem blood_requests_requi_requisition_id_ef8cd99d_fk_blood_req; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.blood_requests_requisitionitem
    ADD CONSTRAINT blood_requests_requi_requisition_id_ef8cd99d_fk_blood_req FOREIGN KEY (requisition_id) REFERENCES public.blood_requests_bloodrequisition(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: blood_transfers_bloodbanklocation blood_transfers_bloo_blood_bank_id_9250f54c_fk_hospitals; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.blood_transfers_bloodbanklocation
    ADD CONSTRAINT blood_transfers_bloo_blood_bank_id_9250f54c_fk_hospitals FOREIGN KEY (blood_bank_id) REFERENCES public.hospitals_bloodbank(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: blood_transfers_bloodtransferitem blood_transfers_bloo_blood_unit_id_5277c3bd_fk_inventory; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.blood_transfers_bloodtransferitem
    ADD CONSTRAINT blood_transfers_bloo_blood_unit_id_5277c3bd_fk_inventory FOREIGN KEY (blood_unit_id) REFERENCES public.inventory_bloodunit(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: blood_transfers_bloodtransferitem blood_transfers_bloo_transfer_id_f1f8da05_fk_blood_tra; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.blood_transfers_bloodtransferitem
    ADD CONSTRAINT blood_transfers_bloo_transfer_id_f1f8da05_fk_blood_tra FOREIGN KEY (transfer_id) REFERENCES public.blood_transfers_transferrequest(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: blood_transfers_coldchainlog blood_transfers_cold_dispatch_id_b3059481_fk_blood_tra; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.blood_transfers_coldchainlog
    ADD CONSTRAINT blood_transfers_cold_dispatch_id_b3059481_fk_blood_tra FOREIGN KEY (dispatch_id) REFERENCES public.blood_transfers_transferdispatch(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: blood_transfers_shortagereport blood_transfers_shor_blood_bank_id_f18d5d64_fk_hospitals; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.blood_transfers_shortagereport
    ADD CONSTRAINT blood_transfers_shor_blood_bank_id_f18d5d64_fk_hospitals FOREIGN KEY (blood_bank_id) REFERENCES public.hospitals_bloodbank(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: blood_transfers_shortagereport blood_transfers_shor_component_type_id_d3bbe9d2_fk_inventory; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.blood_transfers_shortagereport
    ADD CONSTRAINT blood_transfers_shor_component_type_id_d3bbe9d2_fk_inventory FOREIGN KEY (component_type_id) REFERENCES public.inventory_bloodcomponenttype(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: blood_transfers_shortagereport blood_transfers_shor_reported_by_id_acefd3f6_fk_users_cus; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.blood_transfers_shortagereport
    ADD CONSTRAINT blood_transfers_shor_reported_by_id_acefd3f6_fk_users_cus FOREIGN KEY (reported_by_id) REFERENCES public.users_customuser(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: blood_transfers_surpluslisting blood_transfers_surp_blood_bank_id_c2573761_fk_hospitals; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.blood_transfers_surpluslisting
    ADD CONSTRAINT blood_transfers_surp_blood_bank_id_c2573761_fk_hospitals FOREIGN KEY (blood_bank_id) REFERENCES public.hospitals_bloodbank(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: blood_transfers_surpluslisting blood_transfers_surp_component_type_id_5954401c_fk_inventory; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.blood_transfers_surpluslisting
    ADD CONSTRAINT blood_transfers_surp_component_type_id_5954401c_fk_inventory FOREIGN KEY (component_type_id) REFERENCES public.inventory_bloodcomponenttype(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: blood_transfers_transferapproval blood_transfers_tran_approver_id_d19bc6d5_fk_users_cus; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.blood_transfers_transferapproval
    ADD CONSTRAINT blood_transfers_tran_approver_id_d19bc6d5_fk_users_cus FOREIGN KEY (approver_id) REFERENCES public.users_customuser(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: blood_transfers_transferrequest blood_transfers_tran_component_type_id_275b4686_fk_inventory; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.blood_transfers_transferrequest
    ADD CONSTRAINT blood_transfers_tran_component_type_id_275b4686_fk_inventory FOREIGN KEY (component_type_id) REFERENCES public.inventory_bloodcomponenttype(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: blood_transfers_transferdispatch blood_transfers_tran_receiving_officer_id_7da313a2_fk_users_cus; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.blood_transfers_transferdispatch
    ADD CONSTRAINT blood_transfers_tran_receiving_officer_id_7da313a2_fk_users_cus FOREIGN KEY (receiving_officer_id) REFERENCES public.users_customuser(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: blood_transfers_transferrequest blood_transfers_tran_requester_officer_id_87663b13_fk_users_cus; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.blood_transfers_transferrequest
    ADD CONSTRAINT blood_transfers_tran_requester_officer_id_87663b13_fk_users_cus FOREIGN KEY (requester_officer_id) REFERENCES public.users_customuser(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: blood_transfers_transferrequest blood_transfers_tran_requesting_bank_id_a3db868a_fk_hospitals; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.blood_transfers_transferrequest
    ADD CONSTRAINT blood_transfers_tran_requesting_bank_id_a3db868a_fk_hospitals FOREIGN KEY (requesting_bank_id) REFERENCES public.hospitals_bloodbank(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: blood_transfers_transferrequest blood_transfers_tran_shortage_report_id_77c27581_fk_blood_tra; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.blood_transfers_transferrequest
    ADD CONSTRAINT blood_transfers_tran_shortage_report_id_77c27581_fk_blood_tra FOREIGN KEY (shortage_report_id) REFERENCES public.blood_transfers_shortagereport(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: blood_transfers_transferrequest blood_transfers_tran_supplier_officer_id_1f48e747_fk_users_cus; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.blood_transfers_transferrequest
    ADD CONSTRAINT blood_transfers_tran_supplier_officer_id_1f48e747_fk_users_cus FOREIGN KEY (supplier_officer_id) REFERENCES public.users_customuser(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: blood_transfers_transferrequest blood_transfers_tran_supplying_bank_id_57fc1a24_fk_hospitals; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.blood_transfers_transferrequest
    ADD CONSTRAINT blood_transfers_tran_supplying_bank_id_57fc1a24_fk_hospitals FOREIGN KEY (supplying_bank_id) REFERENCES public.hospitals_bloodbank(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: blood_transfers_transferapproval blood_transfers_tran_transfer_id_4311367f_fk_blood_tra; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.blood_transfers_transferapproval
    ADD CONSTRAINT blood_transfers_tran_transfer_id_4311367f_fk_blood_tra FOREIGN KEY (transfer_id) REFERENCES public.blood_transfers_transferrequest(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: blood_transfers_transferrecommendation blood_transfers_tran_transfer_request_id_7f887c8f_fk_blood_tra; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.blood_transfers_transferrecommendation
    ADD CONSTRAINT blood_transfers_tran_transfer_request_id_7f887c8f_fk_blood_tra FOREIGN KEY (transfer_request_id) REFERENCES public.blood_transfers_transferrequest(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: blood_transfers_transferdispatch blood_transfers_tran_transfer_request_id_d888ceab_fk_blood_tra; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.blood_transfers_transferdispatch
    ADD CONSTRAINT blood_transfers_tran_transfer_request_id_d888ceab_fk_blood_tra FOREIGN KEY (transfer_request_id) REFERENCES public.blood_transfers_transferrequest(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: django_admin_log django_admin_log_content_type_id_c4bce8eb_fk_django_co; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.django_admin_log
    ADD CONSTRAINT django_admin_log_content_type_id_c4bce8eb_fk_django_co FOREIGN KEY (content_type_id) REFERENCES public.django_content_type(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: django_admin_log django_admin_log_user_id_c564eba6_fk_users_customuser_id; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.django_admin_log
    ADD CONSTRAINT django_admin_log_user_id_c564eba6_fk_users_customuser_id FOREIGN KEY (user_id) REFERENCES public.users_customuser(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: donations_donationcamp donations_donationca_blood_bank_id_34ad95ca_fk_hospitals; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.donations_donationcamp
    ADD CONSTRAINT donations_donationca_blood_bank_id_34ad95ca_fk_hospitals FOREIGN KEY (blood_bank_id) REFERENCES public.hospitals_bloodbank(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: donations_donationrecord donations_donationre_blood_bank_id_8de94743_fk_hospitals; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.donations_donationrecord
    ADD CONSTRAINT donations_donationre_blood_bank_id_8de94743_fk_hospitals FOREIGN KEY (blood_bank_id) REFERENCES public.hospitals_bloodbank(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: donations_donationrecord donations_donationre_camp_id_03b5a2ec_fk_donations; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.donations_donationrecord
    ADD CONSTRAINT donations_donationre_camp_id_03b5a2ec_fk_donations FOREIGN KEY (camp_id) REFERENCES public.donations_donationcamp(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: donations_donationrecord donations_donationre_phlebotomist_id_0244d6b2_fk_users_cus; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.donations_donationrecord
    ADD CONSTRAINT donations_donationre_phlebotomist_id_0244d6b2_fk_users_cus FOREIGN KEY (phlebotomist_id) REFERENCES public.users_customuser(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: donations_donationrecord donations_donationrecord_donor_id_a5349481_fk_donors_donor_id; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.donations_donationrecord
    ADD CONSTRAINT donations_donationrecord_donor_id_a5349481_fk_donors_donor_id FOREIGN KEY (donor_id) REFERENCES public.donors_donor(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: donors_donationappointment donors_donationappoi_blood_bank_id_0e1e1e55_fk_hospitals; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.donors_donationappointment
    ADD CONSTRAINT donors_donationappoi_blood_bank_id_0e1e1e55_fk_hospitals FOREIGN KEY (blood_bank_id) REFERENCES public.hospitals_bloodbank(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: donors_donationappointment donors_donationappoi_camp_id_90590ff9_fk_donations; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.donors_donationappointment
    ADD CONSTRAINT donors_donationappoi_camp_id_90590ff9_fk_donations FOREIGN KEY (camp_id) REFERENCES public.donations_donationcamp(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: donors_donationappointment donors_donationappoi_reviewed_by_id_f4ae4eab_fk_users_cus; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.donors_donationappointment
    ADD CONSTRAINT donors_donationappoi_reviewed_by_id_f4ae4eab_fk_users_cus FOREIGN KEY (reviewed_by_id) REFERENCES public.users_customuser(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: donors_donationappointment donors_donationappointment_donor_id_a703fe93_fk_donors_donor_id; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.donors_donationappointment
    ADD CONSTRAINT donors_donationappointment_donor_id_a703fe93_fk_donors_donor_id FOREIGN KEY (donor_id) REFERENCES public.donors_donor(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: donors_donor donors_donor_registered_bank_id_0b6fbd6a_fk_hospitals; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.donors_donor
    ADD CONSTRAINT donors_donor_registered_bank_id_0b6fbd6a_fk_hospitals FOREIGN KEY (registered_bank_id) REFERENCES public.hospitals_bloodbank(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: donors_donor donors_donor_user_id_fcd52e98_fk_users_customuser_id; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.donors_donor
    ADD CONSTRAINT donors_donor_user_id_fcd52e98_fk_users_customuser_id FOREIGN KEY (user_id) REFERENCES public.users_customuser(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: donors_healthscreening donors_healthscreeni_screened_by_id_eb959f85_fk_users_cus; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.donors_healthscreening
    ADD CONSTRAINT donors_healthscreeni_screened_by_id_eb959f85_fk_users_cus FOREIGN KEY (screened_by_id) REFERENCES public.users_customuser(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: donors_healthscreening donors_healthscreening_donor_id_2f607260_fk_donors_donor_id; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.donors_healthscreening
    ADD CONSTRAINT donors_healthscreening_donor_id_2f607260_fk_donors_donor_id FOREIGN KEY (donor_id) REFERENCES public.donors_donor(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: hospitals_storagetemperaturelog hospitals_storagetem_recorded_by_id_8b50161c_fk_users_cus; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.hospitals_storagetemperaturelog
    ADD CONSTRAINT hospitals_storagetem_recorded_by_id_8b50161c_fk_users_cus FOREIGN KEY (recorded_by_id) REFERENCES public.users_customuser(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: hospitals_storagetemperaturelog hospitals_storagetem_storage_unit_id_84927547_fk_hospitals; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.hospitals_storagetemperaturelog
    ADD CONSTRAINT hospitals_storagetem_storage_unit_id_84927547_fk_hospitals FOREIGN KEY (storage_unit_id) REFERENCES public.hospitals_storageunit(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: hospitals_storageunit hospitals_storageuni_blood_bank_id_6a88494a_fk_hospitals; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.hospitals_storageunit
    ADD CONSTRAINT hospitals_storageuni_blood_bank_id_6a88494a_fk_hospitals FOREIGN KEY (blood_bank_id) REFERENCES public.hospitals_bloodbank(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: inventory_bloodinventory inventory_bloodinven_blood_bank_id_f53eb60f_fk_hospitals; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.inventory_bloodinventory
    ADD CONSTRAINT inventory_bloodinven_blood_bank_id_f53eb60f_fk_hospitals FOREIGN KEY (blood_bank_id) REFERENCES public.hospitals_bloodbank(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: inventory_bloodinventory inventory_bloodinven_component_type_id_79930ddd_fk_inventory; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.inventory_bloodinventory
    ADD CONSTRAINT inventory_bloodinven_component_type_id_79930ddd_fk_inventory FOREIGN KEY (component_type_id) REFERENCES public.inventory_bloodcomponenttype(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: inventory_bloodunit inventory_bloodunit_blood_bank_id_fe477aec_fk_hospitals; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.inventory_bloodunit
    ADD CONSTRAINT inventory_bloodunit_blood_bank_id_fe477aec_fk_hospitals FOREIGN KEY (blood_bank_id) REFERENCES public.hospitals_bloodbank(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: inventory_bloodunit inventory_bloodunit_component_type_id_9bbddb52_fk_inventory; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.inventory_bloodunit
    ADD CONSTRAINT inventory_bloodunit_component_type_id_9bbddb52_fk_inventory FOREIGN KEY (component_type_id) REFERENCES public.inventory_bloodcomponenttype(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: inventory_bloodunit inventory_bloodunit_donation_record_id_8cbe40df_fk_donations; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.inventory_bloodunit
    ADD CONSTRAINT inventory_bloodunit_donation_record_id_8cbe40df_fk_donations FOREIGN KEY (donation_record_id) REFERENCES public.donations_donationrecord(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: inventory_bloodunit inventory_bloodunit_storage_unit_id_c56a0cf6_fk_hospitals; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.inventory_bloodunit
    ADD CONSTRAINT inventory_bloodunit_storage_unit_id_c56a0cf6_fk_hospitals FOREIGN KEY (storage_unit_id) REFERENCES public.hospitals_storageunit(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: inventory_discardlog inventory_discardlog_blood_unit_id_6803132b_fk_inventory; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.inventory_discardlog
    ADD CONSTRAINT inventory_discardlog_blood_unit_id_6803132b_fk_inventory FOREIGN KEY (blood_unit_id) REFERENCES public.inventory_bloodunit(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: inventory_discardlog inventory_discardlog_discarded_by_id_c19b604e_fk_users_cus; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.inventory_discardlog
    ADD CONSTRAINT inventory_discardlog_discarded_by_id_c19b604e_fk_users_cus FOREIGN KEY (discarded_by_id) REFERENCES public.users_customuser(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: inventory_infectioustestrecord inventory_infectious_blood_unit_id_b8e692e3_fk_inventory; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.inventory_infectioustestrecord
    ADD CONSTRAINT inventory_infectious_blood_unit_id_b8e692e3_fk_inventory FOREIGN KEY (blood_unit_id) REFERENCES public.inventory_bloodunit(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: inventory_infectioustestrecord inventory_infectious_tested_by_id_ccecea30_fk_users_cus; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.inventory_infectioustestrecord
    ADD CONSTRAINT inventory_infectious_tested_by_id_ccecea30_fk_users_cus FOREIGN KEY (tested_by_id) REFERENCES public.users_customuser(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: inventory_inventoryauditlog inventory_inventorya_blood_unit_id_45bbf13b_fk_inventory; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.inventory_inventoryauditlog
    ADD CONSTRAINT inventory_inventorya_blood_unit_id_45bbf13b_fk_inventory FOREIGN KEY (blood_unit_id) REFERENCES public.inventory_bloodunit(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: inventory_inventoryauditlog inventory_inventorya_performed_by_id_4df6d518_fk_users_cus; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.inventory_inventoryauditlog
    ADD CONSTRAINT inventory_inventorya_performed_by_id_4df6d518_fk_users_cus FOREIGN KEY (performed_by_id) REFERENCES public.users_customuser(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: notifications_systemalert notifications_system_blood_bank_id_8dfef0f3_fk_hospitals; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.notifications_systemalert
    ADD CONSTRAINT notifications_system_blood_bank_id_8dfef0f3_fk_hospitals FOREIGN KEY (blood_bank_id) REFERENCES public.hospitals_bloodbank(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: notifications_usernotification notifications_userno_blood_bank_id_b2330a97_fk_hospitals; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.notifications_usernotification
    ADD CONSTRAINT notifications_userno_blood_bank_id_b2330a97_fk_hospitals FOREIGN KEY (blood_bank_id) REFERENCES public.hospitals_bloodbank(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: notifications_usernotification notifications_userno_recipient_id_710db37f_fk_users_cus; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.notifications_usernotification
    ADD CONSTRAINT notifications_userno_recipient_id_710db37f_fk_users_cus FOREIGN KEY (recipient_id) REFERENCES public.users_customuser(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: token_blacklist_blacklistedtoken token_blacklist_blacklistedtoken_token_id_3cc7fe56_fk; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.token_blacklist_blacklistedtoken
    ADD CONSTRAINT token_blacklist_blacklistedtoken_token_id_3cc7fe56_fk FOREIGN KEY (token_id) REFERENCES public.token_blacklist_outstandingtoken(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: token_blacklist_outstandingtoken token_blacklist_outs_user_id_83bc629a_fk_users_cus; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.token_blacklist_outstandingtoken
    ADD CONSTRAINT token_blacklist_outs_user_id_83bc629a_fk_users_cus FOREIGN KEY (user_id) REFERENCES public.users_customuser(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: users_customuser users_customuser_blood_bank_id_7aa9dacc_fk_hospitals; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.users_customuser
    ADD CONSTRAINT users_customuser_blood_bank_id_7aa9dacc_fk_hospitals FOREIGN KEY (blood_bank_id) REFERENCES public.hospitals_bloodbank(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: users_customuser_groups users_customuser_gro_customuser_id_958147bf_fk_users_cus; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.users_customuser_groups
    ADD CONSTRAINT users_customuser_gro_customuser_id_958147bf_fk_users_cus FOREIGN KEY (customuser_id) REFERENCES public.users_customuser(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: users_customuser_groups users_customuser_groups_group_id_01390b14_fk_auth_group_id; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.users_customuser_groups
    ADD CONSTRAINT users_customuser_groups_group_id_01390b14_fk_auth_group_id FOREIGN KEY (group_id) REFERENCES public.auth_group(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: users_customuser users_customuser_hospital_id_42ffe44a_fk_hospitals_hospital_id; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.users_customuser
    ADD CONSTRAINT users_customuser_hospital_id_42ffe44a_fk_hospitals_hospital_id FOREIGN KEY (hospital_id) REFERENCES public.hospitals_hospital(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: users_customuser_user_permissions users_customuser_use_customuser_id_5771478b_fk_users_cus; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.users_customuser_user_permissions
    ADD CONSTRAINT users_customuser_use_customuser_id_5771478b_fk_users_cus FOREIGN KEY (customuser_id) REFERENCES public.users_customuser(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: users_customuser_user_permissions users_customuser_use_permission_id_baaa2f74_fk_auth_perm; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.users_customuser_user_permissions
    ADD CONSTRAINT users_customuser_use_permission_id_baaa2f74_fk_auth_perm FOREIGN KEY (permission_id) REFERENCES public.auth_permission(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: users_userroleaudit users_userroleaudit_assigned_by_id_fac7b40b_fk_users_cus; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.users_userroleaudit
    ADD CONSTRAINT users_userroleaudit_assigned_by_id_fac7b40b_fk_users_cus FOREIGN KEY (assigned_by_id) REFERENCES public.users_customuser(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: users_userroleaudit users_userroleaudit_user_id_18a66add_fk_users_customuser_id; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.users_userroleaudit
    ADD CONSTRAINT users_userroleaudit_user_id_18a66add_fk_users_customuser_id FOREIGN KEY (user_id) REFERENCES public.users_customuser(id) DEFERRABLE INITIALLY DEFERRED;


--
-- PostgreSQL database dump complete
--

\unrestrict wnJBHlpFIRWoHXbzPQjD7WXb3qmp35hLZX2lcIoI8nCKq5E3Huo8Xu0IYcyAfNK

