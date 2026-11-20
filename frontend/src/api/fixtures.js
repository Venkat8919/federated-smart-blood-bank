/**
 * High-fidelity realistic clinical fallback fixtures for offline development and testing.
 * Accurately matches PostgreSQL database seed data.
 */

export const mockCurrentUser = {
  id: "usr-admin-01",
  username: "dr_sarah_admin",
  email: "sarah.director@metrobank.org",
  first_name: "Sarah",
  last_name: "Jenkins",
  role: "BANK_ADMIN",
  role_display: "Blood Bank Administrator",
  blood_bank_name: "Metro Central Blood Bank",
  blood_bank: {
    id: "bb-metro-01",
    name: "Metro Central Blood Bank",
    city: "Bengaluru",
    license_number: "BB-METRO-001"
  },
  hospital: null,
  is_verified: true,
};

export const mockUsers = {
  bank_admin: {
    ...mockCurrentUser,
    username: "bank_admin",
    first_name: "Dr. Sarah",
    last_name: "Jenkins",
    role: "BANK_ADMIN",
    role_display: "Blood Bank Administrator",
    blood_bank_name: "Metro Central Blood Bank",
  },
  hospital_staff: {
    id: "usr-hosp-01",
    username: "hospital_staff",
    email: "vikram.rao@victoriatrauma.org",
    first_name: "Dr. Vikram",
    last_name: "Rao",
    role: "HOSPITAL_STAFF",
    role_display: "Hospital Clinical Staff",
    hospital_name: "Victoria Comprehensive Trauma Hospital",
    blood_bank: null,
    hospital: {
      id: "hosp-001",
      name: "Victoria Comprehensive Trauma Hospital",
      city: "Bengaluru",
    },
    is_verified: true,
  },
  bank_staff: {
    id: "usr-staff-01",
    username: "bank_staff",
    email: "ramesh.phleb@metrobank.org",
    first_name: "Ramesh",
    last_name: "Kumar",
    role: "BANK_STAFF",
    role_display: "Blood Bank Staff / Phlebotomist",
    blood_bank_name: "Metro Central Blood Bank",
    blood_bank: {
      id: "bb-metro-01",
      name: "Metro Central Blood Bank",
    },
    hospital: null,
    is_verified: true,
  },
  system_admin: {
    id: "usr-sysadmin-01",
    username: "system_admin",
    email: "sysadmin@fedblood.org",
    first_name: "Super",
    last_name: "Administrator",
    role: "SYSTEM_ADMIN",
    role_display: "System Administrator",
    blood_bank_name: "Federated Grid Coordinator",
    blood_bank: null,
    hospital: null,
    is_verified: true,
  },
};

export const mockBloodBanks = [
  {
    id: "bb-metro-01",
    name: "Metro Central Blood Bank",
    license_number: "BB-METRO-001",
    contact_email: "contact@metrobank.org",
    contact_phone: "+91-9876500001",
    address_line: "100 Health City Campus",
    city: "Bengaluru",
    state: "Karnataka",
    postal_code: "560001",
    latitude: 12.9716,
    longitude: 77.5946,
    is_active: true,
    total_capacity: 450,
    operational_capacity: 420,
    active_storage_units: 3,
  },
  {
    id: "bb-heritage-02",
    name: "Heritage Regional Blood Bank",
    license_number: "BB-HERITAGE-002",
    contact_email: "heritage@bloodcenter.org",
    contact_phone: "+91-9876500002",
    address_line: "50 Palace Medical Enclave",
    city: "Mysuru",
    state: "Karnataka",
    postal_code: "570001",
    latitude: 12.2958,
    longitude: 76.6394,
    is_active: true,
    total_capacity: 350,
    operational_capacity: 350,
    active_storage_units: 2,
  },
  {
    id: "bb-apex-03",
    name: "Apex Regional Transfusion Center",
    license_number: "BB-APEX-003",
    contact_email: "apex@transfusion.org",
    contact_phone: "+91-9876500003",
    address_line: "12 Coastal Highway",
    city: "Mangaluru",
    state: "Karnataka",
    postal_code: "575001",
    latitude: 12.9141,
    longitude: 74.8560,
    is_active: true,
    total_capacity: 250,
    operational_capacity: 230,
    active_storage_units: 2,
  }
];

export const mockHospitals = [
  {
    id: "hosp-victoria-01",
    name: "Victoria Comprehensive Trauma Hospital",
    license_number: "HOSP-VIC-101",
    trauma_level: 1,
    latitude: 12.9634,
    longitude: 77.5755,
    contact_phone: "+91-9876500011",
    address_line: "Fort Area, K.R. Market",
    city: "Bengaluru",
    is_active: true,
    icu_beds: 48,
    active_requisitions_count: 3
  },
  {
    id: "hosp-stjude-02",
    name: "St. Jude Memorial Hospital",
    license_number: "HOSP-JUDE-102",
    trauma_level: 2,
    latitude: 12.9800,
    longitude: 77.6000,
    contact_phone: "+91-9876500012",
    address_line: "200 Medical Enclave",
    city: "Bengaluru",
    is_active: true,
    icu_beds: 24,
    active_requisitions_count: 1
  },
  {
    id: "hosp-mysuru-03",
    name: "Mysuru District Government Hospital",
    license_number: "HOSP-MYS-103",
    trauma_level: 2,
    latitude: 12.3051,
    longitude: 76.6552,
    contact_phone: "+91-9876500013",
    address_line: "Sayyaji Rao Road",
    city: "Mysuru",
    is_active: true,
    icu_beds: 30,
    active_requisitions_count: 2
  }
];

export const mockInventoryAggregates = [
  { blood_group: 'O_POSITIVE', component: 'PRBC', available_units: 34, reserved_units: 8, quarantine_units: 4, expired_units: 2, total_units: 48, min_safe_threshold: 20 },
  { blood_group: 'O_NEGATIVE', component: 'PRBC', available_units: 5, reserved_units: 3, quarantine_units: 2, expired_units: 0, total_units: 10, min_safe_threshold: 12 },
  { blood_group: 'A_POSITIVE', component: 'PRBC', available_units: 28, reserved_units: 6, quarantine_units: 3, expired_units: 1, total_units: 38, min_safe_threshold: 18 },
  { blood_group: 'A_NEGATIVE', component: 'PRBC', available_units: 7, reserved_units: 2, quarantine_units: 1, expired_units: 0, total_units: 10, min_safe_threshold: 8 },
  { blood_group: 'B_POSITIVE', component: 'PRBC', available_units: 31, reserved_units: 5, quarantine_units: 4, expired_units: 2, total_units: 42, min_safe_threshold: 18 },
  { blood_group: 'B_NEGATIVE', component: 'PRBC', available_units: 6, reserved_units: 1, quarantine_units: 1, expired_units: 0, total_units: 8, min_safe_threshold: 8 },
  { blood_group: 'AB_POSITIVE', component: 'PRBC', available_units: 16, reserved_units: 2, quarantine_units: 2, expired_units: 1, total_units: 21, min_safe_threshold: 10 },
  { blood_group: 'AB_NEGATIVE', component: 'PRBC', available_units: 3, reserved_units: 1, quarantine_units: 1, expired_units: 0, total_units: 5, min_safe_threshold: 6 },
  // Platelets
  { blood_group: 'O_POSITIVE', component: 'Platelets', available_units: 9, reserved_units: 2, quarantine_units: 1, expired_units: 1, total_units: 13, min_safe_threshold: 8 },
  { blood_group: 'A_POSITIVE', component: 'Platelets', available_units: 8, reserved_units: 1, quarantine_units: 1, expired_units: 0, total_units: 10, min_safe_threshold: 8 },
  { blood_group: 'B_POSITIVE', component: 'Platelets', available_units: 4, reserved_units: 1, quarantine_units: 1, expired_units: 1, total_units: 7, min_safe_threshold: 8 },
  // Plasma
  { blood_group: 'AB_POSITIVE', component: 'FFP', available_units: 22, reserved_units: 4, quarantine_units: 0, expired_units: 0, total_units: 26, min_safe_threshold: 12 },
  { blood_group: 'O_POSITIVE', component: 'FFP', available_units: 18, reserved_units: 2, quarantine_units: 0, expired_units: 0, total_units: 20, min_safe_threshold: 12 },
];

export const mockBloodUnits = [
  {
    id: "unit-001",
    unit_barcode: "BAG-PRBC-O-NEG-01",
    blood_group: "O_NEGATIVE",
    blood_group_display: "O-",
    component_name: "Packed Red Blood Cells (PRBC)",
    volume_ml: 300,
    status: "AVAILABLE",
    status_display: "Available in Stock",
    storage_unit_name: "Main Red Cell Refrigerator (2-6°C)",
    blood_bank_name: "Metro Central Blood Bank",
    collection_date: "2026-11-10T09:30:00Z",
    expiry_date: "2026-12-22T09:30:00Z",
    tti_status: "Certified Safe (HIV, HBV, HCV, Syphilis, Malaria Negative)",
    is_expired: false,
    is_allocatable: true
  },
  {
    id: "unit-002",
    unit_barcode: "BAG-PRBC-O-POS-02",
    blood_group: "O_POSITIVE",
    blood_group_display: "O+",
    component_name: "Packed Red Blood Cells (PRBC)",
    volume_ml: 300,
    status: "AVAILABLE",
    status_display: "Available in Stock",
    storage_unit_name: "Main Red Cell Refrigerator (2-6°C)",
    blood_bank_name: "Metro Central Blood Bank",
    collection_date: "2026-11-12T14:15:00Z",
    expiry_date: "2026-12-24T14:15:00Z",
    tti_status: "Certified Safe",
    is_expired: false,
    is_allocatable: true
  },
  {
    id: "unit-003",
    unit_barcode: "BAG-PLT-B-POS-03",
    blood_group: "B_POSITIVE",
    blood_group_display: "B+",
    component_name: "Platelet Concentrate",
    volume_ml: 250,
    status: "AVAILABLE",
    status_display: "Available (Expiring Soon)",
    storage_unit_name: "Platelet Agitator Alpha (22°C)",
    blood_bank_name: "Metro Central Blood Bank",
    collection_date: "2026-11-18T10:00:00Z",
    expiry_date: "2026-11-23T10:00:00Z",
    tti_status: "Certified Safe",
    is_expired: false,
    is_allocatable: true
  },
  {
    id: "unit-004",
    unit_barcode: "BAG-QUAR-A-POS-04",
    blood_group: "A_POSITIVE",
    blood_group_display: "A+",
    component_name: "Packed Red Blood Cells (PRBC)",
    volume_ml: 300,
    status: "QUARANTINE",
    status_display: "Quarantine (Pending TTI)",
    storage_unit_name: "Quarantine Cooler",
    blood_bank_name: "Metro Central Blood Bank",
    collection_date: "2026-11-20T08:00:00Z",
    expiry_date: "2027-01-01T08:00:00Z",
    tti_status: "Pending Laboratory Certification",
    is_expired: false,
    is_allocatable: false
  },
  {
    id: "unit-005",
    unit_barcode: "BAG-PRBC-AB-NEG-05",
    blood_group: "AB_NEGATIVE",
    blood_group_display: "AB-",
    component_name: "Packed Red Blood Cells (PRBC)",
    volume_ml: 300,
    status: "RESERVED",
    status_display: "Reserved for Requisition",
    storage_unit_name: "Main Red Cell Refrigerator (2-6°C)",
    blood_bank_name: "Metro Central Blood Bank",
    collection_date: "2026-11-05T11:20:00Z",
    expiry_date: "2026-12-17T11:20:00Z",
    tti_status: "Certified Safe",
    is_expired: false,
    is_allocatable: false
  }
];

export const mockDonors = [
  {
    id: "donor-001",
    first_name: "Anand",
    last_name: "Rao",
    national_id: "IND-DONOR-001",
    date_of_birth: "1992-04-12",
    gender: "MALE",
    blood_group: "O_NEGATIVE",
    blood_group_display: "O-",
    phone_number: "+91-9876543210",
    email: "anand.rao@techhub.com",
    city: "Bengaluru",
    last_donation_date: "2026-08-15",
    is_eligible: true,
    total_donations: 8,
    is_permanently_deferred: false
  },
  {
    id: "donor-002",
    first_name: "Deepa",
    last_name: "Nair",
    national_id: "IND-DONOR-002",
    date_of_birth: "1996-07-24",
    gender: "FEMALE",
    blood_group: "O_POSITIVE",
    blood_group_display: "O+",
    phone_number: "+91-9876543211",
    email: "deepa.nair@biotech.org",
    city: "Bengaluru",
    last_donation_date: "2026-10-25",
    is_eligible: false, // 56-day rule
    deferral_reason: "Waiting period active (29 days remaining under 56-day rule)",
    total_donations: 4,
    is_permanently_deferred: false
  },
  {
    id: "donor-003",
    first_name: "Mohammed",
    last_name: "Tariq",
    national_id: "IND-DONOR-003",
    date_of_birth: "1990-09-30",
    gender: "MALE",
    blood_group: "AB_POSITIVE",
    blood_group_display: "AB+",
    phone_number: "+91-9876543212",
    email: "tariq.m@cityworks.in",
    city: "Bengaluru",
    last_donation_date: "2026-06-10",
    is_eligible: true,
    total_donations: 12,
    is_permanently_deferred: false
  }
];

export const mockRequisitions = [
  {
    id: "req-001",
    requisition_number: "REQ-2026-VIC-001",
    hospital_name: "Victoria Comprehensive Trauma Hospital",
    target_blood_bank_name: "Metro Central Blood Bank",
    patient_token: "PT-ICU-8821",
    urgency: "EMERGENCY_CODE_RED",
    urgency_display: "Emergency Code Red",
    status: "PARTIALLY_ALLOCATED",
    status_display: "Partially Allocated (1/2 Units)",
    clinical_indication: "Severe splenic rupture with acute internal hemorrhage (BP 75/40)",
    required_by: "2026-11-21T02:00:00Z",
    created_at: "2026-11-20T21:40:00Z",
    items: [
      {
        id: "item-01",
        blood_group: "O_NEGATIVE",
        blood_group_display: "O-",
        component_name: "Packed Red Blood Cells (PRBC)",
        units_requested: 2,
        units_allocated: 1
      }
    ]
  },
  {
    id: "req-002",
    requisition_number: "REQ-2026-JUDE-002",
    hospital_name: "St. Jude Memorial Hospital",
    target_blood_bank_name: "Metro Central Blood Bank",
    patient_token: "PT-SURG-904",
    urgency: "URGENT",
    urgency_display: "Urgent Need",
    status: "PENDING",
    status_display: "Pending Crossmatch & Allocation",
    clinical_indication: "Scheduled coronary artery bypass grafting at 08:00 AM",
    required_by: "2026-11-21T07:30:00Z",
    created_at: "2026-11-20T22:15:00Z",
    items: [
      {
        id: "item-02",
        blood_group: "A_POSITIVE",
        blood_group_display: "A+",
        component_name: "Packed Red Blood Cells (PRBC)",
        units_requested: 3,
        units_allocated: 0
      }
    ]
  }
];

export const mockTransfers = [
  {
    id: "trf-001",
    transfer_number: "TRF-20261120-METRO-HERITAGE-01",
    requesting_bank_name: "Metro Central Blood Bank (Bengaluru)",
    supplying_bank_name: "Heritage Regional Blood Bank (Mysuru)",
    blood_group: "O_NEGATIVE",
    blood_group_display: "O-",
    component_name: "Packed Red Blood Cells (PRBC)",
    units_requested: 4,
    units_approved: 4,
    priority: "EMERGENCY_CODE_RED",
    priority_display: "Emergency Code Red",
    status: "IN_TRANSIT",
    status_display: "In Transit (Cold-Chain Verified)",
    recommendation: {
      distance_km: 142.5,
      estimated_transit_hours: 3.1,
      compatibility_score: 1.0,
      shelf_life_margin_hours: 720.0,
      composite_tfi_score: 0.89
    },
    dispatch: {
      shipping_container_code: "BOX-COOLER-88",
      courier_service_name: "MediExpress Rapid Courier",
      courier_contact: "+91-9988776655",
      dispatch_temperature: 4.2,
      dispatched_at: "2026-11-20T20:15:00Z",
      arrival_temperature: null,
      is_cold_chain_breached: false,
      temperature_readings: [
        { temperature_celsius: 4.2, logged_at: "2026-11-20T20:15:00Z", is_alert: false },
        { temperature_celsius: 4.5, logged_at: "2026-11-20T21:00:00Z", is_alert: false },
        { temperature_celsius: 4.3, logged_at: "2026-11-20T21:45:00Z", is_alert: false },
        { temperature_celsius: 4.6, logged_at: "2026-11-20T22:30:00Z", is_alert: false }
      ]
    },
    items: [
      { unit_barcode: "BAG-PRBC-O-NEG-901", status: "IN_TRANSIT" },
      { unit_barcode: "BAG-PRBC-O-NEG-902", status: "IN_TRANSIT" },
      { unit_barcode: "BAG-PRBC-O-NEG-903", status: "IN_TRANSIT" },
      { unit_barcode: "BAG-PRBC-O-NEG-904", status: "IN_TRANSIT" }
    ],
    created_at: "2026-11-20T19:30:00Z"
  },
  {
    id: "trf-002",
    transfer_number: "TRF-20261120-HERITAGE-APEX-02",
    requesting_bank_name: "Heritage Regional Blood Bank (Mysuru)",
    supplying_bank_name: "Apex Regional Transfusion Center (Mangaluru)",
    blood_group: "AB_POSITIVE",
    blood_group_display: "AB+",
    component_name: "Fresh Frozen Plasma (FFP)",
    units_requested: 2,
    units_approved: 2,
    priority: "URGENT",
    priority_display: "Urgent Need",
    status: "DELIVERED_VERIFIED",
    status_display: "Delivered & Ingested",
    recommendation: {
      distance_km: 220.0,
      estimated_transit_hours: 4.5,
      compatibility_score: 1.0,
      shelf_life_margin_hours: 6000.0,
      composite_tfi_score: 0.82
    },
    dispatch: {
      shipping_container_code: "DRY-ICE-102",
      courier_service_name: "ColdLink Pharma Fleet",
      dispatch_temperature: -24.0,
      arrival_temperature: -22.5,
      is_cold_chain_breached: false
    },
    created_at: "2026-11-19T14:00:00Z"
  }
];

export const mockDemandPredictions = {
  summary: {
    predicted_7day_demand: 184,
    predicted_30day_demand: 820,
    surge_risk_probability: 0.74,
    primary_model: "Bi-directional LSTM (PyTorch)",
    comparison_models: ["Gated Recurrent Unit (GRU)", "Extreme Gradient Boosting (XGBoost)"],
    mae_score: 2.14,
    rmse_score: 3.08,
  },
  trend_data: [
    { date: "Nov 15", actual: 24, lstm: 23, gru: 25, xgboost: 22 },
    { date: "Nov 16", actual: 28, lstm: 27, gru: 26, xgboost: 29 },
    { date: "Nov 17", actual: 31, lstm: 30, gru: 32, xgboost: 30 },
    { date: "Nov 18", actual: 26, lstm: 27, gru: 25, xgboost: 28 },
    { date: "Nov 19", actual: 35, lstm: 34, gru: 33, xgboost: 36 },
    { date: "Nov 20", actual: 38, lstm: 37, gru: 39, xgboost: 37 },
    { date: "Nov 21", actual: null, lstm: 41, gru: 40, xgboost: 43 },
    { date: "Nov 22", actual: null, lstm: 44, gru: 42, xgboost: 46 },
    { date: "Nov 23", actual: null, lstm: 39, gru: 38, xgboost: 41 },
    { date: "Nov 24", actual: null, lstm: 36, gru: 35, xgboost: 38 },
    { date: "Nov 25", actual: null, lstm: 42, gru: 43, xgboost: 45 },
    { date: "Nov 26", actual: null, lstm: 45, gru: 44, xgboost: 47 },
    { date: "Nov 27", actual: null, lstm: 40, gru: 39, xgboost: 42 }
  ],
  group_breakdown: [
    { blood_group: "O+", demand: 62, supply: 34, deficit: -28 },
    { blood_group: "O-", demand: 24, supply: 5, deficit: -19 },
    { blood_group: "A+", demand: 42, supply: 28, deficit: -14 },
    { blood_group: "A-", demand: 12, supply: 7, deficit: -5 },
    { blood_group: "B+", demand: 48, supply: 31, deficit: -17 },
    { blood_group: "B-", demand: 10, supply: 6, deficit: -4 },
    { blood_group: "AB+", demand: 16, supply: 16, deficit: 0 },
    { blood_group: "AB-", demand: 8, supply: 3, deficit: -5 },
  ]
};

export const mockFederatedRounds = {
  current_round: 14,
  max_rounds: 20,
  aggregation_strategy: "FedAvg (Federated Averaging with Volume Weighting)",
  server_status: "Active (Round 14 Aggregate Converged)",
  convergence_rate: "96.4%",
  clients: [
    { id: "node-blr", name: "Metro Central (Bengaluru)", samples: 4820, round_loss: 0.042, status: "Synchronized", weight: 0.45 },
    { id: "node-mys", name: "Heritage Regional (Mysuru)", samples: 3410, round_loss: 0.051, status: "Synchronized", weight: 0.32 },
    { id: "node-mng", name: "Apex Transfusion (Mangaluru)", samples: 2450, round_loss: 0.063, status: "Synchronized", weight: 0.23 },
  ],
  round_history: [
    { round: 10, global_loss: 0.145, local_loss_blr: 0.138, local_loss_mys: 0.152 },
    { round: 11, global_loss: 0.112, local_loss_blr: 0.108, local_loss_mys: 0.119 },
    { round: 12, global_loss: 0.088, local_loss_blr: 0.082, local_loss_mys: 0.094 },
    { round: 13, global_loss: 0.065, local_loss_blr: 0.059, local_loss_mys: 0.071 },
    { round: 14, global_loss: 0.048, local_loss_blr: 0.042, local_loss_mys: 0.051 },
  ]
};

export const mockShapExplanation = {
  base_value: 28.5,
  predicted_value: 41.2,
  top_features: [
    { name: "Historical 7-Day Trauma Admissions", importance: 0.38, impact: "+6.8 units", type: "positive" },
    { name: "Monsoon Dengue Seasonal Index", importance: 0.24, impact: "+4.2 units", type: "positive" },
    { name: "Upcoming Festival Weekend Buffer", importance: 0.18, impact: "+2.9 units", type: "positive" },
    { name: "Planned Elective Surgery Requisitions", importance: 0.12, impact: "+1.6 units", type: "positive" },
    { name: "Scheduled Voluntary Donation Camp Intake", importance: 0.08, impact: "-2.8 units", type: "negative" }
  ],
  waterfall_chart: [
    { feature: "Base Expectation", delta: 28.5, total: 28.5 },
    { feature: "Trauma Surge", delta: 6.8, total: 35.3 },
    { feature: "Dengue Index", delta: 4.2, total: 39.5 },
    { feature: "Holiday Weekend", delta: 2.9, total: 42.4 },
    { feature: "Elective Surgeries", delta: 1.6, total: 44.0 },
    { feature: "Camp Collection", delta: -2.8, total: 41.2 },
  ]
};

export const mockSystemAlerts = [
  {
    id: "alt-001",
    severity: "CRITICAL",
    title: "Critical O- Negative Shortage",
    message: "Stock dropped to 5 units (less than 12-hour emergency trauma buffer). Inter-bank transfer recommended.",
    created_at: "2026-11-20T21:00:00Z",
    is_resolved: false
  },
  {
    id: "alt-002",
    severity: "WARNING",
    title: "Platelet Expiry Warning (3 Units)",
    message: "3 units of Platelet Concentrate nearing 5-day shelf life within 48 hours.",
    created_at: "2026-11-20T18:30:00Z",
    is_resolved: false
  },
  {
    id: "alt-003",
    severity: "INFO",
    title: "Transfer Dispatched from Mysuru",
    message: "Container BOX-COOLER-88 with 4 units of O- PRBC in transit via MediExpress.",
    created_at: "2026-11-20T20:15:00Z",
    is_resolved: true
  }
];
